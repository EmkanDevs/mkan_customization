app_name = "mkan_customization"
app_title = "Mkan Customization"
app_publisher = "Finbyz"
app_description = "Mkan"
app_email = "info@finbyz.tech"
app_license = "GPL-3.0"

# Apps
# ------------------

# required_apps = []

# Each item in the list will be shown as an app in the apps page
add_to_apps_screen = [
	{
		"name": app_name,
		"logo": "/assets/mkan_customization/images/mkan-logo.svg",
		"title": app_title,
		"route": "/desk/site-needs",
		"has_permission": "mkan_customization.check_app_permission",
		"sequence_id": 3,
	}
]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
app_include_css = "/assets/mkan_customization/css/supplier_purchase_da.css"
# app_include_js = "/assets/mkan_customization/js/mkan_customization.js"
# app_include_js = "/assets/mkan_customization/js/doctype_list.js"

# include js, css files in header of web template
# web_include_css = "/assets/mkan_customization/css/mkan_customization.css"
# web_include_js = "/assets/mkan_customization/js/mkan_customization.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "mkan_customization/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
doctype_js = {
            "Request for Quotation":"public/js/request_for_quotation.js",
            "Stock Entry":"public/js/stock_entry.js",
            "Purchase Order":"public/js/purchase_order.js",
            "Expense Claim":"public/js/expense_claim.js",
            "Supplier Quotation":"public/js/supplier_quotation.js",
            "Project":"public/js/project.js",
            "Purchase Receipt":"public/js/purchase_receipt.js",
            "Material Request":"public/js/material_request.js",
            "Sales Invoice":"public/js/sales_invoice.js",
            "Sales Order":"public/js/sales_order.js",
            "Employee":"public/js/employee.js",
            "Purchase Invoice":"public/js/purchase_invoice.js",
            "Journal Entry":"public/js/journal_entry.js",
            "Blanket Order":"public/js/blanket_order.js",
            "Item":"public/js/item.js",
            "Asset Movement":"public/js/asset_movement.js",
            "Timesheet" : "public/js/timesheet.js",
}


doctype_list_js = {
    "Timesheet": "public/js/timesheet_list.js",
    "Employee": "public/js/employee_list.js",
}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "mkan_customization/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# role_home_page = {
# 	"Role": "home_page"
# }

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
# jinja = {
# 	"methods": "mkan_customization.utils.jinja_methods",
# 	"filters": "mkan_customization.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "mkan_customization.install.before_install"
# after_install = "mkan_customization.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "mkan_customization.uninstall.before_uninstall"
# after_uninstall = "mkan_customization.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "mkan_customization.utils.before_app_install"
# after_app_install = "mkan_customization.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "mkan_customization.utils.before_app_uninstall"
# after_app_uninstall = "mkan_customization.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "mkan_customization.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# permission_query_conditions = {
# 	"Event": "frappe.desk.doctype.event.event.get_permission_query_conditions",
# }
has_permission = {
    "Report": "mkan_customization.mkan_customization.doc_events.restrict_reports.has_report_permission",
}

# DocType Class
# ---------------
# Override standard doctype classes

override_doctype_class = {
	"Expense Claim": "mkan_customization.mkan_customization.override.expense_claim.ExpenseClaim",
	"Asset Movement": "mkan_customization.mkan_customization.override.asset_movement.AssetMovement",
}

# Document Events
# ---------------
# Hook on document methods and events

