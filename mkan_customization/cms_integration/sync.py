"""Pull claims from CMS, create Expense Claims, tell CMS they are Posted."""

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, flt, get_datetime, getdate, now_datetime, nowdate

from frappe.integrations.utils import create_request_log

from mkan_customization.cms_integration.api_client import CMSAPIError, get_settings, request

MAX_ATTEMPTS = 5
TOTAL_TOLERANCE = 0.10  # CMS VAT is not always exactly 15%, ERPNext uses the rate on the ex-VAT amount
PAGE_SIZE = 100
PAGE_LIMIT = 50
LIST_KEYS = ("data", "message", "result", "results", "claims", "items", "value")


# ---------------------------------------------------------------- helpers
def _g(row, key):
	"""Read a CMS field, tolerant to case and underscores."""
	if key in row:
		return row[key]
	norm = key.lower().replace(" ", "").replace("_", "")
	for k, v in row.items():
		if str(k).lower().replace(" ", "").replace("_", "") == norm:
			return v
	return None


def normalise_rows(payload):
	"""Return a list of claim line dicts from a list or a wrapped response."""
	if isinstance(payload, list):
		return [r for r in payload if isinstance(r, dict)]
	if isinstance(payload, dict):
		for key in LIST_KEYS:
			if isinstance(payload.get(key), list):
				return [r for r in payload[key] if isinstance(r, dict)]
		if _g(payload, "Claim ID"):
			return [payload]
	return []


def group_by_claim(rows):
	claims = {}
	for row in rows:
		cid = _g(row, "Claim ID")
		if cid:
			claims.setdefault(str(cid).strip(), []).append(row)
	return claims


def get_employee(email, employee_id=None):
	"""CMS 'Submitted By' is the Employee ID. Fall back to the email."""
	if employee_id:
		employee_id = str(employee_id).strip()
		emp = frappe.db.get_value("Employee", {"name": employee_id, "status": "Active"}, "name") or (
			frappe.db.get_value("Employee", {"employee_number": employee_id, "status": "Active"}, "name")
		)
		if emp:
			return emp
	if not email:
		return None
	email = email.strip()
	emp = frappe.db.get_value("Employee", {"user_id": email, "status": "Active"}, "name")
	if emp:
		return emp
	for field in ("company_email", "personal_email", "prefered_email"):
		emp = frappe.db.get_value("Employee", {field: email, "status": "Active"}, "name")
		if emp:
			return emp
	return None


def log_skip(claim_id, lines, reason):
	"""Record a skipped claim in Integration Request, once per claim and reason."""
	if frappe.db.exists(
		"Integration Request",
		{"integration_request_service": "CMS Exposed Accounts", "request_description": "Skipped Claim",
		 "request_id": claim_id, "error": reason, "status": "Failed"},
	):
		return
	create_request_log(
		data=lines,
		service_name="CMS Exposed Accounts",
		request_description="Skipped Claim",
		request_id=claim_id,
		error=reason,
		status="Failed",
		reference_doctype=None,
	)


def clear_skip_logs(claim_id):
	for name in frappe.get_all(
		"Integration Request",
		{"request_description": "Skipped Claim", "request_id": claim_id, "status": "Failed"},
		pluck="name",
	):
		frappe.db.set_value("Integration Request", name, "status", "Completed")


def vat_rate(ex_vat, vat):
	return round(flt(vat) / flt(ex_vat) * 100, 9) if flt(ex_vat) else 0


