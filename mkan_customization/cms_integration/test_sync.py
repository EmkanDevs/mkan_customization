"""Tests for the CMS import: always Draft, ERP Next Code to Project, fetch checks.

Nothing here calls CMS. Records are created inside the test transaction and rolled back.
"""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from mkan_customization.cms_integration import sync, webhook
from mkan_customization.cms_integration.api_client import CMSAPIError


class TestCMSImport(FrappeTestCase):
	def setUp(self):
		self.settings = sync.get_settings()
		self.employee = frappe.db.get_value("Employee", {"status": "Active"}, "name")
		if not self.employee:
			self.skipTest("No active Employee on this site")
		self.p_name = self.make_project("CMS-TEST-P1", "CMS-CODE-1")
		self.p_dup1 = self.make_project("CMS-TEST-D1", "CMS-DUP")
		self.p_dup2 = self.make_project("CMS-TEST-D2", "CMS-DUP")

	def tearDown(self):
		frappe.db.rollback()

	def make_project(self, name, code):
		doc = frappe.get_doc(
			{"doctype": "Project", "project_name": name, "custom_project_code": code}
		).insert(ignore_permissions=True)
		return doc.name

	def line(self, erp_code=None, vat=0, ex_vat=100):
		return {
			"Claim ID": "CMS-TEST-CLAIM", "Current Status": "Approved", "Submitted By": self.employee,
			"Expense Code": "X", "Expense Description": "Gas", "Amount Ex VAT": ex_vat,
			"VAT Amount": vat, "Invoice Date": "2026-12-01",
			"ERP Next Code": erp_code,
		}

	# ---- get_project
	def test_get_project(self):
		self.assertEqual(sync.get_project(self.p_name), (self.p_name, None))
		self.assertEqual(sync.get_project(" CMS-CODE-1 ")[0], self.p_name)
		self.assertEqual(sync.get_project(None), (None, None))
		self.assertEqual(sync.get_project("  "), (None, None))
		project, note = sync.get_project("CMS-NO-SUCH")
		self.assertIsNone(project)
		self.assertIn("matches no Project", note)
		project, note = sync.get_project("CMS-DUP")
		self.assertIsNone(project)
		self.assertIn("more than one Project", note)

	# ---- create_expense_claim
	def create(self, lines):
		# a new claim id each time, cms_claim_id is unique
		self.counter = getattr(self, "counter", 0) + 1
		with patch.object(webhook, "send_paid"):
			return sync.create_expense_claim(f"CMS-TEST-CLAIM-{self.counter}", lines, self.settings)

	def test_expense_type_from_description(self):
		self.assertEqual(sync.get_expense_type("Gas"), "Gas")
		self.assertEqual(sync.get_expense_type("  "), None)
		self.assertIsNone(sync.get_expense_type("No such type zzz"))
		line = {**self.line(), "Expense Description": "Gas"}
		self.assertEqual(self.create([line]).expenses[0].expense_type, "Gas")

	def test_default_approver(self):
		# Department approver is used, but never the employee's own user
		dept = frappe.db.get_value("Department", {"name": ["like", "Camp%"]}, "name")
		approver = frappe.db.get_value("Department Approver", {"parent": dept, "parentfield": "expense_approvers"}, "approver") if dept else None
		others = frappe.get_all("Employee", {"department": dept, "status": "Active", "user_id": ["in", ["", None]]}, pluck="name", limit=1) if dept else []
		if not approver or not others:
			self.skipTest("No Camp department approver on this site")
		self.assertEqual(sync.get_default_approver(others[0]), approver)
		frappe.db.set_value("Employee", others[0], "user_id", approver)
		self.assertIsNone(sync.get_default_approver(others[0]))

	def test_unknown_description_is_rejected(self):
		line = {**self.line(), "Expense Description": "No such type zzz"}
		with self.assertRaises(frappe.ValidationError):
			self.create([line])

	def test_always_draft_with_project(self):
		for vat in (0, 15):
			doc = self.create([self.line(self.p_name, vat)])
			self.assertEqual((doc.docstatus, doc.approval_status), (0, "Draft"))
			self.assertEqual(doc.project, self.p_name)
			self.assertEqual(doc.expenses[0].project, self.p_name)
			self.assertAlmostEqual(doc.grand_total, 100 + vat, places=1)
			self.assertFalse(frappe.db.count("GL Entry", {"voucher_no": doc.name}))

	def test_project_by_code_and_empty_and_unknown(self):
		doc = self.create([self.line("CMS-CODE-1")])
		self.assertEqual(doc.project, self.p_name)
		doc = self.create([self.line(None)])
		self.assertFalse(doc.project)
		self.assertNotIn("ERP Next Code", doc.remark)
		doc = self.create([self.line("CMS-NO-SUCH")])
		self.assertFalse(doc.project)
		self.assertIn("CMS-NO-SUCH matches no Project", doc.remark)
		self.assertEqual(doc.docstatus, 0)

	def test_header_project_only_when_rows_agree(self):
		doc = self.create([self.line(self.p_name), self.line(self.p_name)])
		self.assertEqual(doc.project, self.p_name)
		doc = self.create([self.line(self.p_name), self.line(None)])
		self.assertFalse(doc.project)
		self.assertEqual([r.project for r in doc.expenses], [self.p_name, None])

	def test_attach_links(self):
		doc = self.create([self.line()])
		url = "https://apps.saadalessa.com/cmd/camps/1/abc.jpg"
		lines = [{**self.line(), "LINK": url}, {**self.line(), "LINK": url}, {**self.line(), "LINK": None},
		         {**self.line(), "LINK": "ftp://x/y.pdf"}]
		sync.attach_links(doc.name, lines)
		sync.attach_links(doc.name, lines)  # second call adds nothing
		files = frappe.get_all("File", {"attached_to_doctype": "Expense Claim", "attached_to_name": doc.name},
		                       ["file_url", "file_name", "is_private"])
		self.assertEqual(len(files), 1)
		self.assertEqual((files[0].file_url, files[0].file_name, files[0].is_private), (url, "abc.jpg", 0))

	def test_imported_log_blocks_reimport(self):
		self.assertFalse(sync.already_imported("CMS-TEST-LOG"))
		# create_request_log commits, so insert the log directly here
		with patch.object(sync, "create_request_log") as log:
			sync.log_imported("CMS-TEST-LOG", "EXP-X")
		kwargs = log.call_args.kwargs
		self.assertEqual(kwargs["request_description"], "Imported Claim")
		self.assertEqual(kwargs["request_id"], "CMS-TEST-LOG")
		self.assertNotIn("reference_doctype", kwargs)
		frappe.get_doc(
			{"doctype": "Integration Request", "integration_request_service": "CMS Exposed Accounts",
			 "request_description": "Imported Claim", "request_id": "CMS-TEST-LOG", "status": "Completed"}
		).insert(ignore_permissions=True)
		self.assertTrue(sync.already_imported("CMS-TEST-LOG"))

	def test_ignore_log_bypass(self):
		frappe.get_doc(
			{"doctype": "Integration Request", "integration_request_service": "CMS Exposed Accounts",
			 "request_description": "Imported Claim", "request_id": "CMS-TEST-LOGONLY", "status": "Completed"}
		).insert(ignore_permissions=True)
		self.assertTrue(sync.already_imported("CMS-TEST-LOGONLY"))
		self.assertFalse(sync.already_imported("CMS-TEST-LOGONLY", ignore_log=True))
		doc = self.create([self.line()])
		self.assertTrue(sync.already_imported(doc.cms_claim_id, ignore_log=True))  # a real claim still blocks

	def test_cancelled_claim_is_reimported_by_fetch_now(self):
		old = self.create([self.line()])
		frappe.db.set_value("Expense Claim", old.name, "docstatus", 2)
		cid = old.cms_claim_id
		self.assertTrue(sync.already_imported(cid))
		self.assertFalse(sync.already_imported(cid, ignore_log=True))
		with patch.object(webhook, "send_paid"):
			new = sync.create_expense_claim(cid, [self.line()], self.settings)
		self.assertEqual(new.cms_claim_id, cid)
		self.assertIsNone(frappe.db.get_value("Expense Claim", old.name, "cms_claim_id"))

	# ---- fetch_claims pagination checks (CMS is mocked)
	def fetch(self, pages):
		with patch.object(sync, "request", side_effect=[(p, None) for p in pages]), patch.object(
			sync, "get_settings", return_value=self.settings
		):
			return sync.fetch_claims()

	def test_fetch_rejects_partial_list(self):
		rows = [self.line()]
		with self.assertRaises(CMSAPIError):
			self.fetch([{"data": rows, "total": 5, "hasMore": False}])
		with self.assertRaises(CMSAPIError):
			self.fetch([{"data": rows, "total": 1, "hasMore": True}] * sync.PAGE_LIMIT)

	def test_fetch_empty_list_is_fine(self):
		self.assertEqual(self.fetch([{"data": [], "total": 0}])["created"], 0)

	# ---- webhook
	def test_amended_claim_inherits_cms_id(self):
		old = self.create([self.line()])
		frappe.db.set_value(
			"Expense Claim", old.name,
			{"cms_claim_id": "CMS-TEST-AMEND", "cms_posted_synced": 1, "cms_status": "Approved", "docstatus": 2},
		)
		new = frappe.copy_doc(old)
		new.amended_from = old.name
		new.cms_claim_id = None  # no_copy field, as in a real amend
		new.insert(ignore_permissions=True)
		with patch.object(webhook, "_enqueue") as enqueue:
			webhook.on_expense_claim_submit(new)
		self.assertEqual(new.cms_claim_id, "CMS-TEST-AMEND")
		self.assertIsNone(frappe.db.get_value("Expense Claim", old.name, "cms_claim_id"))
		self.assertEqual(frappe.db.get_value("Expense Claim", new.name, "cms_claim_id"), "CMS-TEST-AMEND")
		enqueue.assert_called_once_with(new.name)

	def test_paid_not_sent_for_posted_claim(self):
		doc = self.create([self.line()])
		posted = self.settings.posted_status or "Posted"
		frappe.db.set_value(
			"Expense Claim", doc.name,
			{"cms_claim_id": "CMS-TEST-POSTED", "cms_status": posted, "docstatus": 1, "status": "Paid"},
		)
		self.settings.enabled = 1
		with patch.object(webhook, "get_settings", return_value=self.settings), patch.object(
			webhook, "request"
		) as req:
			webhook.send_paid(doc.name)
		req.assert_not_called()
