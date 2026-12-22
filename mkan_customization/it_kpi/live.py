"""Live updates for the IT Staff Performance page.

When a record the page counts changes, the server publishes EVENT through Frappe's websocket. An open page hears it
and loads its numbers again through the normal API, so each person still sees only what their role allows.
The event carries no data for the same reason: it goes to every desk user on the site.

Frappe sends an identical after-commit event once per transaction, so a bulk save sends one message,
and nothing is sent when the transaction rolls back.
"""

import frappe

from mkan_customization.it_kpi.scope import it_departments, it_team

EVENT = "it_kpi_changed"

# Every change to these counts on the page.
ALWAYS = ("Helpdesk Request", "Request New SIM", "SIM Management", "IT Asset Management")
# The page reads assignments on tickets and tasks only.
TODO_REFERENCES = ("Helpdesk Request", "Task")
DOCTYPES = (*ALWAYS, "Task", "ToDo")


def notify(doc, method=None):
	"""doc_events handler for DOCTYPES (on_change and on_trash). Registered in hooks.py."""
	if frappe.flags.in_migrate or frappe.flags.in_install or frappe.flags.in_patch:
		return
	if not _counts(doc):
		return
	frappe.publish_realtime(EVENT, {}, after_commit=True)


def _counts(doc):
	if doc.doctype in ALWAYS:
		return True
	if doc.doctype == "ToDo":
		if doc.reference_type == "Helpdesk Request":
			return True
		return doc.reference_type == "Task" and doc.allocated_to in it_team()
	# Task: the page shows tasks of an IT department, and tasks assigned to the IT team (tasks.BASE).
	# Other teams' tasks do not change it.
	if doc.get("department") and doc.department in it_departments():
		return True
	return bool(set(frappe.parse_json(doc.get("_assign") or "[]")) & set(it_team()))