doc_events = {
    "Supplier": {
        "before_rename": "mkan_customization.mkan_customization.doc_events.party_merge.before_rename",
        "after_rename": "mkan_customization.mkan_customization.doc_events.party_merge.after_rename",
    },
    "Customer": {
        "before_rename": "mkan_customization.mkan_customization.doc_events.party_merge.before_rename",
        "after_rename": "mkan_customization.mkan_customization.doc_events.party_merge.after_rename",
    },
    "Purchase Order":{
        "validate":"mkan_customization.mkan_customization.doc_events.purchase_order.after_insert"
    },
    "Material Request":{
        "validate":"mkan_customization.mkan_customization.doc_events.material_request.validate",
    },
    "Purchase Receipt":{
        "validate": [
            "mkan_customization.mkan_customization.doc_events.purchase_receipt.validate",
            "mkan_customization.mkan_customization.doc_events.accounting_dimension_validation.validate",
            "mkan_customization.mkan_customization.doc_events.project_dimension_validation.validate",
        ],
        "on_cancel":"mkan_customization.mkan_customization.doc_events.purchase_receipt.on_cancel",
        # after_insert removed: the petty cash fields are now set in purchase_receipt.validate
        # "after_insert":"mkan_customization.mkan_customization.doc_events.purchase_receipt.after_insert"
    },
    "Expense Claim":{
        "validate":"mkan_customization.mkan_customization.doc_events.expense_claim.validate",
        "on_cancel":"mkan_customization.mkan_customization.doc_events.expense_claim.on_cancel",
        "on_submit":"mkan_customization.cms_integration.webhook.on_expense_claim_submit",
    },
    "Supplier Quotation":{
        "on_cancel":"mkan_customization.mkan_customization.doc_events.supplier_quotation.on_cancel"
    },
    "Payment Request":{
        "on_submit":"mkan_customization.mkan_customization.doc_events.payment_request.on_submit"
    },
    "Payment Entry":{
        "on_update": "mkan_customization.mkan_customization.doc_events.payment_entry.on_update",
        "on_submit": [
            "mkan_customization.cms_integration.webhook.on_payment_entry",
            "mkan_customization.mkan_customization.doc_events.payment_entry.on_submit",
        ],
        "on_cancel": "mkan_customization.mkan_customization.doc_events.payment_entry.on_cancel",
        "validate": [
            "mkan_customization.mkan_customization.doc_events.accounting_dimension_validation.validate",
            "mkan_customization.mkan_customization.doc_events.project_dimension_validation.validate",
        ],
    },
    "Sales Invoice":{
        "validate": [
            "mkan_customization.mkan_customization.doc_events.accounting_dimension_validation.validate",
            "mkan_customization.mkan_customization.doc_events.project_dimension_validation.validate",
        ],
        "before_validate":"mkan_customization.mkan_customization.doc_events.sales_invoice.validate"
    },
    "PO Invoice Acknowledgement":{
        "before_save":"mkan_customization.mkan_customization.doc_events.po_invoice_acknowledgment.before_save",
        "validate":"mkan_customization.mkan_customization.doc_events.po_invoice_acknowledgment.validate"
    },
    "Purchase Invoice":{
        "before_validate": "mkan_customization.mkan_customization.doc_events.purchase_invoice.before_validate",
        "validate": [
            "mkan_customization.mkan_customization.doc_events.purchase_invoice.validate",
            "mkan_customization.mkan_customization.doc_events.accounting_dimension_validation.validate",
            "mkan_customization.mkan_customization.doc_events.project_dimension_validation.validate",
        ],
        "on_submit":"mkan_customization.mkan_customization.doc_events.purchase_invoice.on_submit",
        "on_cancel":"mkan_customization.mkan_customization.doc_events.purchase_invoice.on_cancel"
    },
    # "Sales Order":{
    #     "before_submit":"mkan_customization.mkan_customization.doc_events.sales_order.before_submit"
    # },
    "User": {
        "before_save": "mkan_customization.mkan_customization.doctype.role_allotment.role_allotment.on_user_before_save"
    },
    "User Role Request" : {
        # "validate" : "mkan_customization.mkan_customization.doctype.user_role_request.user_role_request.validate_role_request_child_rows"
    },
    "Item": {
        "validate": "mkan_customization.mkan_customization.doc_events.item.validate_stock_blanket_exclusivity",
        "before_insert": "mkan_customization.mkan_customization.doc_events.item.set_item_naming"
    },
    # "Blanket Order": {
    #     "on_submit": "mkan_customization.mkan_customization.doc_events.blanket_order.on_submit"
    # },
    "Journal Entry": {
        "on_submit": "mkan_customization.cms_integration.webhook.on_journal_entry",
        "before_validate": "mkan_customization.mkan_customization.doc_events.journal_entry.before_validate",
        "validate": [
            "mkan_customization.mkan_customization.doc_events.accounting_dimension_validation.validate",
            "mkan_customization.mkan_customization.doc_events.project_dimension_validation.validate",
            "mkan_customization.mkan_customization.doc_events.journal_entry.validate",
        ],
    },
    "Delivery Note": {
        "validate": [
            "mkan_customization.mkan_customization.doc_events.accounting_dimension_validation.validate",
            "mkan_customization.mkan_customization.doc_events.project_dimension_validation.validate",
        ],
    },
    "Asset Movement" :{
        "validate": "mkan_customization.mkan_customization.doc_events.asset_movement.set_target_project",
        "on_submit": "mkan_customization.mkan_customization.doc_events.asset_movement.update_asset_project",
        "before_cancel": "mkan_customization.mkan_customization.doc_events.asset_movement.block_movement_cancel_if_driver_history_submitted",
        "on_cancel": [
            "mkan_customization.mkan_customization.doc_events.asset_movement.update_asset_project",
            "mkan_customization.mkan_customization.doc_events.asset_movement.clear_assignment_link_on_cancel",
        ],
    },
    "IT Asset Management": {
        "validate": [
            "mkan_customization.mkan_customization.doc_events.asset_movement.validate_locked_assignment_rows",
            "mkan_customization.mkan_customization.doc_events.asset_movement.validate_single_new_assignment_row",
        ],
        "on_update": "mkan_customization.mkan_customization.doc_events.asset_movement.create_asset_movement",
    },
    "Driver History": {
        "on_submit": "mkan_customization.mkan_customization.doc_events.asset_movement.create_asset_movement_on_submit",
        "before_cancel": "mkan_customization.mkan_customization.doc_events.asset_movement.cancel_asset_movements",
    },
    "Equipment Log Register": {
        "on_submit": "mkan_customization.mkan_customization.doc_events.asset_movement.create_equipment_log_movements",
        "before_cancel": "mkan_customization.mkan_customization.doc_events.asset_movement.cancel_asset_movements",
    },
    
    "Stock Entry": {
        "validate": "mkan_customization.mkan_customization.doc_events.stock_entry.validate",
    },

}

