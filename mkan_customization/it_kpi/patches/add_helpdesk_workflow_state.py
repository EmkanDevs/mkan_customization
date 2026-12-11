"""Add the hidden Workflow State field to Helpdesk Request when the site has none.

The IT dashboard reads Helpdesk Request.workflow_state. A site without a Helpdesk Request workflow
has no such field, so the ticket queries fail. A site that already has the field is left alone.
"""
import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
	if not frappe.db.exists("DocType", "Helpdesk Request"):
		return
	if frappe.get_meta("Helpdesk Request").has_field("workflow_state"):
		return
	create_custom_fields(
		{
			"Helpdesk Request": [
				{
					"fieldname": "workflow_state",
					"label": "Workflow State",
					"fieldtype": "Link",
					"options": "Workflow State",
					"hidden": 1,
					"no_copy": 1,
					"allow_on_submit": 1,
				}
			]
		}
	)
