"""How the orders of a Material Request stand with each supplier.

Plain functions over order lines, shared by the request list (a glance) and the supplier view (the detail).
A line is one order line raised for one request line. Quantities are in stock units, like the request.

Placed means submitted. A draft order is started but not yet sent to the supplier, so nothing is pending from him.
A closed order expects no more delivery, so what is left on it is not pending either.
"""
from collections import defaultdict

from frappe.utils import flt

# Stock quantities carry many decimals. A smaller gap than this is rounding, not a missing delivery.
TOLERANCE = 0.0001

# What the order-line query adds for this view. The received quantity is in the unit of the order line, so it is
# converted to stock units, the unit of the request.
ORDER_COLUMNS = """o.supplier, o.supplier_name, o.status AS po_status, oi.item_code, oi.item_name,
	oi.stock_qty AS po_qty, oi.received_qty * oi.conversion_factor AS po_received, oi.schedule_date AS po_due"""


def glance(lines):
	"""For one row of the request list: how many suppliers, and whether any of them still owes something.
	`names` is for the Excel file."""
	names = sorted({line.supplier_name or line.supplier for line in lines}, key=str.lower)
	return {"count": len({line.supplier for line in lines}), "pending": any(pending_qty(line) for line in lines), "names": names}


def by_supplier(lines):
	"""One row per supplier, those that still owe something first."""
	groups = defaultdict(list)
	for line in lines:
		groups[line.supplier].append(line)
	rows = [_supplier_row(group) for group in groups.values()]
	return sorted(rows, key=lambda r: (-r["pending"], r["supplier_name"].lower()))


def across_requests(lines):
	"""`by_supplier` over the lines of many requests, with the requests each supplier serves, its orders counted, and
	the earliest due date of what it still owes."""
	groups = defaultdict(list)
	for line in lines:
		groups[line.supplier].append(line)
	rows = by_supplier(lines)
	for row in rows:
		group = groups[row["supplier"]]
		due = [line.po_due for line in group if line.po_due and pending_qty(line)]
		row["requests"] = len({line.request for line in group})
		row["order_count"] = len(row["orders"])
		row["due"] = str(min(due)) if due else None
	return rows


def pending_items(lines):
	"""The lines a supplier still owes, the earliest due date first."""
	rows = [
		{
			"supplier": line.supplier,
			"supplier_name": line.supplier_name or line.supplier,
			"po": line.po,
			"item_code": line.item_code,
			"item_name": line.item_name,
			"ordered": flt(line.po_qty),
			"received": flt(line.po_received),
			"pending": pending_qty(line),
			"due": str(line.po_due) if line.po_due else None,
		}
		for line in lines
		if pending_qty(line)
	]
	return sorted(rows, key=lambda r: (r["due"] or "9999-12-31", r["supplier_name"].lower(), r["po"], r["item_code"] or ""))


def pending_qty(line):
	"""What the supplier still has to deliver on this line."""
	if line.docstatus != 1 or line.po_status == "Closed":
		return 0.0
	left = flt(line.po_qty) - flt(line.po_received)
	return left if left > TOLERANCE else 0.0


def order_numbers(lines):
	"""Each order once, in number order. A draft is an order that is started but not yet placed."""
	return [{"name": po, "draft": draft} for po, draft in {line.po: line.docstatus == 0 for line in lines}.items()]


def _supplier_row(lines):
	placed = [line for line in lines if line.docstatus == 1]
	pending = sum(pending_qty(line) for line in lines)
	return {
		"supplier": lines[0].supplier,
		"supplier_name": lines[0].supplier_name or lines[0].supplier,
		"orders": order_numbers(lines),
		"ordered": sum(flt(line.po_qty) for line in placed),
		# Not capped: a supplier that delivered more than ordered shows the real figure.
		"received": sum(flt(line.po_received) for line in placed),
		"pending": pending,
		"state": "pending" if pending else "none_pending" if placed else "draft_only",
	}