# Scheduled Tasks
# ---------------

scheduler_events = {
    "cron": {
        "*/15 * * * *": ["mkan_customization.cms_integration.sync.run_scheduled_fetch"],
        "*/10 * * * *": ["mkan_customization.cms_integration.sync.retry_failed"],
    },
    # "all": [
	# 	"mkan_customization.mkan_customization.doctype.lodge_available_rooms.lodge_available_rooms.update_room_capacities",
    #     "mkan_customization.mkan_customization.doc_events.payment_request.update_payment_entry_count_in_request",
    #     "mkan_customization.mkan_customization.doctype.helpdesk_request.helpdesk_request.check_and_close_timeout_tickets"
	# ],
    "hourly": [
        "mkan_customization.mkan_customization.doctype.helpdesk_request.helpdesk_request.check_and_close_timeout_tickets"
    ],
    "daily": [
        "mkan_customization.mkan_customization.doctype.gov_document_expiration.gov_document_expiration.renewal_status",
        "mkan_customization.mkan_customization.doctype.gov_document_expiration.gov_document_expiration.send_expiration_reminders",
        "mkan_customization.mkan_customization.doctype.rental_contract.rental_contract.send_rental_reminders_electric_and_water",
        "mkan_customization.mkan_customization.doctype.rental_contract.rental_contract.send_rent_payment_reminders",
        
    ],
    "daily_maintenance": [
        "mkan_customization.mkan_customization.override.asset.post_depreciation_entries",
    ]
}

# Testing
# -------

# before_tests = "mkan_customization.install.before_tests"

# Overriding Methods
# ------------------------------
#
override_whitelisted_methods = {
	"erpnext.stock.doctype.material_request.material_request.make_request_for_quotation": "mkan_customization.mkan_customization.override.material_request.make_request_for_quotation",
    "erpnext.buying.doctype.request_for_quotation.request_for_quotation.make_supplier_quotation_from_rfq":"mkan_customization.mkan_customization.override.request_for_quotation.make_supplier_quotation_from_rfq",
    "frappe.desk.form.assign_to.add":"mkan_customization.mkan_customization.override.assign_to.add",
    "erpnext.stock.doctype.material_request.material_request.make_stock_entry":"mkan_customization.mkan_customization.override.material_request.make_stock_entry",
    "erpnext.stock.doctype.material_request.material_request.make_purchase_order":"mkan_customization.mkan_customization.override.purchase_order_mr.make_purchase_order",
    "erpnext.buying.doctype.supplier_quotation.supplier_quotation.make_purchase_order":"mkan_customization.mkan_customization.override.purchase_order_sq.make_purchase_order",
    "erpnext.stock.doctype.stock_entry.stock_entry.make_stock_in_entry":"mkan_customization.mkan_customization.override.stock_entry.make_stock_in_entry",
    "erpnext.accounts.doctype.journal_entry.journal_entry.get_account_details_and_party_type": "mkan_customization.mkan_customization.override.journal_entry.get_account_details_and_party_type",
    "erpnext.assets.doctype.asset.asset.make_asset_movement": "mkan_customization.mkan_customization.override.asset.make_asset_movement",
}
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]



# Request Events
# ----------------
# before_request = ["mkan_customization.utils.before_request"]
# after_request = ["mkan_customization.utils.after_request"]

# Job Events
# ----------
# before_job = ["mkan_customization.utils.before_job"]
# after_job = ["mkan_customization.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"mkan_customization.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

