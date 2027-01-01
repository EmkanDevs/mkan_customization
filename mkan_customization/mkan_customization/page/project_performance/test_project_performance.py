"""Tests of the Project Performance Dashboard. Read only: no record is created or changed.

Do not start them with `bench run-tests` on a site with real data: that first runs every app's before_tests, and
ERPNext's deletes records. Load this module with unittest on a connected site instead.
"""

from datetime import date
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt

from mkan_customization.mkan_customization.page.project_performance import scope
from mkan_customization.mkan_customization.page.project_performance.attention import BY_KEY
from mkan_customization.mkan_customization.page.project_performance.material_requests import (
	ORDER_AMOUNTS,
	MaterialRequests,
	_invoicing,
)
from mkan_customization.mkan_customization.page.project_performance.purchase_orders import LATE_ORDER, PurchaseOrders
from mkan_customization.mkan_customization.page.project_performance.purchase_receipts import PurchaseReceipts
from mkan_customization.mkan_customization.page.project_performance.supplier_pending import SupplierPending
from mkan_customization.mkan_customization.page.project_performance.supplier_summary import across_requests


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
			self.assertEqual(SupplierPending(year).page()["total"], 0)

	def test_unknown_purpose_is_refused(self):
		self.assertRaises(frappe.ValidationError, MaterialRequests, {}, "Nonsense")

	def test_required_by_filter_narrows_the_orders(self):
		year = {"from_date": "2026-01-01", "to_date": "2026-12-31"}
		self.assertEqual(PurchaseOrders(year, "2099-01-01", None).rows()["total"], 0)


class TestProjectPerformanceFigures(FrappeTestCase):
	def receipt_line(self, expression, status="To Bill", docstatus=1, returns=(), **line):
		"""Evaluate SQL of the page over one made-up receipt line: 10 units worth 100, nothing billed or returned.

		`returns` are made-up return lines of it, as (quantity, taken from the rejected warehouse). A CTE of the
		same name stands in for each table the SQL reads, so no real record is looked at.
		"""
		line = {"name": "LINE", "base_net_amount": 100, "amount": 100, "billed_amt": 0, "stock_qty": 10,
			"returned_qty": 0, "rejected_qty": 0, **line}
		columns = ", ".join(f"%({key})s AS {key}" for key in line)
		values = {"status": status, "docstatus": docstatus, **line}
		rows = []
		for n, (qty, from_rejected) in enumerate(returns or [(0, 0)]):
			values[f"qty{n}"], values[f"rej{n}"] = -qty, from_rejected
			rows.append(f"""SELECT 'RETURN' AS parent, 'LINE' AS purchase_receipt_item, %(qty{n})s AS stock_qty,
				%(rej{n})s AS return_qty_from_rejected_warehouse""")
		query = f"""WITH `tabPurchase Receipt` AS (SELECT 'RETURN' AS name, 1 AS docstatus, 1 AS is_return),
			`tabPurchase Receipt Item` AS ({" UNION ALL ".join(rows)})
			SELECT {expression} FROM (SELECT %(docstatus)s AS docstatus, %(status)s AS status) d
			CROSS JOIN (SELECT {columns}) i"""
		return flt(frappe.db.sql(query, values)[0][0])

	def unbilled(self, **line):
		return self.receipt_line(PurchaseReceipts.MEASURES["unbilled"], **line)

	def waits_for_invoice(self, **line):
		return self.receipt_line(f"SUM(IF({BY_KEY['pr_unbilled'].condition}, 1, 0))", **line)

	def test_unbilled_is_what_no_invoice_covers(self):
		self.assertEqual(self.unbilled(), 100)
		self.assertEqual(self.unbilled(status="Partly Billed", billed_amt=30), 70)
		self.assertEqual(self.unbilled(docstatus=0, status="Draft"), 0)
		# Tax held in the rate: half of the line is invoiced, so half of the net amount is left.
		self.assertEqual(self.unbilled(status="Partly Billed", amount=115, billed_amt=57.5), 50)

	def test_returned_and_closed_goods_wait_for_no_invoice(self):
		self.assertEqual(self.unbilled(returned_qty=4), 60)
		self.assertEqual(self.unbilled(status="Return Issued", returned_qty=10), 0)
		self.assertEqual(self.unbilled(status="Closed"), 0)

	def test_returns_of_a_line_that_also_has_rejected_goods(self):
		line = {"stock_qty": 8, "base_net_amount": 80, "amount": 80, "rejected_qty": 2}
		# Only the rejected goods go back: nothing comes off the accepted ones.
		self.assertEqual(self.unbilled(**line, returned_qty=2, returns=[(2, 1)]), 80)
		# Only accepted goods go back, the rejected ones stay.
		self.assertEqual(self.unbilled(**line, returned_qty=4, returns=[(4, 0)]), 40)
		self.assertEqual(self.unbilled(**line, returned_qty=10, returns=[(8, 0), (2, 1)]), 0)
		self.assertEqual(self.waits_for_invoice(**line, returned_qty=4, returns=[(4, 0)], billed_amt=40), 0)

	def test_tile_leaves_out_a_line_with_nothing_left_to_bill(self):
		# An invoiced line without a return must not keep a receipt that ERPNext holds open on the tile.
		self.assertEqual(self.waits_for_invoice(status="Partly Billed", billed_amt=100), 0)
		self.assertEqual(self.waits_for_invoice(status="Partly Billed", returned_qty=4, billed_amt=60), 0)
		self.assertEqual(self.waits_for_invoice(status="Partly Billed", returned_qty=4, billed_amt=30), 1)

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

	def test_supplier_totals_add_up_across_requests(self):
		def line(request, po, ordered, received, month, docstatus=1):
			return frappe._dict(request=request, supplier="S", supplier_name="Supplier", po=po, docstatus=docstatus,
				po_status="To Receive", po_qty=ordered, po_received=received, po_due=date(2026, month, 1))

		[row] = across_requests([line("R1", "PO-1", 10, 4, 3), line("R2", "PO-2", 5, 5, 1), line("R2", "PO-3", 3, 0, 2, 0)])
		# A delivered line and a draft order owe nothing, so their dates do not count.
		totals = [row[key] for key in ("requests", "order_count", "ordered", "received", "pending", "due")]
		self.assertEqual(totals, [2, 3, 15, 9, 6, "2026-03-01"])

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
