"""Filter and permission resolution for the Project Performance page.

Call `resolve` first in every API. The UI only hides things; this enforces.

Who may open the page is set by the roles of the Page.
Project access is Frappe's User Permission on Project, the same rule as the Project list.
Administrator is never limited, as in Frappe. A user with no Project User Permission is not limited either.
"""
import json

import frappe
from frappe import _
from frappe.utils import date_diff, getdate, nowdate
from frappe.utils.caching import request_cache

from mkan_customization.mkan_customization.access import check_page_access

PAGE = "project-performance"
MAX_RANGE_DAYS = 366


def resolve(filters=None):
	"""Return the validated filters and the projects the caller may see.

	`projects` is the list of allowed projects, or None when nothing limits the caller.
	An empty list means the caller may see no project at all.
	"""
	check_page_access(PAGE)
	# A Project shared with the user must not open the page: with no role that reads Project, nothing would limit them.
	frappe.has_permission("Project", "read", throw=True, ignore_share_permissions=True)
	filters = _parse(filters)
	_set_date_range(filters)
	projects = allowed_projects()
	filters.projects = _picked_projects(filters.get("projects") or filters.get("project"), projects)
	filters.requester = _picked_requester(filters.get("requester"))
	filters.item_group, filters.item_groups = item_group_branch(filters.get("item_group"))
	filters.item_code = _picked_item(filters.get("item_code"))
	return {"filters": filters, "projects": projects, "restricted": projects is not None}


def effective_projects(ctx):
	"""The projects a query must stay inside: the picked ones, else every allowed one.

	None means no project limit. An empty list means no rows at all, so a query must not skip its project clause.
	"""
	picked = ctx["filters"].projects
	return picked if picked else ctx["projects"]


@request_cache
def allowed_projects():
	"""Projects the user may open, or None when no User Permission limits them.

	Cached for the request: every API call asks for it.
	"""
	user = frappe.session.user
	if user == "Administrator":
		return None
	rules = frappe.permissions.get_user_permissions(user).get("Project", [])
	# A rule made for another doctype does not limit the Project list itself.
	names = [r.doc for r in rules if not r.applicable_for or r.applicable_for == "Project"]
	if not names:
		return None
	return frappe.get_all("Project", filters={"name": ["in", names]}, pluck="name")


def picked_projects(value):
	"""The projects named in a request, each one the caller may open. Any other is refused, not dropped."""
	return _picked_projects(value, allowed_projects())


def _picked_projects(value, allowed):
	"""The projects the caller asked for. A project outside their access is refused, not dropped."""
	picked = _as_list(value)
	denied = [p for p in picked if allowed is not None and p not in allowed]
	if denied:
		frappe.throw(_("You cannot view data for project {0}.").format(", ".join(denied)), frappe.PermissionError)
	return picked


def _picked_requester(value):
	user = str(value or "").strip() or None
	if user and not frappe.db.exists("User", user):
		frappe.throw(_("User {0} does not exist.").format(user))
	return user


def item_group_branch(value):
	"""The picked Item Group and every group under it, so a parent group stands for its whole branch.

	Returns (None, []) when no group is picked."""
	name = str(value or "").strip() or None
	if not name:
		return None, []
	bounds = frappe.db.get_value("Item Group", name, ["lft", "rgt"])
	if not bounds:
		frappe.throw(_("Item Group {0} does not exist.").format(name))
	return name, frappe.get_all("Item Group", filters={"lft": [">=", bounds[0]], "rgt": ["<=", bounds[1]]}, pluck="name")


def _picked_item(value):
	code = str(value or "").strip() or None
	if code and not frappe.db.exists("Item", code):
		frappe.throw(_("Item {0} does not exist.").format(code))
	return code


def _as_list(value):
	"""A project filter arrives as a list, a JSON list or one name. Returns a list without blanks or repeats."""
	if isinstance(value, str):
		value = json.loads(value) if value.strip().startswith("[") else [value]
	names = [str(v).strip() for v in (value or []) if str(v or "").strip()]
	return list(dict.fromkeys(names))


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
