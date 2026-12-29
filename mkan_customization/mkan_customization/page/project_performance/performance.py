"""Performance Report numbers: one row per MR Requester.

A request is a Purchase Material Request that is not cancelled, counted by its request date, as on the Material Requests tab.
Project access and the Project and MR Requester filters work as on that tab, because this is a subclass of it.

Days are counted from the request date:
- to deliver: to the LAST receipt, for requests that are fully received (a delivery is complete only then),
- to first receipt: to the first receipt of those same requests,
- to order: to the first submitted Purchase Order, for every submitted request that has one.

A receipt or an order belongs to a request when its lines name the request. Linking a receipt through its Purchase Order
finds nothing more on this site (checked), so only the direct link is used.
A fully received request with no such receipt, or whose first receipt is dated before the request, cannot be timed.
It is counted as not linked and left out of the averages. A first order dated before the request is left out too.

Levels say how far a request got, by its status: Draft, Pending (nothing ordered), Partially Ordered, Ordered,
Partially Received, Received, Stopped. They add up to the requests. "Processed" is every request that reached an order.
The status is the one of the whole request, also when an Item filter narrows the lines.
"""
from collections import Counter, defaultdict

import frappe

from mkan_customization.mkan_customization.page.project_performance.material_requests import MaterialRequests

ORDERS = """
	SELECT oi.material_request AS request, MIN(po.transaction_date) AS first_order
	FROM `tabPurchase Order Item` oi INNER JOIN `tabPurchase Order` po ON po.name = oi.parent
	WHERE po.docstatus = 1 AND IFNULL(oi.material_request, '') != ''
	GROUP BY oi.material_request"""
RECEIPTS = """
	SELECT ri.material_request AS request, MIN(pr.posting_date) AS first_receipt, MAX(pr.posting_date) AS last_receipt
	FROM `tabPurchase Receipt Item` ri INNER JOIN `tabPurchase Receipt` pr ON pr.name = ri.parent
	WHERE pr.docstatus = 1 AND pr.is_return = 0 AND IFNULL(ri.material_request, '') != ''
	GROUP BY ri.material_request"""
COLUMNS = "d.name, d.owner, d.transaction_date, d.docstatus, d.status, d.per_received, o.first_order, r.first_receipt, r.last_receipt"
# status -> key of the level. A status not listed is counted as "other", so the levels always add up to the requests.
LEVELS = {
	"Draft": "draft", "Pending": "pending", "Partially Ordered": "partly_ordered", "Ordered": "ordered",
	"Partially Received": "partly_received", "Received": "received", "Stopped": "stopped",
}
PROCESSED = ("partly_ordered", "ordered", "partly_received", "received")


class RequesterPerformance(MaterialRequests):
	def report(self):
		"""`rows` per requester, `total` of those rows, and `team` (every requester) when one requester is picked."""
		requests = self._requests()
		people = self._people({r.owner for r in requests})
		by_person = defaultdict(list)
		for r in requests:
			by_person[people[r.owner][0]].append(r)
		names = dict(people.values())
		rows = [{"user": user, "requester": names[user], **_tally(group)} for user, group in by_person.items()]
		rows.sort(key=lambda r: (-r["requests"], r["requester"]))
		return {"rows": rows, "total": _tally(requests), "team": self._team()}

	def _people(self, owners):
		"""{owner as stored: (user id, full name)}. Some old documents hold the user id in another letter case.
		The database treats those as one person, so the report must too, or a person shows twice and a click opens more than the row says."""
		found = {u.name.lower(): u for u in frappe.get_all("User", filters={"name": ["in", list(owners)]}, fields=["name", "full_name"])} if owners else {}
		people = {}
		for owner in owners:
			user = found.get(owner.lower())
			people[owner] = (user.name, " ".join((user.full_name or "").split()) or user.name) if user else (owner.lower(), owner)
		return people

	def _team(self):
		"""Every requester, same period and project. Only worth showing next to one picked person."""
		if not self.filters.requester:
			return None
		return _tally(RequesterPerformance(dict(self.filters, requester=None))._requests())

	def _requests(self):
		"""One row per request in scope, with the dates of its first order and its first and last receipt."""
		where, params = self._where()
		return frappe.db.sql(
			f"""
			SELECT {COLUMNS}
			{self._from()}
			LEFT JOIN ({ORDERS}) o ON o.request = d.name
			LEFT JOIN ({RECEIPTS}) r ON r.request = d.name
			WHERE {where}
			GROUP BY {COLUMNS}
			""",
			params,
			as_dict=True,
		)


def _tally(requests):
	"""The numbers of one group of requests: a person, or everybody."""
	submitted = [r for r in requests if r.docstatus == 1]
	received = [r for r in submitted if r.per_received >= 100]
	timed = [r for r in received if _delivery_known(r)]
	ordered = [r for r in submitted if r.first_order and r.first_order >= r.transaction_date]
	return {
		"requests": len(requests),
		"submitted": len(submitted),
		"received": len(received),
		"deliver_days": _average(_days(r.last_receipt, r.transaction_date) for r in timed),
		"first_days": _average(_days(r.first_receipt, r.transaction_date) for r in timed),
		"deliver_n": len(timed),
		"order_days": _average(_days(r.first_order, r.transaction_date) for r in ordered),
		"order_n": len(ordered),
		"not_linked": len(received) - len(timed),
		**_levels(requests),
	}


def _levels(requests):
	"""How many requests stand at each level, and how many reached an order."""
	counts = Counter(LEVELS.get(r.status or "Draft", "other") for r in requests)
	return {
		"levels": {key: counts[key] for key in (*LEVELS.values(), "other")},
		"processed": sum(counts[key] for key in PROCESSED),
	}


def _delivery_known(request):
	return request.first_receipt is not None and request.first_receipt >= request.transaction_date


def _days(later, earlier):
	return (later - earlier).days


def _average(days):
	days = list(days)
	return round(sum(days) / len(days), 1) if days else None
