__version__ = "0.0.1"

import frappe


def check_app_permission():
	"""Show Mkan Customization on the apps screen to desk users only."""
	if frappe.session.user == "Administrator":
		return True

	# Website users cannot open desk routes, so hide the app from them.
	return frappe.get_cached_value("User", frappe.session.user, "user_type") != "Website User"
