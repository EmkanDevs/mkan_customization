"""Pull claims from CMS, create Expense Claims, tell CMS they are Posted."""

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, flt, get_datetime, getdate, now_datetime, nowdate

from frappe.integrations.utils import create_request_log
from frappe.utils.background_jobs import is_job_enqueued
from frappe.utils.file_lock import LockTimeoutError
from frappe.utils.synchronization import filelock

from mkan_customization.cms_integration.api_client import CMSAPIError, get_settings, request

MAX_ATTEMPTS = 5
TOTAL_TOLERANCE = 0.10  # per line: CMS VAT is not always exactly 15%, ERPNext uses the account's 15% rate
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


def attach_links(expense_claim, lines):
	"""Attach each CMS LINK (receipt image or PDF) to the claim as an external link.

	The links need CMS access to open, so they are stored as links, not downloaded.
	A failure here never stops the import.
	"""
	seen = set()
	for line in lines:
		url = str(_g(line, "LINK") or "").strip()
		if not url.lower().startswith(("http://", "https://")) or url in seen:
			continue
		seen.add(url)
		try:
			if frappe.db.exists(
				"File", {"attached_to_doctype": "Expense Claim", "attached_to_name": expense_claim, "file_url": url}
			):
				continue
			frappe.get_doc(
				{
					"doctype": "File",
					"file_name": url.rstrip("/").rsplit("/", 1)[-1][:140],
					"file_url": url,
					"attached_to_doctype": "Expense Claim",
					"attached_to_name": expense_claim,
					"is_private": 0,
				}
			).insert(ignore_permissions=True)
		except Exception:
			frappe.log_error(title=f"CMS attachment failed: {expense_claim}", message=frappe.get_traceback())


def release_cancelled_claims(claim_id):
	"""cms_claim_id is unique, so take it off cancelled claims before the claim is imported again."""
	for name in frappe.get_all("Expense Claim", {"cms_claim_id": claim_id, "docstatus": 2}, pluck="name"):
		frappe.db.set_value("Expense Claim", name, "cms_claim_id", None, update_modified=False)
		frappe.get_doc("Expense Claim", name).add_comment(
			"Comment", _("CMS claim {0} was imported again, so its CMS id was moved to the new claim.").format(claim_id)
		)


def log_imported(claim_id, expense_claim):
	"""Remember that a CMS claim was imported, so deleting the Draft does not import it again.

	No reference fields are set, so the log does not block deleting the Expense Claim.
	To import a claim again, delete its "Imported Claim" Integration Request first.
	"""
	if frappe.db.exists(
		"Integration Request",
		{"integration_request_service": "CMS Exposed Accounts", "request_description": "Imported Claim",
		 "request_id": claim_id},
	):
		return
	create_request_log(
		data={"expense_claim": expense_claim},
		service_name="CMS Exposed Accounts",
		request_description="Imported Claim",
		request_id=claim_id,
		status="Completed",
	)


def already_imported(claim_id, ignore_log=False):
	"""An Expense Claim exists for this CMS claim, or (unless ignore_log) it was imported before.

	With ignore_log (Fetch Now) a cancelled claim does not count, so the claim is imported again.
	"""
	claim_filters = {"cms_claim_id": claim_id}
	if ignore_log:
		claim_filters["docstatus"] = ["<", 2]
	return bool(
		frappe.db.exists("Expense Claim", claim_filters)
		or (not ignore_log) and frappe.db.exists(
			"Integration Request",
			{"integration_request_service": "CMS Exposed Accounts", "request_description": "Imported Claim",
			 "request_id": claim_id},
		)
	)


def vat_rate(ex_vat, vat):
	return round(flt(vat) / flt(ex_vat) * 100, 9) if flt(ex_vat) else 0


def get_expense_type(description):
	"""Return the Expense Claim Type named like the CMS Expense Description, or None."""
	if not description:
		return None
	return frappe.db.get_value("Expense Claim Type", {"name": description}, "name")


def get_default_approver(employee):
	"""Expense approver from the Employee, else from the Employee's Department, never the employee themselves."""
	emp = frappe.db.get_value("Employee", employee, ["expense_approver", "department", "user_id"], as_dict=True)
	if not emp:
		return None
	candidates = [emp.expense_approver]
	if emp.department:
		candidates += frappe.get_all(
			"Department Approver",
			{"parent": emp.department, "parentfield": "expense_approvers"},
			pluck="approver", order_by="idx",
		)
	for user in candidates:
		if user and user != emp.user_id:
			return user
	return None


