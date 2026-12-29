"""Material Request numbers for the Project Performance page.

Only Purchase requests that are not cancelled are counted, by their request date.
Quantities are in stock units, because that is the unit Frappe compares the ordered and received quantity with.

The list also says what became of each request: the orders raised for it, how much of it is received,
and how much of those orders is invoiced. The supplier view (request_suppliers.py) opens one request supplier by supplier.
"""
from collections import defaultdict

import frappe
from frappe.utils import flt

from mkan_customization.mkan_customization.page.project_performance.documents import DocumentStats
from mkan_customization.mkan_customization.page.project_performance.supplier_summary import ORDER_COLUMNS, glance, order_numbers

# Invoiced share of the order amount from which an order counts as fully invoiced. Absorbs rounding in the rates.
FULLY_INVOICED = 0.999


class MaterialRequests(DocumentStats):
	HEADER = "Material Request"
	ITEM = "Material Request Item"
	WHERE = ("d.material_request_type = 'Purchase'",)
	MEASURES = {
		"qty": "SUM(i.stock_qty)",
		"ordered": "SUM(i.ordered_qty)",
		"received": "SUM(i.received_qty)",
		"amount": "SUM(i.amount)",
	}

	def _extend(self, rows):
		orders = self._order_lines([r.name for r in rows])
		for r in rows:
			lines = orders.get(r.name, [])
			# Not capped: a request ordered and received above its quantity shows the real figure, like the quantities beside it.
			r["received_pct"] = round(r["received"] / r["qty"] * 100) if r["qty"] else 0
			r["orders"] = order_numbers(lines)
			r["invoiced"] = _invoicing(lines)
			r["suppliers"] = glance(lines)

	def _order_lines(self, names):
		"""The order lines raised for the lines of these requests, by request.
		Same project and item rules as the list: an order of a request line outside the user's projects never shows.
		No period clause: the names already come from the period, or are one request opened on purpose."""
		if not names:
			return {}
		where, params = self._where(period=False)
		params["names"] = tuple(names)
		found = frappe.db.sql(
			f"""
			SELECT d.name AS request, o.name AS po, o.docstatus, oi.amount, oi.billed_amt, {ORDER_COLUMNS}
			{self._from()}
			INNER JOIN `tabPurchase Order Item` oi ON oi.material_request_item = i.name
			INNER JOIN `tabPurchase Order` o ON o.name = oi.parent AND o.docstatus < 2
			WHERE {where} AND d.name IN %(names)s
			ORDER BY o.name
			""",
			params,
			as_dict=True,
		)
		by_request = defaultdict(list)
		for line in found:
			by_request[line.request].append(line)
		return by_request


def _invoicing(lines):
	"""How much of the placed orders invoices cover. A draft order cannot be invoiced yet, so it does not count."""
	placed = [line for line in lines if line.docstatus == 1]
	if not placed:
		return {"state": "no_order", "percent": 0}
	amount = sum(flt(line.amount) for line in placed)
	# An over-invoiced line must not hide a line that is not invoiced at all.
	invoiced = sum(min(flt(line.billed_amt), flt(line.amount)) for line in placed)
	share = invoiced / amount if amount else 0
	if share >= FULLY_INVOICED:
		return {"state": "fully", "percent": 100}
	if share <= 0:
		return {"state": "not_invoiced", "percent": 0}
	return {"state": "partly", "percent": min(max(round(share * 100), 1), 99)}