fixtures = [
    {
        "dt": "Custom Field",
        "filters": {"module": ["in", ["Mkan Customization", "CMS Integration"]]},
    },
    {
        "dt": "Property Setter",
        "filters": {
            "module": ["in", ["Mkan Customization"]]
        },
    },
    {
        "doctype": "Workspace",
        "filters": {"name": ["in", ["Notification View"]]},
        "data": [
            {
                "name": "Notification View",
                "title": "Notification View",
                "content": "[{\"id\":\"2a9Wf9dDr6\",\"type\":\"custom_block\",\"data\":{\"custom_block_name\":\"notification_list\",\"col\":12}}]",
            }
        ]
    },
    {
        "dt": "Workflow State",
        "filters": [
            ["name", "in", [
                "Draft", "Approved", "Rejected", "Pending Technical/Quality", "Pending Procurement", "Pending Finance",
                # Already in workflow_state.json (used by New Item Request Approval)
                "To Approve",
                # New Requisition Approval
                "Pending", "Work In Progress", "Completed",
                # User Role Request
                "Send for Approval", "Approve by Assigned Approver", "Send for Approval (System Manager)",
                "Approve by System Manager", "Closed", "Cancelled",
                # Purchase Receipt V0.2
                "Pending Approval (Accounting)", "Pending Approval (Project Manager)", "Pending Approval(Department Head)", "Submitted", "Withdrawn",
            ]]
        ]
    },
    {
        "dt": "Workflow Action Master",
        "filters": [
            ["name", "in", [
                "Review", "Approve", "Reject", "Submit for Approval",
                # Used by New Requisition Approval and User Role Request
                "Submit", "Cancel", "Send for Approval",
                # Purchase Receipt V0.2
                "Withdraw", "Reroute",
            ]]
        ]
    },
    {
        "dt": "Workflow",
        "filters": [
            ["name", "in", [
                "PO Amendment Log Approval",
                # Already in workflow.json
                "New Item Request Approval",
                # Added 27 Nov 2026
                "User Role Request", "New Requisition Approval",
                "Purchase Receipt V0.2",
            ]]
        ]
    },
    {
        # Roles used by the workflows above
        "dt": "Role",
        "filters": [
            ["name", "in", ["Approver", "Requester", "Requisition Approval"]]
        ]
    },
]

from mkan_customization.mkan_customization.override.workflow_action import get_users_next_action_data_for_workflow
import frappe.workflow.doctype.workflow_action.workflow_action as workflow_action_module
workflow_action_module.get_users_next_action_data = get_users_next_action_data_for_workflow

from mkan_customization.mkan_customization.override.asset import _make_journal_entry_for_depreciation
import erpnext.assets.doctype.asset.depreciation as depreciation_module

depreciation_module._make_journal_entry_for_depreciation = (
    _make_journal_entry_for_depreciation
)

from mkan_customization.mkan_customization.override.journal_entry import apply_monkey_patches
apply_monkey_patches()



# Features ported from custom_addons (incharge bench)
def _add_event(doctype, event, method):
	events = doc_events.setdefault(doctype, {})
	current = events.get(event, [])
	events[event] = [*(current if isinstance(current, list) else [current]), method]


for _event in ("validate", "after_insert", "on_trash"):
	_add_event("Asset Repair", _event, "mkan_customization.mkan_customization.asset_repair.repair." + _event)
for _event in ("on_update", "on_submit", "on_cancel", "after_delete"):
	_add_event("Asset Repair", _event, "mkan_customization.mkan_customization.asset_repair.repair.keep_asset_out_of_order")
for _event in ("on_submit", "before_cancel", "on_cancel"):
	_add_event("Stock Entry", _event, "mkan_customization.mkan_customization.asset_repair.material_issue." + _event)
_add_event("Salary Component", "validate", "mkan_customization.mkan_customization.doc_events.salary_component.validate")
doctype_js['Asset Repair'] = "public/js/asset_repair.js"
doctype_js['Medical Insurance Sheet'] = "public/js/medical_insurance_sheet_list.js"
doctype_list_js = {**globals().get("doctype_list_js", {}), 'Medical Insurance Sheet': "public/js/medical_insurance_sheet_list.js"}
doctype_js['Rental Equipment Timesheet'] = "public/js/rental_equipment_timesheet_list.js"
doctype_list_js = {**globals().get("doctype_list_js", {}), 'Rental Equipment Timesheet': "public/js/rental_equipment_timesheet_list.js"}
doctype_js['Salary Slip'] = "public/js/salary_slip_list.js"
doctype_list_js = {**globals().get("doctype_list_js", {}), 'Salary Slip': "public/js/salary_slip_list.js"}
app_include_js = [
	"https://cdn.jsdelivr.net/npm/xlsx/dist/xlsx.full.min.js",
	"/assets/mkan_customization/js/report_print_fix.js",
]
