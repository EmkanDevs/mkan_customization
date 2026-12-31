"""Purchase Order numbers for the Project Performance page.

Purchase Orders that are not cancelled are counted, by their order date. Draft orders are in, and show as Draft.
Quantities are in stock units. The amount is the net amount of the lines in the company currency, before tax.
The MR Requester filter matches the person who raised the Material Request an order line came from.
An order that did not come from a request has no requester, so it drops out when a requester is picked.
The list (not the cards) can be limited to a Required By range. Then the period does not apply to the list.
"""
import frappe
from frappe import _
from frappe.utils import flt, getdate

from mkan_customization.mkan_customization.page.project_performance.documents import LINE_OR_HEADER_PROJECT, DocumentStats
from mkan_customization.mkan_customization.page.project_performance.excel_export import Column

# A submitted order is late when its Required By date has passed and it is not fully received. A draft, a closed
# or an on-hold order is never late. The Late Purchase Orders tile of Needs Attention and the list flag share this.
FINISHED_ORDER = "('Closed', 'Completed', 'Cancelled', 'On Hold', 'Delivered')"
LATE_ORDER = f"d.docstatus = 1 AND d.schedule_date < CURDATE() AND d.per_received < 100 AND d.status NOT IN {FINISHED_ORDER}"
# Not an ERPNext status: the "Overdue" choice of the status box and of the Late Orders card lists the late orders.
OVERDUE = "Overdue"


class PurchaseOrders(DocumentStats):
	TITLE = "Purchase Orders"
	HEADER = "Purchase Order"
	ITEM = "Purchase Order Item"
	PROJECT = LINE_OR_HEADER_PROJECT
	REQUESTER = "m.owner"
	JOIN = "LEFT JOIN `tabMaterial Request` m ON m.name = i.material_request"
	MEASURES = {
		"qty": "SUM(i.stock_qty)",
		# The received quantity is kept in the unit of the order line, so convert it to stock units.
		"received": "SUM(i.received_qty * i.conversion_factor)",
		"amount": "SUM(i.base_net_amount)",
		"draft_amount": "SUM(IF(d.docstatus = 0, i.base_net_amount, 0))",
		# The Late Orders card. Late is as of today, so the card counts the late orders of the chosen period.
		"late_orders": f"COUNT(DISTINCT IF({LATE_ORDER}, d.name, NULL))",
	}
	PARTY = "d.supplier_name"

	def __init__(self, filters, due_from=None, due_to=None):
		super().__init__(filters)
		self.due = self._due_range(due_from, due_to)

	# per_billed and per_received are ERPNext's own percentages of the order, the same as its desk list shows.
	# The payment term is the order's Payment Terms Template, empty when none was chosen. It shows beside the supplier.
	ROW_COLUMNS = ("d.supplier", "d.supplier_name", "d.payment_terms_template", "d.per_billed", "d.per_received", "d.docstatus")
	SEARCH = (
		"d.supplier LIKE %(like)s",
		"d.supplier_name LIKE %(like)s",
		"i.material_request LIKE %(like)s",
		"d.payment_terms_template LIKE %(like)s",
	)
	# Still to come from the supplier, in stock units. Counted line by line, so a line received in excess does not
	# hide what another line still owes. A draft is not ordered yet and a closed order expects nothing: no number.
	ROW_EXTRA = {
		"pending": "IF(d.status IN ('Draft', 'Closed'), NULL, SUM(GREATEST(i.stock_qty - i.received_qty * i.conversion_factor, 0)))",
		# Whole days past the Required By date, empty when the order is not late.
		"late_days": f"IF({LATE_ORDER}, DATEDIFF(CURDATE(), d.schedule_date), NULL)",
	}

	def _extend(self, rows):
		for r in rows:
			r.pending = None if r.pending is None else float(r.pending)
			r.late_days = None if r.late_days is None else int(r.late_days)

	@staticmethod
	def _due_range(due_from, due_to):
		"""The Required By range as (from, to). Either may be None, which means no limit. None when neither is given."""
		start, end = (getdate(d) if d else None for d in (due_from, due_to))
		if start and end and start > end:
			frappe.throw(_("The Required By start date is after the end date."))
		return (start, end) if start or end else None

	def _where(self, from_date=None, to_date=None, period=True):
		"""A Required By range replaces the order-date period: "due this week" must not miss an order placed last month."""
		where, params = super()._where(from_date, to_date, period and not self.due)
		start, end = self.due or (None, None)
		for value, op, name in ((start, ">=", "due_from"), (end, "<=", "due_to")):
			if value:
				where += f" AND d.schedule_date {op} %({name})s"
				params[name] = value
		return where, params

	def export_range(self):
		if not self.due:
			return super().export_range()
		start, end = self.due
		if start and end:
			return ["due", str(start), "to", str(end)]
		return ["due from", str(start)] if start else ["due until", str(end)]

	def _drill(self, params, status, project, search):
		"""Overdue is a rule, not a status. It replaces the status condition, so an order cannot be both a status and overdue."""
		if status != OVERDUE:
			return super()._drill(params, status, project, search)
		return f" AND {LATE_ORDER}" + super()._drill(params, None, project, search)

	def export_columns(self):
		"""The columns of the list on screen, in the same order."""
		return [
			Column("Purchase Order", lambda r: r.name),
			Column("Date", lambda r: r.posting_date, "date"),
			Column("Supplier", lambda r: r.supplier_name or r.supplier, width=30),
			Column("Payment Term", lambda r: r.payment_terms_template or None, width=30),
			Column("Requester", lambda r: r.requester),
			Column("Project", lambda r: r.project_name, width=28),
			Column("Status", lambda r: r.status),
			Column("% Billed", lambda r: round(flt(r.per_billed)), "percent"),
			Column("% Received", lambda r: round(flt(r.per_received)), "percent"),
			Column("Ordered Qty", lambda r: r.qty, "qty"),
			Column("Received Qty", lambda r: r.received, "qty"),
			Column("Pending Qty", lambda r: r.pending, "qty"),
			Column("Amount", lambda r: r.amount, "money"),
			Column("Required By", lambda r: r.required_by, "date"),
			Column("Days Late", lambda r: r.late_days, "days"),
		]
