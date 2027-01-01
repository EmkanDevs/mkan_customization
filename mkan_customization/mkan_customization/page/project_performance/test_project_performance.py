"""Tests of the Project Performance Dashboard. Read only: no record is created or changed.

Do not start them with `bench run-tests` on a site with real data: that first runs every app's before_tests, and
ERPNext's deletes records. Load this module with unittest on a connected site instead.
"""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from mkan_customization.mkan_customization.page.project_performance import scope
from mkan_customization.mkan_customization.page.project_performance.material_requests import (
	ORDER_AMOUNTS,
	MaterialRequests,
	_invoicing,
)
from mkan_customization.mkan_customization.page.project_performance.purchase_orders import LATE_ORDER, PurchaseOrders
from mkan_customization.mkan_customization.page.project_performance.purchase_receipts import PurchaseReceipts


class TestProjectPerformanceAccess(FrappeTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")

	def test_guest_is_refused(self):
		frappe.set_user("Guest")
		self.assertRaises(frappe.PermissionError, scope.resolve, {})

	def test_shared_project_alone_does_not_open_the_page(self):
		frappe.set_user("Guest")
		with patch.object(scope, "check_page_access"), patch("frappe.share.get_shared", return_value=["SHARED-PROJECT"]):
			self.assertRaises(frappe.PermissionError, scope.resolve, {})

	def test_limited_user_cannot_ask_for_another_project(self):
		with patch.object(scope, "check_page_access"), patch.object(scope, "allowed_projects", return_value=["MINE"]):
			self.assertEqual(scope.resolve({})["projects"], ["MINE"])
			self.assertRaises(frappe.PermissionError, scope.resolve, {"project": "OTHER"})


	def test_lists_and_excel_rows_stay_in_the_users_projects(self):
		year = {"from_date": "2026-01-01", "to_date": "2026-12-31"}
		with patch.object(scope, "check_page_access"), patch.object(scope, "allowed_projects", return_value=["NO-SUCH"]):
			for tab in (MaterialRequests(year), PurchaseOrders(year), PurchaseReceipts(year)):
				self.assertEqual(tab.rows()["total"], 0)
				self.assertEqual(tab.all_rows(), [])

	def test_unknown_purpose_is_refused(self):
		self.assertRaises(frappe.ValidationError, MaterialRequests, {}, "Nonsense")

	def test_required_by_filter_narrows_the_orders(self):
		year = {"from_date": "2026-01-01", "to_date": "2026-12-31"}
		self.assertEqual(PurchaseOrders(year, "2099-01-01", None).rows()["total"], 0)


class TestProjectPerformanceFigures(FrappeTestCase):
	def search_quantity(self, where, text):
		"""The quantity a search finds in a made-up request with one line in each of two projects.
		CTEs of the same names stand in for the tables."""
		requests = MaterialRequests.__new__(MaterialRequests)  # the query pieces need no filters
		params = {}
		where = requests._searched(where, params, text)
		query = f"""WITH `tabMaterial Request` AS (SELECT 'REQUEST' AS name, 'nobody' AS owner),
			`tabMaterial Request Item` AS (
				SELECT 'REQUEST' AS parent, 'P1' AS project, 'Pipe' AS item_name, 'A' AS item_code, 1 AS stock_qty
				UNION ALL SELECT 'REQUEST', 'P2', 'Bolt', 'B', 2),
			`tabProject` AS (SELECT 'P1' AS name, 'Alpha' AS project_name UNION ALL SELECT 'P2', 'Beta'),
			`tabUser` AS (SELECT 'nobody' AS name, 'Nobody' AS full_name)
			SELECT SUM(i.stock_qty) {requests._from()} WHERE {where}"""
		return flt(frappe.db.sql(query, params)[0][0])

	def test_search_finds_a_request_and_counts_all_its_lines(self):
		self.assertEqual(self.search_quantity("d.name = 'REQUEST'", "Alpha"), 3)

	def test_search_does_not_find_a_request_by_a_hidden_line(self):
		# Only project P1 may be seen: the item of the P2 line must not find the request.
		where = "d.name = 'REQUEST' AND i.project = 'P1'"
		self.assertEqual(self.search_quantity(where, "Bolt"), 0)
		self.assertEqual(self.search_quantity(where, "Pipe"), 1)

	def test_only_a_placed_unfinished_order_past_its_date_is_late(self):
		def late(docstatus=1, date="2000-01-01", received=50, status="To Receive"):
			query = f"""SELECT {LATE_ORDER} FROM (SELECT %s AS docstatus, %s AS schedule_date, %s AS per_received,
				%s AS status) d"""
			return frappe.db.sql(query, (docstatus, date, received, status))[0][0]

		self.assertTrue(late())
		for not_late in ({"docstatus": 0}, {"date": "2999-01-01"}, {"received": 100}, {"status": "Closed"}):
			self.assertFalse(late(**not_late), not_late)

	def test_order_amounts_are_in_company_currency(self):
		query = f"""SELECT {ORDER_AMOUNTS} FROM (SELECT 4 AS conversion_rate) o
			CROSS JOIN (SELECT 400 AS base_amount, 100 AS amount, 50 AS billed_amt) oi"""
		row = frappe.db.sql(query, as_dict=True)[0]
		self.assertEqual((flt(row.amount), flt(row.billed_amt)), (400, 200))

	def test_invoiced_state_counts_only_placed_orders(self):
		def line(docstatus, amount, billed):
			return frappe._dict(docstatus=docstatus, amount=amount, billed_amt=billed)

		self.assertEqual(_invoicing([line(0, 100, 0)])["state"], "no_order")
		# An over-invoiced line does not hide one that is not invoiced at all.
		self.assertEqual(_invoicing([line(1, 100, 150), line(1, 100, 0)]), {"state": "partly", "percent": 50})
		self.assertEqual(_invoicing([line(1, 100, 100)])["state"], "fully")
