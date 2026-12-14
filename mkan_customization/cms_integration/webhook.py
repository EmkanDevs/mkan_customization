"""Send Paid back to CMS when an Expense Claim is paid in ERPNext.

An Expense Claim becomes Paid through db_set inside hrms update_reimbursed_amount,
called from Payment Entry / Journal Entry hooks, so Expense Claim doc events do not
fire for it. We hook those documents instead, and the scheduler sweeps anything missed.
"""

import frappe
from frappe import _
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
	# a corrected (amended) claim takes over the CMS id of the cancelled one
	if doc.get("amended_from") and not doc.get("cms_claim_id"):
		_inherit_cms_id(doc)
	# claims submitted with "Is Paid" are Paid at once
	if doc.get("cms_claim_id") and not cint(doc.get("cms_paid_synced")):
		_enqueue(doc.name)


def _inherit_cms_id(doc):
	old = frappe.db.get_value(
		"Expense Claim", doc.amended_from,
		["cms_claim_id", "cms_posted_synced", "cms_paid_synced", "cms_status"], as_dict=True,
	)
	if not old or not old.cms_claim_id or cint(old.cms_paid_synced):
		return
	# cms_claim_id is unique, so clear it on the cancelled claim first
	frappe.db.set_value("Expense Claim", doc.amended_from, "cms_claim_id", None, update_modified=False)
	values = {
		"cms_claim_id": old.cms_claim_id,
		"cms_posted_synced": old.cms_posted_synced,
		"cms_status": old.cms_status,
	}
	frappe.db.set_value("Expense Claim", doc.name, values, update_modified=False)
	doc.update(values)


def patch_status(doc, status, purpose):
	"""PATCH a status for an Expense Claim to CMS.

	Returns (ok, error, response_text, url, body). On failure the claim's attempt counter goes up.
	"""
	body = {"Claim ID": doc.cms_claim_id, "Current Status": status}
	try:
		_parsed, res = request("PATCH", doc.cms_claim_id, body, purpose, doc.name)
	except CMSAPIError as e:
		frappe.db.set_value(
			"Expense Claim", doc.name, "cms_sync_attempts", cint(doc.cms_sync_attempts) + 1,
			update_modified=False,
		)
		frappe.log_error(title=f"CMS {purpose} failed: {doc.cms_claim_id}", message=str(e))
		return False, str(e), e.response_text, e.url, body
	return True, None, res.text, res.url, body


def send_paid(expense_claim):
	settings = get_settings()
	if not cint(settings.enabled):
		return
	doc = frappe.get_doc("Expense Claim", expense_claim)
	if not doc.cms_claim_id or doc.cms_paid_synced or doc.docstatus != 1 or doc.status != "Paid":
		return
	if doc.cms_status == (settings.posted_status or "Posted"):
		# CMS does not expose Posted rows, so a Paid update for them always gets HTTP 404
		text = _("CMS Paid was not sent: claim {0} is already Posted in CMS, which no longer accepts updates for it.").format(
			doc.cms_claim_id
		)
		if not frappe.db.exists(
			"Comment", {"reference_doctype": "Expense Claim", "reference_name": doc.name, "content": ["like", f"%{text}%"]}
		):
			doc.add_comment("Comment", text)
		return

	status = settings.paid_status or "Paid"
	ok, error, response, url, body = patch_status(doc, status, "Mark Paid")
	if ok:
		frappe.db.set_value(
			"Expense Claim", doc.name,
			{"cms_paid_synced": 1, "cms_status": status, "cms_sync_attempts": 0},
			update_modified=False,
		)

	frappe.get_doc(
		{
			"doctype": "Webhook Request Log",
			"reference_document": doc.name,
			"url": f"PATCH {url or settings.base_url}",
			"headers": frappe.as_json({"x-api-key": "********", "Content-Type": "application/json"}),
			"data": frappe.as_json(body),
			"response": response,
			"error": error,
			"user": frappe.session.user,
		}
	).insert(ignore_permissions=True)
	frappe.db.commit()
