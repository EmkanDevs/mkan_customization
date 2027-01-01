"""The Needs Attention tab: what is waiting, and where the money of the period went.

Waiting is a snapshot of now, so the period does not apply to it. The project, requester and access rules still do.
Every number comes from the same tab classes as the three document tabs, so a tile equals what that tab would show.
All SQL here is fixed text of this package. User input only travels as query parameters.
"""
from collections import namedtuple

import frappe
from frappe.utils import add_months, getdate

from mkan_customization.mkan_customization.page.project_performance.material_requests import MaterialRequests
from mkan_customization.mkan_customization.page.project_performance.purchase_orders import LATE_ORDER, PurchaseOrders
from mkan_customization.mkan_customization.page.project_performance.purchase_receipts import LINE_UNBILLED, PurchaseReceipts

WAIT_DAYS = 3
TOP_SUPPLIERS = 10
MAX_ROWS = 100
OLD_DATE = f"d.transaction_date < DATE_SUB(CURDATE(), INTERVAL {WAIT_DAYS} DAY)"
OLD_DRAFT = f"d.docstatus = 0 AND d.creation < DATE_SUB(NOW(), INTERVAL {WAIT_DAYS} DAY)"

# A request is late line by line: the line is past its Required By date (the document's date when the line has none)
# and is not fully received. A stopped request is on hold on purpose, so it is never late.
LATE_REQUEST = ("d.docstatus = 1 AND d.status != 'Stopped' AND COALESCE(i.schedule_date, d.schedule_date) < CURDATE() "
	"AND i.received_qty < i.stock_qty")

# tab: mr, po or pr. condition and since: SQL on the document `d` (and its line `i`). measure: the sum of the tab shown as the amount.
# progress: the list shows how much of it is received.
Kind = namedtuple("Kind", "key tab title sub colour condition since measure progress", defaults=(False,))
KINDS = [
	Kind("mr_waiting", "mr", "Requests Not Ordered", f"Submitted over {WAIT_DAYS} days ago, nothing ordered", "red",
		f"d.docstatus = 1 AND d.status = 'Pending' AND {OLD_DATE}", "d.transaction_date", "amount"),
	Kind("mr_late", "mr", "Late Requests", "A line is past its required date and not fully received", "red",
		LATE_REQUEST, "COALESCE(i.schedule_date, d.schedule_date)", "amount", True),
	Kind("po_late", "po", "Late Purchase Orders", "Past the required date and not fully received", "red",
		LATE_ORDER, "d.schedule_date", "amount", True),
	Kind("pr_unbilled", "pr", "Receipts Not Yet Billed", "Submitted, no invoice covers them yet", "purple",
		"d.docstatus = 1 AND d.status IN ('To Bill', 'Partly Billed') "
		# A line with nothing left to bill does not keep its receipt waiting, though ERPNext may keep the receipt open.
		f"AND (i.amount = 0 OR ROUND({LINE_UNBILLED}, 2) > 0)", "d.posting_date", "unbilled"),
	Kind("mr_draft", "mr", "Draft Requests", f"Draft for over {WAIT_DAYS} days", "amber", OLD_DRAFT, "d.creation", "amount"),
	Kind("po_draft", "po", "Draft Purchase Orders", f"Draft for over {WAIT_DAYS} days", "amber", OLD_DRAFT, "d.creation", "amount"),
	Kind("pr_draft", "pr", "Draft Purchase Receipts", f"Draft for over {WAIT_DAYS} days", "amber", OLD_DRAFT, "d.creation", "amount"),
]
BY_KEY = {k.key: k for k in KINDS}


def make_tabs(filters):
	"""The three document tabs, each with the same filters and the same project access."""
	return {"mr": MaterialRequests(filters), "po": PurchaseOrders(filters), "pr": PurchaseReceipts(filters)}


