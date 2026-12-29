import frappe
from frappe import _


def is_desk_user() -> bool:
	"""Return True for desk logins, False for portal logins such as suppliers.

	Role checks alone do not keep portal logins out: they hold the role All, and records shared
	with everyone are shared with them too.
	"""
	return frappe.get_cached_value("User", frappe.session.user, "user_type") == "System User"


def has_role_permission(doctype: str, ptype: str = "read") -> bool:
	"""Return True only if a role gives the permission.

	frappe.has_permission without a document also returns True when any single record is shared with the
	user. That is too wide for methods that read across records.
	"""
	return frappe.has_permission(doctype, ptype, ignore_share_permissions=True)


def check_page_access(page: str):
	"""Stop a caller who may not open the Page.

	The roles of a Page only hide it in the desk. Its methods must call this to be protected. The roles are
	read from the Page, so a role added in "Role Permission for Page and Report" works here too.
	"""
	if not is_desk_user() or not frappe.get_cached_doc("Page", page).is_permitted():
		frappe.throw(_("You are not permitted to view this page."), frappe.PermissionError)
