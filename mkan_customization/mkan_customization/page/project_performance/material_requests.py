"""Material Request numbers for the Project Performance page.

Only Purchase requests that are not cancelled are counted, by their request date.
Quantities are in stock units, because that is the unit Frappe compares the ordered and received quantity with.

The list also says what became of each request: the orders raised for it, how much of it is received,
and how much of those orders is invoiced. The supplier view (request_suppliers.py) opens one request supplier by supplier.
"""
from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import flt

from mkan_customization.mkan_customization.page.project_performance.documents import DocumentStats
from mkan_customization.mkan_customization.page.project_performance.excel_export import Column
from mkan_customization.mkan_customization.page.project_performance.supplier_summary import ORDER_COLUMNS, glance, order_numbers

# Invoiced share of the order amount from which an order counts as fully invoiced. Absorbs rounding in the rates.
FULLY_INVOICED = 0.999
INVOICED_LABELS = {"not_invoiced": "Not Invoiced", "partly": "Partly Invoiced", "fully": "Invoiced"}

# The "Purpose" of a request (its type). The tab shows Purchase requests unless it is asked for another purpose.
# Needs Attention, the Performance Report and the supplier view never ask, so they stay Purchase only.
PURCHASE = "Purchase"
ALL_PURPOSES = "All"
PURPOSES = (PURCHASE, "Material Issue", "Material Transfer")


# The amounts of an order line that the Invoiced share compares. Orders can be in different currencies.
ORDER_AMOUNTS = """oi.base_amount AS amount,
	oi.billed_amt * IF(o.conversion_rate = 0, 1, o.conversion_rate) AS billed_amt"""


class MaterialRequests(DocumentStats):
	TITLE = "Material Requests"
	HEADER = "Material Request"
	ITEM = "Material Request Item"
	WHERE = ("d.material_request_type = 'Purchase'",)
	ROW_COLUMNS = ("d.material_request_type",)
	MEASURES = {
		"qty": "SUM(i.stock_qty)",
		"ordered": "SUM(i.ordered_qty)",
		"received": "SUM(i.received_qty)",
		"amount": "SUM(i.amount)",
	}

	def __init__(self, filters, purpose=None):
		super().__init__(filters)
		self.purpose = purpose or PURCHASE
		if self.purpose == ALL_PURPOSES:
			self.WHERE = ()
		elif self.purpose in PURPOSES:
			# The purpose is one of the fixed names above, so it is safe in the SQL.
			self.WHERE = (f"d.material_request_type = '{self.purpose}'",)
		else:
			frappe.throw(_("Purpose {0} is not known.").format(self.purpose))

	def export_words(self):
		"""What the file name says besides the period and the status. The usual Purchase list says nothing."""
		return [] if self.purpose == PURCHASE else ["All Purposes" if self.purpose == ALL_PURPOSES else self.purpose]

	def export_columns(self):
		"""The columns of the list on screen, in the same order. Orders and suppliers are names, not links."""
		return [
			Column("Material Request", lambda r: r.name),
			Column("Date", lambda r: r.posting_date, "date"),
			Column("Purpose", lambda r: r.material_request_type),
			Column("Requester", lambda r: r.requester),
			Column("Project", lambda r: r.project_name, width=28),
			Column("Status", lambda r: r.status or "Draft"),
			Column("Requested Qty", lambda r: r.qty, "qty"),
			Column("Ordered Qty", lambda r: r.ordered, "qty"),
			Column("Received Qty", lambda r: r.received, "qty"),
			# Only a Purchase request is received through purchase orders. For the others the share would read 0 and mislead.
			Column("% Received", lambda r: r.received_pct if r.material_request_type == PURCHASE else None, "percent"),
			Column("Purchase Orders", lambda r: ", ".join(o["name"] + (" (Draft)" if o["draft"] else "") for o in r.orders), width=30),
			Column("Suppliers", lambda r: ", ".join(r.suppliers["names"]), width=32),
			Column("Delivery Pending", lambda r: _pending_label(r.suppliers)),
			Column("Invoiced", lambda r: _invoiced_label(r.invoiced)),
			Column("Amount", lambda r: r.amount, "money"),
			Column("Required By", lambda r: r.required_by, "date"),
		]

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
			SELECT d.name AS request, o.name AS po, o.docstatus, {ORDER_AMOUNTS}, {ORDER_COLUMNS}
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


def _pending_label(suppliers):
	"""Yes when a supplier still owes goods. Empty when no order was raised, so nobody owes anything yet."""
	if not suppliers["count"]:
		return ""
	return "Yes" if suppliers["pending"] else "No"


def _invoiced_label(invoiced):
	"""The words of the Invoiced column. A request with no placed order has nothing to invoice, so it is empty."""
	label = INVOICED_LABELS.get(invoiced["state"], "")
	return f"{label} ({invoiced['percent']}%)" if invoiced["state"] == "partly" else label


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
