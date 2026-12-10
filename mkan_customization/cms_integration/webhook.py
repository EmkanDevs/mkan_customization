"""Send Paid back to CMS when an Expense Claim is paid in ERPNext.

An Expense Claim becomes Paid through db_set inside hrms update_reimbursed_amount,
called from Payment Entry / Journal Entry hooks, so Expense Claim doc events do not
fire for it. We hook those documents instead, and the scheduler sweeps anything missed.
"""

import frappe
from frappe.utils import cint

from mkan_customization.cms_integration.api_client import CMSAPIError, get_settings, request


def _enqueue(expense_claim):
	frappe.enqueue(
		"mkan_customization.cms_integration.webhook.send_paid",
		expense_claim=expense_claim,
		queue="short",
		enqueue_after_commit=True,
		job_id=f"cms_paid_{expense_claim}",
		deduplicate=True,
	)


def _claims_with_cms_id(names):
	names = [n for n in set(names) if n]
	if not names:
		return []
	return frappe.get_all(
		"Expense Claim",
		filters={"name": ["in", names], "cms_claim_id": ["is", "set"], "cms_paid_synced": 0},
		pluck="name",
	)


def on_payment_entry(doc, method=None):
	names = [r.reference_name for r in doc.references if r.reference_doctype == "Expense Claim"]
	for name in _claims_with_cms_id(names):
		_enqueue(name)


def on_journal_entry(doc, method=None):
	names = [r.reference_name for r in doc.accounts if r.reference_type == "Expense Claim"]
	for name in _claims_with_cms_id(names):
		_enqueue(name)


def on_expense_claim_submit(doc, method=None):
	# claims submitted with "Is Paid" are Paid at once
	if doc.get("cms_claim_id") and not cint(doc.get("cms_paid_synced")):
		_enqueue(doc.name)


def send_paid(expense_claim):
	settings = get_settings()
	if not cint(settings.enabled):
		return
	doc = frappe.get_doc("Expense Claim", expense_claim)
	if not doc.cms_claim_id or doc.cms_paid_synced or doc.docstatus != 1 or doc.status != "Paid":
		return

	body = {"Claim ID": doc.cms_claim_id, "Current Status": settings.paid_status or "Paid"}
	url = settings.base_url.rstrip("/") + "/" + doc.cms_claim_id
	error = response = None
	try:
		parsed, res = request("PATCH", doc.cms_claim_id, body, "Mark Paid", doc.name)
		response = res.text
	except CMSAPIError as e:
		error = str(e)
		response = e.response_text
		frappe.db.set_value(
			"Expense Claim", doc.name, "cms_sync_attempts", cint(doc.cms_sync_attempts) + 1,
			update_modified=False,
		)
		frappe.log_error(title=f"CMS mark Paid failed: {doc.cms_claim_id}", message=error)
	else:
		frappe.db.set_value(
			"Expense Claim", doc.name,
			{"cms_paid_synced": 1, "cms_status": body["Current Status"], "cms_sync_attempts": 0},
			update_modified=False,
		)

	frappe.get_doc(
		{
			"doctype": "Webhook Request Log",
			"reference_document": doc.name,
			"url": f"PATCH {url}",
			"headers": frappe.as_json({"x-api-key": "********", "Content-Type": "application/json"}),
			"data": frappe.as_json(body),
			"response": response,
			"error": error,
			"user": frappe.session.user,
		}
	).insert(ignore_permissions=True)
	frappe.db.commit()
