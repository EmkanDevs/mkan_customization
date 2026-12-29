"""One Material Request, supplier by supplier: the orders raised for it, the quantities, and what is still pending.

Same project access and filters as the request list, so the figures of a request agree with its row.
The orders are those linked to a request line. An order line that only names the request is not linked and is left out,
as it is on the list.
"""
import frappe
from frappe import _

from mkan_customization.mkan_customization.page.project_performance.material_requests import MaterialRequests
from mkan_customization.mkan_customization.page.project_performance.supplier_summary import TOLERANCE, by_supplier, pending_items


class RequestSuppliers(MaterialRequests):
	def report(self, request):
		head = self._head(str(request or "").strip())
		lines = self._order_lines([head["name"]]).get(head["name"], [])
		return {
			"request": head,
			"suppliers": by_supplier(lines),
			"pending_items": pending_items(lines),
			"order_count": len({line.po for line in lines}),
		}

	def _head(self, request):
		"""The request with its quantities. A request outside the user's projects is refused, as if it did not exist."""
		where, params = self._where(period=False)
		params["request"] = request
		found = frappe.db.sql(
			f"""
			SELECT d.name, d.status, d.{self.DATE} AS posting_date, MIN({self.REQUESTER}) AS person, {self._totals()},
				COALESCE(SUM(i.stock_qty - i.ordered_qty > {TOLERANCE}), 0) AS open_lines,
				COALESCE(SUM(GREATEST(i.stock_qty - i.ordered_qty, 0)), 0) AS not_ordered
			{self._from()}
			WHERE {where} AND d.name = %(request)s
			GROUP BY d.name, d.status, d.{self.DATE}
			""",
			params,
			as_dict=True,
		)
		if not found:
			frappe.throw(_("You cannot view Material Request {0}.").format(request), frappe.PermissionError)
		self._show_names(found)
		head = found[0]
		head["not_ordered"], head["open_lines"] = float(head["not_ordered"]), int(head["open_lines"])
		return head
