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


class TestProjectPerformanceFigures(FrappeTestCase):
	def test_search_finds_a_request_and_counts_all_its_lines(self):
		# A made-up request with one line in each of two projects. CTEs of the same names stand in for the tables.
		requests = MaterialRequests.__new__(MaterialRequests)  # the query pieces need no filters
		params = {}
		where = requests._searched("d.name = 'REQUEST'", params, "Alpha")
		query = f"""WITH `tabMaterial Request` AS (SELECT 'REQUEST' AS name, 'nobody' AS owner),
			`tabMaterial Request Item` AS (
				SELECT 'REQUEST' AS parent, 'P1' AS project, 'Pipe' AS item_name, 'A' AS item_code, 1 AS stock_qty
				UNION ALL SELECT 'REQUEST', 'P2', 'Bolt', 'B', 2),
			`tabProject` AS (SELECT 'P1' AS name, 'Alpha' AS project_name UNION ALL SELECT 'P2', 'Beta'),
			`tabUser` AS (SELECT 'nobody' AS name, 'Nobody' AS full_name)
			SELECT SUM(i.stock_qty) {requests._from()} WHERE {where}"""
		self.assertEqual(flt(frappe.db.sql(query, params)[0][0]), 3)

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