def get_project(code):
	"""Match the CMS 'ERP Next Code' to a Project by name, then by Contract Number.

	Returns (project, note). An empty code gives no project and no note. A code that
	matches nothing gives no project and a note for the claim remark, the claim is
	still imported.
	"""
	code = str(code).strip() if code is not None else ""
	if not code:
		return None, None
	project = frappe.db.get_value("Project", {"name": code}, "name")
	if not project:
		matches = frappe.get_all("Project", {"custom_project_code": code}, pluck="name", limit=2)
		if len(matches) == 1:
			project = matches[0]
		elif len(matches) > 1:
			return None, _("CMS ERP Next Code {0} matches more than one Project, project left empty.").format(code)
	if project:
		return project, None
	return None, _("CMS ERP Next Code {0} matches no Project, project left empty.").format(code)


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

	company = settings.company or frappe.db.get_value("Employee", employee, "company")
	approver_email = _g(first, "Approver Email")
	approved_by = _g(first, "Approved By")
	approver = approver_email if approver_email and frappe.db.exists("User", approver_email) else None
	if not approver and approved_by:
		approver_emp = get_employee(approver_email, approved_by)
		approver = frappe.db.get_value("Employee", approver_emp, "user_id") if approver_emp else None
	if not approver:
		approver = get_default_approver(employee)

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
	# Always a Draft: the user reviews, submits and pays it in ERPNext
	doc.approval_status = "Draft"
	doc.remark = _("Imported from CMS claim {0}. Submitted by {1}, approved by {2}.").format(
		claim_id, submitted_by or email, approved_by or approver_email or "-"
	)

	expected_total = 0
	project_notes = []
	row_projects = []
	for line in lines:
		project, note = get_project(_g(line, "ERP Next Code"))
		row_projects.append(project)
		if note and note not in project_notes:
			project_notes.append(note)
		code = str(_g(line, "Expense Code") or "").strip()
		description = str(_g(line, "Expense Description") or "").strip()
		# The CMS Expense Description is the Expense Claim Type
		expense_type = get_expense_type(description)
		if not expense_type:
			raise frappe.ValidationError(
				_("CMS Expense Description {0} (code {1}) is not an Expense Claim Type").format(description, code)
			)
		type_account = frappe.db.get_value(
			"Expense Claim Account", {"parent": expense_type, "company": company}, "default_account"
		)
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
				"default_account": type_account or settings.default_expense_account,
				"amount": ex_vat,
				"sanctioned_amount": ex_vat,
				"cost_center": settings.default_cost_center,
				"project": project,
			},
		)
		# The custom field has a fixed default account from another company, so set it after append
		row.custom_account_head = settings.vat_account_head if vat else ""
		row.custom_rate = vat_rate(ex_vat, vat) if vat else 0

	# Header project only when every row has the same project
	if row_projects and row_projects[0] and len(set(row_projects)) == 1:
		doc.project = row_projects[0]
	if project_notes:
		doc.remark = f"{doc.remark} {' '.join(project_notes)}"

	frappe.db.savepoint("cms_claim")
	try:
		release_cancelled_claims(claim_id)
		doc.insert(ignore_permissions=True)
		# mkan_customization rebuilds the tax rows after the standard totals run, so the first
		# save leaves VAT out of grand_total. A second save puts it in.
		doc.save(ignore_permissions=True)
		diff = flt(doc.grand_total) - expected_total
		# The VAT rate on each row is fetched from the VAT account (15%), so a CMS VAT that is not
		# exactly 15% differs a little per line: allow the tolerance once per line
		if abs(diff) > TOTAL_TOLERANCE * max(len(lines), 1):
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
	from mkan_customization.cms_integration.webhook import patch_status

	status = get_settings().posted_status or "Posted"
	doc = frappe.get_doc("Expense Claim", expense_claim)
	ok = patch_status(doc, status, "Mark Posted")[0]
	if ok:
		frappe.db.set_value(
			"Expense Claim", doc.name,
			{"cms_posted_synced": 1, "cms_status": status, "cms_sync_attempts": 0},
			update_modified=False,
		)
	return ok


# ---------------------------------------------------------------- fetch
def fetch_claims(ignore_imported_log=False):
	"""Fetch from CMS and import new claims. Returns a summary dict.

	ignore_imported_log: also import claims that were imported before but whose Expense Claim is gone.
	"""
	settings = get_settings()
	summary = {"fetched": 0, "created": 0, "skipped": 0, "errors": []}

	rows, skip, total, more = [], 0, None, False
	for _page in range(PAGE_LIMIT):
		payload, _res = request(
			"GET", purpose="Fetch Claims", params={"$skip": skip, "$top": PAGE_SIZE}
		)
		page = normalise_rows(payload)
		rows += page
		if isinstance(payload, dict):
			total = payload.get("total", total)
		more = bool(payload.get("hasMore")) if isinstance(payload, dict) else False
		if not page or not more:
			more = False
			break
		skip += len(page)
	# A partial list could import a claim with missing lines, and it would never be corrected
	if more:
		raise CMSAPIError(_("CMS still has more rows after {0} pages, nothing was imported").format(PAGE_LIMIT))
	# CMS may count rows or claims in total, accept either
	if isinstance(total, (int, float)) and cint(total) not in (len(rows), len(group_by_claim(rows))):
		raise CMSAPIError(
			_("CMS reported {0} rows but {1} were fetched (the list changed during the fetch), nothing was imported").format(
				cint(total), len(rows)
			)
		)
	claims = group_by_claim(rows)
	summary["fetched"] = len(claims)

	skip_status = {s for s in (settings.posted_status or "Posted", settings.paid_status or "Paid")}
	for claim_id, lines in claims.items():
		status = _g(lines[0], "Current Status")
		if settings.new_claim_status and status != settings.new_claim_status:
			summary["skipped"] += 1
			continue
		if already_imported(claim_id, ignore_imported_log):
			summary["skipped"] += 1
			continue
		if not settings.new_claim_status and status in skip_status:
			summary["skipped"] += 1
			continue
		try:
			doc = create_expense_claim(claim_id, lines, settings)
			log_imported(claim_id, doc.name)
			attach_links(doc.name, lines)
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


