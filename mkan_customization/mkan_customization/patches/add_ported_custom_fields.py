"""Custom fields read by the features ported from custom_addons. Existing fields are left as they are."""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

FIELDS = {
	"Customer": [
		{'fieldname': 'custom_cr', 'fieldtype': 'Data', 'insert_after': 'customer_group', 'label': 'CR'},
	],
	"Gov Document Expiration": [
		{"fieldname": "supplier", "label": "Supplier", "fieldtype": "Link", "options": "Supplier", "insert_after": "customer"},
		{'fetch_from': 'customer.customer_name', 'fieldname': 'custom_customer_name', 'fieldtype': 'Data', 'in_list_view': 1, 'insert_after': 'customer', 'label': 'Customer Name', 'read_only': 1},
		{'fetch_from': 'supplier.supplier_name', 'fieldname': 'custom_supplier_name', 'fieldtype': 'Data', 'in_list_view': 1, 'insert_after': 'supplier', 'label': 'Supplier Name', 'read_only': 1},
	],
	"Material Request": [
		# custom_fixed_asset is defined only on the source site; 1 means a fixed asset request.
		{"fieldname": "custom_fixed_asset", "label": "Fixed Asset Request", "fieldtype": "Check", "hidden": 1},
		{'fetch_from': 'custom_project.cost_center', 'fieldname': 'custom_cost_center', 'fieldtype': 'Data', 'insert_after': 'custom_initial_type', 'label': 'Cost Center'},
		{'fieldname': 'custom_nonstock_purchase', 'fieldtype': 'Check', 'insert_after': 'scan_barcode', 'label': 'Non-Stock Purchase'},
	],
	"Salary Slip": [
		{'fieldname': 'bank_payments', 'fieldtype': 'Currency', 'insert_after': 'cash_payments', 'label': 'Bank Payments'},
		{'fieldname': 'cash_payments', 'fieldtype': 'Currency', 'insert_after': 'custom_disbursement_details', 'label': 'Cash Payments'},
		{'fieldname': 'check_payments', 'fieldtype': 'Currency', 'insert_after': 'bank_payments', 'label': 'Check Payments'},
		{'fieldname': 'exchange_payments', 'fieldtype': 'Currency', 'insert_after': 'check_payments', 'label': 'Exchange Payments'},
		{'fieldname': 'custom_vacation_days', 'fieldtype': 'Float', 'insert_after': 'absent_days', 'label': 'Vacation Days'},
	],
	"Sales Invoice": [
		{'fieldname': 'custom_contract_number', 'fieldtype': 'Data', 'insert_after': 'custom_vendor_no', 'label': 'Contract number'},
		{'fieldname': 'custom_pro_number', 'fieldtype': 'Data', 'insert_after': 'custom_contract_number', 'label': 'PRO number'},
	],
	"Timesheet": [
		{'allow_on_submit': 1, 'fieldname': 'custom_approved', 'fieldtype': 'Check', 'insert_after': 'custom_mename_id', 'label': 'Approved', 'read_only': 1},
		{'fetch_from': 'parent_project.custom_mename_id', 'fieldname': 'custom_mename_id', 'fieldtype': 'Data', 'insert_after': 'parent_project', 'label': 'MenaME ID'},
		{'fetch_from': 'employee.custom_nationality', 'fieldname': 'nationality', 'fieldtype': 'Data', 'insert_after': 'department', 'label': 'Nationality', 'read_only': 1},
		{'fieldname': 'stand_by', 'fieldtype': 'Check', 'insert_after': 'section_break_5', 'label': 'Stand By'},
	],
	"Timesheet Detail": [
		{'fieldname': 'ot_hours_rate_', 'fieldtype': 'Float', 'insert_after': 'ot_hrs', 'label': 'OT Hours Rate '},
		{'fieldname': 'ot_hrs', 'fieldtype': 'Float', 'insert_after': 'working_hour_rate_', 'label': 'OT Hrs'},
		{'fieldname': 'working_hour_rate_', 'fieldtype': 'Float', 'insert_after': 'working_hours', 'label': 'Working Hour Rate '},
		{'fieldname': 'working_hours', 'fieldtype': 'Float', 'insert_after': 'hours', 'label': 'Working Hours'},
	],
	"Project": [{"fieldname": "custom_mename_id", "label": "MenaME ID", "fieldtype": "Data"}],
}

# The Purchasing KPI queries read workflow_state. Frappe fills it once a workflow exists.
WORKFLOW_STATE_DOCTYPES = (
	"Material Request",
	"Request for Quotation",
	"Supplier Quotation",
	"Purchase Order",
	"Purchase Receipt",
	"Purchase Invoice",
	"Blanket Order",
	"Payment Request",
)
WORKFLOW_STATE = {
	"fieldname": "workflow_state", "label": "Workflow State", "fieldtype": "Link",
	"options": "Workflow State", "hidden": 1, "no_copy": 1, "allow_on_submit": 1,
}


def execute():
	missing = {}
	wanted = {doctype: list(fields) for doctype, fields in FIELDS.items()}
	for doctype in WORKFLOW_STATE_DOCTYPES:
		wanted.setdefault(doctype, []).append(WORKFLOW_STATE)
	for doctype, fields in wanted.items():
		meta = frappe.get_meta(doctype)
		new = [dict(field) for field in fields if not meta.has_field(field["fieldname"])]
		if new:
			missing[doctype] = new
	create_custom_fields(missing, ignore_validate=True)
