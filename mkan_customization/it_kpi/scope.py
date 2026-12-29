"""Filter and permission resolution for the IT Staff Performance page.

Call `resolve` first in every API. The UI only hides things; this enforces.
"""
import json

import frappe
from frappe import _
from frappe.utils import date_diff, getdate, nowdate
from frappe.utils.caching import request_cache

from mkan_customization.it_kpi import company

# Who may open the page is set in Frappe, not here: the roles of this Page, plus any added in
# "Role Permission for Page and Report". See `check_page_access`.
PAGE = "it-staff-performance"
# The staff role says who the page reports on. The manager role says who may write evaluations.
STAFF_ROLE = "IT Support User"
MANAGER_ROLE = "IT Support Manager"
EVALUATION = "IT Staff Evaluation"
# The IT team is the staff role holders plus the Employee department (see `it_team`).
IT_DEPARTMENT_LABELS = ("Information Technology", "IT")
MAX_RANGE_DAYS = 366

# The IT team is every user holding the staff role, plus active employees of an IT department.
_TEAM_SQL = """
	SELECT hr.parent FROM `tabHas Role` hr
		WHERE hr.role = %(role)s AND hr.parenttype = 'User' AND hr.parent NOT IN ('Administrator', 'Guest')
	UNION
	SELECT e.user_id FROM `tabEmployee` e
		WHERE e.status = 'Active' AND e.department IN %(departments)s AND IFNULL(e.user_id, '') != ''
"""
# Join the team as a derived table. `u.name IN (... UNION ...)` made MariaDB rescan Employee for every user.
_TEAM_JOIN = f"INNER JOIN ({_TEAM_SQL}) team ON team.parent = u.name"


@request_cache
def it_departments():
	"""IT Department records on this site, found by department name (the record id may carry a company suffix).

	Sub-departments of an IT department count too. Returns a tuple that is safe in an SQL IN clause.
	Cached for the request: every API call and most report classes need it.
	"""
	roots = frappe.get_all(
		"Department", filters={"department_name": ["in", IT_DEPARTMENT_LABELS]}, fields=["name", "lft", "rgt"]
	)
	found = {root.name for root in roots}
	for root in roots:
		if root.lft and root.rgt:
			found |= set(frappe.get_all("Department", filters={"lft": [">", root.lft], "rgt": ["<", root.rgt]}, pluck="name"))
	return tuple(sorted(found)) or ("",)


@frappe.whitelist()
def get_it_users_query(doctype, txt, searchfield, start, page_len, filters, as_dict=False):
	"""Link query for the IT user filter: the IT team (see `it_team`)."""
	check_page_access()
	return frappe.db.sql(
		f"""
		SELECT u.name, u.full_name
		FROM `tabUser` u
		{_TEAM_JOIN}
		WHERE u.enabled = 1
			AND (u.name LIKE %(txt)s OR u.full_name LIKE %(txt)s)
		ORDER BY u.full_name ASC
		LIMIT %(start)s, %(page_len)s
		""",
		{
			"txt": f"%{txt}%",
			"start": start,
			"page_len": page_len,
			"departments": it_departments(),
			"role": STAFF_ROLE,
		},
		as_dict=as_dict,
	)


def check_page_access():
	"""Stop a caller who may not open the page. Same rule as the Page itself, so giving a role the page is enough."""
	if not frappe.get_cached_doc("Page", PAGE).is_permitted():
		frappe.throw(_("You are not permitted to view this page."), frappe.PermissionError)


def is_evaluator():
	return bool({MANAGER_ROLE, "System Manager"} & set(frappe.get_roles()))


def default_view():
	"""The view the page opens with. IT staff start on their own records, everyone else on the whole team."""
	return "IT User" if STAFF_ROLE in frappe.get_roles() and not is_evaluator() else "IT Manager"


def resolve(filters=None):
	"""Return the validated filters and the IT users the caller may see.

	Everyone who may open the page may see the whole team. "View as IT User" narrows to the caller's own records.
	Evaluation scores are the exception, see `score_users`.
	"""
	filters = _parse(filters)
	_set_date_range(filters)
	for field in ("project", "location"):
		filters[field] = str(filters.get(field) or "").strip() or None
	company.normalise(filters)

	own_view = filters.get("view_as") == "IT User"
	if own_view:
		allowed_users = [frappe.session.user]
		filters.it_user = frappe.session.user
	else:
		allowed_users = it_team()

	if filters.get("it_user") and filters.it_user not in allowed_users:
		frappe.throw(_("You cannot view data for this user."), frappe.PermissionError)

	return {
		"filters": filters,
		"own_view": own_view,
		"allowed_users": allowed_users,
		"all_scores": not own_view and bool(frappe.has_permission(EVALUATION, "read")),
	}


def users_in_scope(ctx):
	"""The users the page reports on: one if picked, else everyone allowed."""
	picked = ctx["filters"].get("it_user")
	return [picked] if picked else ctx["allowed_users"]


def score_users(ctx):
	"""The users in scope whose evaluation scores the caller may see.

	Scores are confidential. Without read permission on IT Staff Evaluation a person sees only their own.
	"""
	users = users_in_scope(ctx)
	return users if ctx["all_scores"] else [u for u in users if u == frappe.session.user]


def full_names(users):
	"""Map each user id to a tidy full name. Falls back to the id."""
	users = list(users)
	if not users:
		return {}
	rows = frappe.get_all(
		"User", filters={"name": ("in", users)}, fields=["name", "full_name"], as_list=True
	)
	names = {name: " ".join((full or "").split()) for name, full in rows}
	return {user: names.get(user) or user for user in users}


def _parse(filters):
	if isinstance(filters, str):
		filters = json.loads(filters)
	return frappe._dict(filters or {})


def _set_date_range(filters):
	from_date, to_date = filters.get("from_date"), filters.get("to_date")
	if not from_date or not to_date:
		today = getdate(nowdate())
		from_date, to_date = today.replace(day=1), today
	filters.from_date = str(getdate(from_date))
	filters.to_date = str(getdate(to_date))

	if getdate(filters.from_date) > getdate(filters.to_date):
		frappe.throw(_("From Date cannot be after To Date."))
	if date_diff(filters.to_date, filters.from_date) > MAX_RANGE_DAYS:
		frappe.throw(_("Date range cannot exceed {0} days.").format(MAX_RANGE_DAYS))


def it_team():
	"""Enabled users who hold the staff role, plus active IT department employees with a user."""
	return list(_it_team())


@request_cache
def _it_team():
	"""Cached for the request as a tuple, so no caller can change the shared copy."""
	return tuple(
		frappe.db.sql_list(
			f"SELECT u.name FROM `tabUser` u {_TEAM_JOIN} WHERE u.enabled = 1 ORDER BY u.name",
			{"departments": it_departments(), "role": STAFF_ROLE},
		)
	)