# ---------------------------------------------------------------- create
def create_expense_claim(claim_id, lines, settings):
	first = lines[0]
	status = _g(first, "Current Status")
	email = _g(first, "Submitter Email")
	submitted_by = _g(first, "Submitted By")
	employee = get_employee(email, submitted_by)
	if not employee:
		raise frappe.ValidationError(
			_("No active Employee found for Submitted By {0} / email {1}").format(submitted_by, email)
		)

	code_map = {
		r.cms_expense_code.strip().lower(): r for r in settings.expense_code_map if r.expense_claim_type
	}
	company = settings.company or frappe.db.get_value("Employee", employee, "company")
	approver_email = _g(first, "Approver Email")
	approved_by = _g(first, "Approved By")
	approver = approver_email if approver_email and frappe.db.exists("User", approver_email) else None
	if not approver and approved_by:
		approver_emp = get_employee(approver_email, approved_by)
		approver = frappe.db.get_value("Employee", approver_emp, "user_id") if approver_emp else None

	approved = bool(approver_email or _g(first, "Approved By"))
	stage = settings.create_stage or "Draft"
	submit = stage == "Approved and Submitted" or (stage == "Follow CMS Approver" and approved)

	doc = frappe.new_doc("Expense Claim")
	doc.employee = employee
	doc.company = company
	doc.posting_date = nowdate()
	doc.cms_claim_id = claim_id
	doc.cms_status = status
	doc.expense_approver = approver
	doc.payable_account = settings.payable_account or frappe.get_cached_value(
		"Company", company, "default_expense_claim_payable_account"
	)
	if submit and not doc.payable_account:
		raise frappe.ValidationError(_("Payable Account is not set in CMS Integration Settings"))
	doc.approval_status = "Approved" if submit else "Draft"
	doc.remark = _("Imported from CMS claim {0}. Submitted by {1}, approved by {2}.").format(
		claim_id, submitted_by or email, approved_by or approver_email or "-"
	)

	expected_total = 0
	for line in lines:
		code = str(_g(line, "Expense Code") or "").strip()
		mapped = code_map.get(code.lower())
		expense_type = mapped.expense_claim_type if mapped else settings.default_expense_type
		if not expense_type:
			raise frappe.ValidationError(_("CMS Expense Code {0} has no Expense Claim Type in CMS Integration Settings").format(code))
		ex_vat = flt(_g(line, "Amount Ex VAT"))
		vat = flt(_g(line, "VAT Amount"))
		if vat and not settings.vat_account_head:
			raise frappe.ValidationError(_("VAT Account Head is not set in CMS Integration Settings"))
		expected_total += ex_vat + vat
		row = doc.append(
			"expenses",
			{
				"expense_date": getdate(_g(line, "Invoice Date")),
				"expense_type": expense_type,
				"description": _g(line, "Expense Description"),
				"default_account": (mapped.expense_account if mapped else None) or settings.default_expense_account,
				"amount": ex_vat,
				"sanctioned_amount": ex_vat,
				"cost_center": (mapped.cost_center if mapped and mapped.cost_center else None)
				or settings.default_cost_center,
			},
		)
		# The custom field has a fixed default account from another company, so set it after append
		row.custom_account_head = settings.vat_account_head if vat else ""
		row.custom_rate = vat_rate(ex_vat, vat) if vat else 0

	frappe.db.savepoint("cms_claim")
	try:
		doc.insert(ignore_permissions=True)
		# mkan_customization rebuilds the tax rows after the standard totals run, so the first
		# save leaves VAT out of grand_total. A second save puts it in.
		doc.save(ignore_permissions=True)
		diff = flt(doc.grand_total) - expected_total
		if abs(diff) > TOTAL_TOLERANCE:
			raise frappe.ValidationError(
				_("Total mismatch for {0}: ERPNext {1}, CMS {2}").format(
					claim_id, doc.grand_total, expected_total
				)
			)
		if abs(diff) >= 0.01:
			doc.db_set(
				"remark",
				f"{doc.remark} CMS total {expected_total}, ERPNext total {doc.grand_total} (VAT rounding).",
			)
		if submit:
			doc.submit()
	except Exception:
		frappe.db.rollback(save_point="cms_claim")
		raise
	return doc


def finish_import(expense_claim, settings):
	"""After import: tell CMS Posted, unless the setting says to skip that step."""
	if cint(settings.skip_posted_update):
		# nothing to send, so mark the step done and keep it out of the retry job
		frappe.db.set_value("Expense Claim", expense_claim, "cms_posted_synced", 1, update_modified=False)
		return True
	return mark_posted(expense_claim)


def mark_posted(expense_claim):
	settings = get_settings()
	doc = frappe.get_doc("Expense Claim", expense_claim)
	body = {"Claim ID": doc.cms_claim_id, "Current Status": settings.posted_status or "Posted"}
	try:
		request("PATCH", doc.cms_claim_id, body, "Mark Posted", doc.name)
	except CMSAPIError as e:
		frappe.db.set_value(
			"Expense Claim", doc.name, "cms_sync_attempts", cint(doc.cms_sync_attempts) + 1,
			update_modified=False,
		)
		frappe.log_error(title=f"CMS mark Posted failed: {doc.cms_claim_id}", message=str(e))
		return False
	frappe.db.set_value(
		"Expense Claim", doc.name,
		{"cms_posted_synced": 1, "cms_status": body["Current Status"], "cms_sync_attempts": 0},
		update_modified=False,
	)
	return True


