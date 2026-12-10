"""Purchase Receipt: move Withdrawn drafts to the Withdrawn workflow state, then drop the checkbox."""
import frappe

FIELD = "Purchase Receipt-custom_is_withdrawn"


def execute():
	if not frappe.db.exists("Custom Field", FIELD):
		return
	if frappe.db.has_column("Purchase Receipt", "custom_is_withdrawn") and frappe.db.exists(
		"Workflow State", "Withdrawn"
	):
		frappe.db.sql(
			"""UPDATE `tabPurchase Receipt` SET workflow_state = 'Withdrawn'
			WHERE docstatus = 0 AND IFNULL(custom_is_withdrawn, 0) = 1"""
		)
	frappe.delete_doc("Custom Field", FIELD, force=1)
