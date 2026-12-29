"""Filter and permission resolution for the Accounts Staff Performance page.

Call `resolve` first in every API. The UI only hides things; this enforces.
"""
import json

import frappe
from frappe import _
from frappe.utils import date_diff, getdate, nowdate
from frappe.utils.caching import request_cache

from mkan_customization.mkan_customization.access import check_page_access

# Standard ERPNext roles gate the page. Change them here only.
STAFF_ROLE = "Accounts User"
MANAGER_ROLE = "Accounts Manager"
# The own-records view a manager may switch to.
STAFF_VIEW = "Accounts User"
# The team is the active employees who have a user and work in these departments (or their sub-departments),
# and every user who has one of these roles, employee or not. Sales staff raise the Sales Invoices.
DEPARTMENT_LABELS = ("Finance", "Accounts", "Accounting")
TEAM_ROLES = ("Sales Manager", "Sales User")
MAX_RANGE_DAYS = 366

_TEAM_SQL = """
	SELECT e.user_id FROM `tabEmployee` e
	WHERE e.status = 'Active' AND e.department IN %(departments)s AND IFNULL(e.user_id, '') != ''
	UNION
	SELECT r.parent FROM `tabHas Role` r
	WHERE r.parenttype = 'User' AND r.role IN %(team_roles)s AND r.parent != 'Administrator'
"""


def resolve(filters=None):
	"""Return the validated filters and the users the caller may see."""
	filters = _parse(filters)
	_set_date_range(filters)
	filters.project = str(filters.get("project") or "").strip() or None

	roles = frappe.get_roles()
	is_manager = MANAGER_ROLE in roles or "System Manager" in roles
	# "View as Accounts User" only narrows to own records, so any role may ask for it.
	staff_only = not is_manager or filters.get("view_as") == STAFF_VIEW

	if staff_only:
		allowed_users = [frappe.session.user]
		filters.accountant = frappe.session.user
	else:
		allowed_users = team()

	if filters.get("accountant") and filters.accountant not in allowed_users:
		frappe.throw(_("You cannot view data for this user."), frappe.PermissionError)

	return {"filters": filters, "is_manager": is_manager, "staff_only": staff_only, "allowed_users": allowed_users}


def users_in_scope(ctx):
	"""The users the page reports on: one if picked, else everyone allowed."""
	picked = ctx["filters"].get("accountant")
	return [picked] if picked else ctx["allowed_users"]


def full_names(users):
	"""Map each user id to a tidy full name. Falls back to the id."""
	users = list(users)
	if not users:
		return {}
	rows = frappe.get_all("User", filters={"name": ("in", users)}, fields=["name", "full_name"], as_list=True)
	names = {name: " ".join((full or "").split()) for name, full in rows}
	return {user: names.get(user) or user for user in users}


def team():
	"""Enabled users who are active employees of an accounts department, or who have a sales role."""
	return list(_team())


@request_cache
def _team():
	"""Cached for the request as a tuple, so no caller can change the shared copy."""
	return tuple(
		frappe.db.sql_list(
			f"SELECT u.name FROM `tabUser` u WHERE u.enabled = 1 AND u.name IN ({_TEAM_SQL})",
			{"departments": departments(), "team_roles": TEAM_ROLES},
		)
	)


@frappe.whitelist()
def get_team_users_query(doctype, txt, searchfield, start, page_len, filters, as_dict=False):
	"""Link query for the Accountant filter."""
	check_page_access("accounts-staff-performance")
	return frappe.db.sql(
		f"""
		SELECT u.name, u.full_name
		FROM `tabUser` u
		WHERE u.enabled = 1
			AND u.name IN ({_TEAM_SQL})
			AND (u.name LIKE %(txt)s OR u.full_name LIKE %(txt)s)
		ORDER BY u.full_name ASC
		LIMIT %(start)s, %(page_len)s
		""",
		{"txt": f"%{txt}%", "start": start, "page_len": page_len, "departments": departments(),
			"team_roles": TEAM_ROLES},
		as_dict=as_dict,
	)


@request_cache
def departments():
	"""Accounts Department records, found by department name (the record id may carry a company suffix).

	Returns a tuple that is safe in an SQL IN clause. Cached for the request: every API call needs it.
	"""
	roots = frappe.get_all(
		"Department", filters={"department_name": ["in", DEPARTMENT_LABELS]}, fields=["name", "lft", "rgt"]
	)
	found = {root.name for root in roots}
	for root in roots:
		if root.lft and root.rgt:
			found |= set(frappe.get_all("Department", filters={"lft": [">", root.lft], "rgt": ["<", root.rgt]}, pluck="name"))
	return tuple(sorted(found)) or ("",)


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
