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
# add_to_apps_screen = [
# 	{
# 		"name": "mkan_customization",
# 		"logo": "/assets/mkan_customization/logo.png",
# 		"title": "Mkan Customization",
# 		"route": "/mkan_customization",
# 		"has_permission": "mkan_customization.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
app_include_css = [
	"/assets/mkan_customization/css/supplier_purchase_da.css",
	"/assets/mkan_customization/css/recruitment_control_center.css",
    
]
app_include_js = [
	"/assets/mkan_customization/js/excel_export.js?v=1.4",
]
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
            "Purchase Order": "public/js/purchase_order.js",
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
after_install = "mkan_customization.install.after_install"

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
# 	"Warehouse Staff Evaluation": "mkan_customization.warehouse_kpi.scope.get_evaluation_permission_query_conditions",
# }
# has_permission = {
#     "Report": "mkan_customization.mkan_customization.doc_events.restrict_reports.has_report_permission",
#     "Warehouse Staff Evaluation": "mkan_customization.warehouse_kpi.scope.has_evaluation_permission",
# }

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
    "Project": {
        "validate": "mkan_customization.mkan_customization.doc_events.project.fix_null_costing",
    },
    "Purchase Order":{
        "validate": [
            "mkan_customization.mkan_customization.doc_events.purchase_order.after_insert",
            "mkan_customization.mkan_customization.doc_events.additional_discount.set_percentage_from_discount_amount",
            "mkan_customization.mkan_customization.doc_events.spare_parts.set_is_spare_parts",
        ],
        # "on_update": "mkan_customization.mkan_customization.doctype.po_amendment_log.po_amendment_log.on_purchase_order_change",
        # "on_submit": "mkan_customization.mkan_customization.doctype.po_amendment_log.po_amendment_log.on_purchase_order_change",
        # "on_cancel": "mkan_customization.mkan_customization.doctype.po_amendment_log.po_amendment_log.on_purchase_order_change",
        # "on_update_after_submit": "mkan_customization.mkan_customization.doctype.po_amendment_log.po_amendment_log.on_purchase_order_change",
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
        "after_insert":"mkan_customization.mkan_customization.doc_events.purchase_receipt.after_insert",
    },
    "Expense Claim":{
        "validate":"mkan_customization.mkan_customization.doc_events.expense_claim.validate",
        "on_cancel":"mkan_customization.mkan_customization.doc_events.expense_claim.on_cancel",
    },
    "Supplier Quotation":{
        "on_cancel":"mkan_customization.mkan_customization.doc_events.supplier_quotation.on_cancel"
    },
    "Payment Request":{
        "on_submit":"mkan_customization.mkan_customization.doc_events.payment_request.on_submit"
    },
    "Payment Entry":{
        "on_update": "mkan_customization.mkan_customization.doc_events.payment_entry.on_update",
        "on_submit": "mkan_customization.mkan_customization.doc_events.payment_entry.on_submit",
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
        # "on_cancel": "mkan_customization.mkan_customization.doc_events.asset_movement.update_asset_project",
        "before_cancel": "mkan_customization.mkan_customization.doc_events.asset_movement.block_movement_cancel_if_driver_history_submitted",
        "on_cancel": [
            "mkan_customization.mkan_customization.doc_events.asset_movement.update_asset_project",
            "mkan_customization.mkan_customization.doc_events.asset_movement.clear_assignment_link_on_cancel",
        ],
    },

    "IT Asset Management": {
        # "validate": "mkan_customization.mkan_customization.doc_events.asset_movement.validate_locked_assignment_rows",
        "validate": [
            "mkan_customization.mkan_customization.doc_events.asset_movement.validate_locked_assignment_rows",
            "mkan_customization.mkan_customization.doc_events.asset_movement.validate_single_new_assignment_row",
            # "mkan_customization.mkan_customization.doc_events.asset_movement.validate_location_locked",
        ],
        "on_update": "mkan_customization.mkan_customization.doc_events.asset_movement.create_asset_movement",
    },
    "Driver History": {
        # "on_update": "mkan_customization.mkan_customization.doc_events.asset_movement.create_asset_movement",
        "on_submit": "mkan_customization.mkan_customization.doc_events.asset_movement.create_asset_movement_on_submit",
        "before_cancel": "mkan_customization.mkan_customization.doc_events.asset_movement.cancel_asset_movements",
    },
    "Equipment Log Register": {
        # "on_update": "mkan_customization.mkan_customization.doc_events.asset_movement.create_equipment_log_movements",
        "on_submit": "mkan_customization.mkan_customization.doc_events.asset_movement.create_equipment_log_movements",
        "before_cancel": "mkan_customization.mkan_customization.doc_events.asset_movement.cancel_asset_movements",
    },
    "Stock Entry": {
        "validate": "mkan_customization.mkan_customization.doc_events.stock_entry.validate",
    },
    "Account": {
        "validate": "mkan_customization.mkan_customization.doc_events.account.validate",
    },

}

# Live updates for the IT Staff Performance page (it_kpi/live.py). Added to any handlers above, not in place of them.
# Keep this list the same as it_kpi.live.DOCTYPES.
for _doctype in ("Helpdesk Request", "Request New SIM", "SIM Management", "IT Asset Management", "Task", "Project", "ToDo"):
    _events = doc_events.setdefault(_doctype, {})
    for _event in ("on_change", "on_trash"):
        _current = _events.get(_event) or []
        _events[_event] = [*([_current] if isinstance(_current, str) else _current), "mkan_customization.it_kpi.live.notify"]


# Scheduled Tasks
# ---------------

# Lets Repost Accounting Ledger rebuild GL Entry for these; ERPNext ignores them otherwise.
repost_allowed_doctypes = ["Stock Entry", "Expense Claim"]

scheduler_events = {
    "cron": {
        "0 7 * * *": [
            "mkan_customization.it_kpi.weekly_email.send_if_due"
        ]
    },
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
    "erpnext.assets.doctype.asset.asset.make_asset_movement":"mkan_customization.mkan_customization.override.asset.make_asset_movement",
    "erpnext.accounts.doctype.journal_entry.journal_entry.get_account_details_and_party_type": "mkan_customization.mkan_customization.override.journal_entry.get_account_details_and_party_type"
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
        "filters": {"name": ["in", ["Asset Movement Item-custom_source_project", "Asset Movement Item-custom_target_project", "Asset-custom_project", "Asset Movement Item-department","Driver History-custom_asset_movement", "IT Asset Assigned User2-custom_asset_movement", "Material Request-custom_is_created_from_task", "Account-custom_party_required_employee", "Account-custom_required_party_type","Stock Entry-custom_material_request_references", "Stock Entry-custom_reference_documents",]]},
    },
    {
        "dt": "Property Setter",
        "filters": {
            "module": ["in", ["Mkan Customization"]]
        },
    },
    {
        "dt": "Workflow State",
        "filters": {"name": ["in", ["Draft", "Pending Approval", "Approved", "Rejected", "Cancelled", "Withdrawn", "Send for Approval", "Pending Approval (Project Manager)", "Pending Approval (Accounting)", "Pending Approval(Department Head)", "Submitted"]]},
    },
    {
        "dt": "Workflow Action Master",
        "filters": {"name": ["in", ["Send for Approval", "Approve", "Reject", "Return for Correction", "Reopen", "Cancel", "Withdraw", "Submit", "Reroute"]]},
    },
    {
        "dt": "Workflow",
        "filters": {"name": ["in", ["PO Amendment Log Approval", "Purchase Receipt V0.2"]]},
    },    
    {
        "dt": "Timesheet",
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
    }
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
