from frappe.custom.doctype.custom_field.custom_field import create_custom_field
from frappe import db


def execute():
	"""The List of Business Partners report reads Supplier.custom_cr_number."""
	if db.exists("Custom Field", {"dt": "Supplier", "fieldname": "custom_cr_number"}):
		return

	create_custom_field(
		"Supplier",
		{
			"fieldname": "custom_cr_number",
			"fieldtype": "Data",
			"label": "CR Number",
			"insert_after": "supplier_name",
			"in_standard_filter": 1,
			"translatable": 1,
		},
	)
