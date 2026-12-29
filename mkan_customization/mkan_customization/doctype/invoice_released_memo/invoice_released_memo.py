# Copyright (c) 2025, Finbyz and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class InvoicereleasedMemo(Document):
	def validate(self):
		for row in self.invoice_released_memo_detail:
			if row.contract__quantity and row.unit_rate:
				row.contract_price = row.contract__quantity * row.unit_rate
			if row.current_quantity and row.previous_quantity:
				row.accumulate_quantity = row.current_quantity + row.previous_quantity

@frappe.whitelist()
def get_matching_work_progress_reports(doctype, txt, searchfield, start, page_len, filters):
	frappe.has_permission("Invoice released Memo", "read", throw=True)
	if not filters:
		return []

	return frappe.db.sql("""
		SELECT name
		FROM `tabWork Progress Report`
		WHERE
			project = %(project_no)s
			AND sub_contractor = %(vendor)s
			AND project_sub_contracts = %(project_sub_contracts)s
			AND name LIKE %(txt)s
	""", {
		"project_no": filters.get("project_no"),
		"vendor": filters.get("vendor"),
		"project_sub_contracts": filters.get("project_sub_contracts"),
		"txt": "%" + txt + "%"
	})


@frappe.whitelist(methods=["POST"])
def set_work_progress_report(invoice_name: str, work_progress_report: str):
	"""Connect a Work Progress Report to a submitted memo.

	Projects Managers can write the memo but cannot read Work Progress Report, so the report is not
	permission checked. It must match the memo instead, by the same rule as the picker.
	"""
	memo = frappe.get_doc("Invoice released Memo", invoice_name)
	memo.check_permission("write")

	matches = memo.project_no and memo.vendor and memo.project_sub_contracts and frappe.db.exists(
		"Work Progress Report",
		{
			"name": str(work_progress_report),
			"project": memo.project_no,
			"sub_contractor": memo.vendor,
			"project_sub_contracts": memo.project_sub_contracts,
		},
	)
	if not matches:
		frappe.throw(
			_("Work Progress Report {0} does not match the project, vendor and sub-contract of this memo.").format(
				work_progress_report
			)
		)

	memo.db_set("work_progress_report", work_progress_report, update_modified=False)
	return _("Work Progress Report set successfully.")