class Attention:
	def __init__(self, filters):
		self.tabs = make_tabs(filters)
		self.filters = self.tabs["po"].filters

	# ---- waiting

	def tiles(self):
		"""One tile per kind: how many documents wait, what they are worth, and the oldest."""
		out = []
		for k in KINDS:
			totals = self.tabs[k.tab].waiting_totals(k.condition, k.measure)
			out.append({"kind": k.key, "title": k.title, "sub": k.sub, "colour": k.colour,
				"count": int(totals.docs), "amount": float(totals.amount)})
		return out

	def rows(self, kind=None, search=None, limit=10, offset=0):
		"""One page of the waiting documents, oldest first. `kind` is one kind, or all of them."""
		if kind and kind not in BY_KEY:
			frappe.throw(frappe._("Unknown kind."))
		kinds = [BY_KEY[kind]] if kind else KINDS
		parts, params = [], {}
		for k in kinds:
			sql, part_params = self.tabs[k.tab].waiting_select(k.key, k.condition, k.since, k.measure, search, k.progress)
			parts.append(sql)
			params.update(part_params)
		union = " UNION ALL ".join(parts)
		total = frappe.db.sql(f"SELECT COUNT(*) FROM ({union}) u", params)[0][0]
		rows = frappe.db.sql(
			f"""SELECT u.*, DATEDIFF(CURDATE(), u.since) AS age_days FROM ({union}) u
			ORDER BY u.since, u.name LIMIT %(offset)s, %(limit)s""",
			{**params, "limit": min(max(int(limit), 1), MAX_ROWS), "offset": max(int(offset), 0)},
			as_dict=True,
		)
		self._show_names(rows)
		return {"total": total, "rows": rows}

	def _show_names(self, rows):
		tab = self.tabs["mr"]
		projects = tab._project_names(c for r in rows for c in (r.project or "").split(", "))
		people = tab._full_names({r.person for r in rows if r.person})
		for r in rows:
			r.project_name = ", ".join(projects.get(c, c) for c in (r.project or "").split(", ") if c)
			r.requester = people.get(r.person, r.person)
			r.label = BY_KEY[r.kind].title
			r.since, r.amount, r.age_days = str(r.since)[:10], float(r.amount), int(r.age_days or 0)
			r.received_pct = None if r.received_pct is None else int(r.received_pct)

	# ---- spend

	def spend(self):
		"""What was ordered and received in the period, who got the orders, and the same by month."""
		po, pr = self.tabs["po"].summary(), self.tabs["pr"].summary()
		cards = _spend(po["cards"], pr["cards"])
		suppliers = self.tabs["po"].grouped("COALESCE(NULLIF(d.supplier_name, ''), d.supplier)", "amount", limit=TOP_SUPPLIERS)
		return {
			"cards": cards,
			"previous": {**_spend(po["previous"], pr["previous"]), "from_date": po["previous"]["from_date"], "to_date": po["previous"]["to_date"]},
			"suppliers": _with_others(suppliers, cards["ordered"]),
			"months": self._months(),
		}

	def _months(self):
		"""Ordered and received amounts for every month of the period, quiet months as zero."""
		ordered = self.tabs["po"].grouped("DATE_FORMAT(d.transaction_date, '%%Y-%%m')", "amount", order="label")
		received = self.tabs["pr"].grouped("DATE_FORMAT(d.posting_date, '%%Y-%%m')", "amount", order="label")
		ordered, received = {r["label"]: r["amount"] for r in ordered}, {r["label"]: r["amount"] for r in received}
		months, day, last = [], getdate(self.filters.from_date).replace(day=1), getdate(self.filters.to_date)
		while day <= last:
			key = day.strftime("%Y-%m")
			months.append({"month": key, "ordered": ordered.get(key, 0), "received": received.get(key, 0)})
			day = add_months(day, 1)
		return months


def _spend(po, pr):
	"""The four amounts of the spend cards from the cards of the orders tab and of the receipts tab."""
	return {
		"ordered": po["amount"] - po["draft_amount"],
		"received": pr["amount"] - pr["draft_amount"],
		"unbilled": pr["unbilled"],
		"drafts": po["draft_amount"] + pr["draft_amount"],
	}


def _with_others(suppliers, total):
	"""Add each supplier's share of the total, and one row for everyone outside the top."""
	# Some supplier names carry trailing spaces.
	rows = [{**s, "label": (s["label"] or "").strip(), "share": round(s["amount"] / total * 100, 1) if total else 0} for s in suppliers]
	rest = total - sum(s["amount"] for s in suppliers)
	if rest > 0.5:
		rows.append({"label": None, "amount": rest, "share": round(rest / total * 100, 1)})
	return rows
