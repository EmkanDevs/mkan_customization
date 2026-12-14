"""Indexes for the staff performance and PO Amendment Insights pages (custom pages audit, Dec 2026).

Each one replaced a full table scan that grows with all history. Safe to run again: `add_index`
skips an index that already exists.
"""
import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter


def execute():
	# PO Amendment Insights reads the approval history of each log.
	frappe.db.add_index("State Change", ["doctype_name", "document_name"], "doctype_name_document_name_index")
	# Warehouse page, "MR Issued": the latest 'Issued' change of each Material Request in the period.
	frappe.db.add_index(
		"State Change Items",
		["parenttype", "workflow_state", "modification_time"],
		"parenttype_workflow_state_modification_time_index",
	)
	# Purchasing page, "Has RFQ" and the pipeline. PO Item and SQ Item already index this field.
	# A single-column index is dropped by the next migrate unless the field says search_index, hence the Property Setter.
	make_property_setter(
		"Request for Quotation Item", "material_request", "search_index", 1, "Check", for_doctype=False
	)
	frappe.db.add_index("Request for Quotation Item", ["material_request"], "material_request")