def _record(summary, started=None):
	text = "Fetched {fetched}, created {created}, skipped {skipped} (with reason: {n}, see Integration Request, Skipped Claim)".format(
		n=len(summary["errors"]), **summary
	)
	if summary["errors"]:
		text += "\n" + "\n".join(summary["errors"][:10])
	frappe.db.set_single_value(
		"CMS Integration Settings", {"last_fetch_on": started or now_datetime(), "last_fetch_result": text}
	)
	frappe.db.commit()
	return text


def backfill_attachments():
	"""Attach CMS links to Drafts imported before attachments were supported. Read-only on CMS."""
	rows, skip = [], 0
	for _page in range(PAGE_LIMIT):
		payload, _res = request("GET", purpose="Backfill Attachments", params={"$skip": skip, "$top": PAGE_SIZE})
		page = normalise_rows(payload)
		rows += page
		if not page or not (isinstance(payload, dict) and payload.get("hasMore")):
			break
		skip += len(page)
	done = 0
	for claim_id, lines in group_by_claim(rows).items():
		name = frappe.db.get_value("Expense Claim", {"cms_claim_id": claim_id, "docstatus": 0}, "name")
		if name:
			attach_links(name, lines)
			done += 1
	frappe.db.commit()
	return done


# ---------------------------------------------------------------- jobs
def run_fetch(ignore_imported_log=False):
	"""Fetch and record the result. Runs in a background job, one at a time."""
	started = now_datetime()
	try:
		with filelock("cms_fetch", timeout=0):
			try:
				return _record(fetch_claims(ignore_imported_log), started)
			except CMSAPIError as e:
				frappe.log_error(title="CMS fetch failed", message=str(e))
				text = f"Failed: {e}"
				frappe.db.set_single_value(
					"CMS Integration Settings", {"last_fetch_on": started, "last_fetch_result": text}
				)
				frappe.db.commit()
				return text
	except LockTimeoutError:
		return _("A CMS fetch is already running")


def run_scheduled_fetch():
	settings = get_settings()
	if not cint(settings.enabled):
		return
	# last_fetch_on is the start of the last run, so allow a little slack for scheduler jitter
	if settings.last_fetch_on and get_datetime(settings.last_fetch_on) > add_to_date(
		now_datetime(), minutes=-(cint(settings.fetch_interval) or 15) + 1
	):
		return
	run_fetch()


def retry_failed():
	"""Re-send Posted and Paid updates that did not reach CMS."""
	from mkan_customization.cms_integration.webhook import send_paid

	settings = get_settings()
	if not cint(settings.enabled):
		return
	# not for claims that are already Paid, a late Posted would move CMS back from Paid
	for name in frappe.get_all(
		"Expense Claim",
		filters={"cms_claim_id": ["is", "set"], "cms_posted_synced": 0, "cms_paid_synced": 0,
		         "status": ["!=", "Paid"], "docstatus": ["<", 2], "cms_sync_attempts": ["<", MAX_ATTEMPTS]},
		pluck="name",
	):
		finish_import(name, settings)
		frappe.db.commit()
	# Posted rows are hidden by CMS, so Paid cannot be sent for them (see send_paid)
	for name in frappe.get_all(
		"Expense Claim",
		filters={"cms_claim_id": ["is", "set"], "cms_paid_synced": 0,
		         "status": "Paid", "docstatus": 1, "cms_sync_attempts": ["<", MAX_ATTEMPTS],
		         "cms_status": ["!=", settings.posted_status or "Posted"]},
		pluck="name",
	):
		send_paid(name)
		frappe.db.commit()


# ---------------------------------------------------------------- buttons
@frappe.whitelist(methods=["GET"])
def test_connection():
	frappe.only_for(("System Manager", "Accounts Manager"))
	payload, res = request("GET", purpose="Test Connection")
	return _("Connected, HTTP {0}. {1} claim line(s) returned. See Integration Request for the raw response.").format(
		res.status_code, len(normalise_rows(payload))
	)


@frappe.whitelist(methods=["POST"])
def fetch_now():
	"""Queue a fetch that skips the Imported Claim check. Runs in the background so a big backlog cannot time out the request."""
	frappe.only_for(("System Manager", "Accounts Manager"))
	if is_job_enqueued("cms_fetch"):
		return _("A fetch is already queued or running.")
	frappe.enqueue(
		"mkan_customization.cms_integration.sync.run_fetch",
		queue="long",
		timeout=1800,
		job_id="cms_fetch",
		deduplicate=True,
		ignore_imported_log=True,
	)
	return _("Fetch queued. Reload this page in a minute to see Last Fetch Result.")