# ---------------------------------------------------------------- fetch
def fetch_claims():
	"""Fetch from CMS and import new claims. Returns a summary dict."""
	settings = get_settings()
	summary = {"fetched": 0, "created": 0, "skipped": 0, "errors": []}

	rows, skip = [], 0
	for _page in range(PAGE_LIMIT):
		payload, _res = request(
			"GET", purpose="Fetch Claims", params={"$skip": skip, "$top": PAGE_SIZE}
		)
		page = normalise_rows(payload)
		rows += page
		more = payload.get("hasMore") if isinstance(payload, dict) else False
		if not page or not more:
			break
		skip += len(page)
	claims = group_by_claim(rows)
	summary["fetched"] = len(claims)

	skip_status = {s for s in (settings.posted_status or "Posted", settings.paid_status or "Paid")}
	for claim_id, lines in claims.items():
		status = _g(lines[0], "Current Status")
		if settings.new_claim_status and status != settings.new_claim_status:
			summary["skipped"] += 1
			continue
		existing = frappe.db.get_value("Expense Claim", {"cms_claim_id": claim_id}, "name")
		if existing:
			summary["skipped"] += 1
			continue
		if not settings.new_claim_status and status in skip_status:
			summary["skipped"] += 1
			continue
		try:
			doc = create_expense_claim(claim_id, lines, settings)
			frappe.db.commit()
			summary["created"] += 1
			clear_skip_logs(claim_id)
			finish_import(doc.name, settings)
			frappe.db.commit()
		except Exception as e:
			frappe.db.rollback()
			reason = str(e)
			if not isinstance(e, frappe.ValidationError):
				reason = f"Unexpected error: {e}"
				frappe.log_error(title=f"CMS import failed: {claim_id}", message=frappe.get_traceback())
			summary["skipped"] += 1
			summary["errors"].append(f"{claim_id}: {reason}")
			log_skip(claim_id, lines, reason)
			frappe.db.commit()
	return summary


def _record(summary):
	text = "Fetched {fetched}, created {created}, skipped {skipped} (with reason: {n}, see Integration Request, Skipped Claim)".format(
		n=len(summary["errors"]), **summary
	)
	if summary["errors"]:
		text += "\n" + "\n".join(summary["errors"][:10])
	frappe.db.set_single_value(
		"CMS Integration Settings", {"last_fetch_on": now_datetime(), "last_fetch_result": text}
	)
	frappe.db.commit()
	return text


# ---------------------------------------------------------------- jobs
def run_scheduled_fetch():
	settings = get_settings()
	if not cint(settings.enabled):
		return
	if settings.last_fetch_on and get_datetime(settings.last_fetch_on) > add_to_date(
		now_datetime(), minutes=-(cint(settings.fetch_interval) or 15) + 1
	):
		return
	try:
		_record(fetch_claims())
	except CMSAPIError as e:
		frappe.log_error(title="CMS fetch failed", message=str(e))
		frappe.db.set_single_value(
			"CMS Integration Settings", {"last_fetch_on": now_datetime(), "last_fetch_result": f"Failed: {e}"}
		)


def retry_failed():
	"""Re-send Posted and Paid updates that did not reach CMS."""
	from mkan_customization.cms_integration.webhook import send_paid

	if not cint(get_settings().enabled):
		return
	for name in frappe.get_all(
		"Expense Claim",
		filters={"cms_claim_id": ["is", "set"], "cms_posted_synced": 0, "docstatus": ["<", 2],
		         "cms_sync_attempts": ["<", MAX_ATTEMPTS]},
		pluck="name",
	):
		finish_import(name, get_settings())
		frappe.db.commit()
	for name in frappe.get_all(
		"Expense Claim",
		filters={"cms_claim_id": ["is", "set"], "cms_posted_synced": 1, "cms_paid_synced": 0,
		         "status": "Paid", "docstatus": 1, "cms_sync_attempts": ["<", MAX_ATTEMPTS]},
		pluck="name",
	):
		send_paid(name)
		frappe.db.commit()


# ---------------------------------------------------------------- buttons
@frappe.whitelist()
def test_connection():
	frappe.only_for(("System Manager", "Accounts Manager"))
	payload, res = request("GET", purpose="Test Connection")
	return _("Connected, HTTP {0}. {1} claim line(s) returned. See Integration Request for the raw response.").format(
		res.status_code, len(normalise_rows(payload))
	)


@frappe.whitelist()
def fetch_now():
	frappe.only_for(("System Manager", "Accounts Manager"))
	return _record(fetch_claims())


@frappe.whitelist()
def resend_to_cms(expense_claim):
	"""Manual retry for one claim, resets the attempt counter."""
	frappe.only_for(("System Manager", "Accounts Manager"))
	from mkan_customization.cms_integration.webhook import send_paid

	frappe.db.set_value("Expense Claim", expense_claim, "cms_sync_attempts", 0, update_modified=False)
	if not frappe.db.get_value("Expense Claim", expense_claim, "cms_posted_synced"):
		finish_import(expense_claim, get_settings())
	send_paid(expense_claim)
