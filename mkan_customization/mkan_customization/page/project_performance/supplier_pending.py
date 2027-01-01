"""Pending by supplier: one row per supplier across the Purchase requests of the filters.

Same project access and filters as the request list, and the same pending rule as the supplier view of one request.
"""
import frappe

from mkan_customization.mkan_customization.page.project_performance.documents import MAX_ROWS
from mkan_customization.mkan_customization.page.project_performance.material_requests import MaterialRequests
from mkan_customization.mkan_customization.page.project_performance.supplier_summary import across_requests


class SupplierPending(MaterialRequests):
	"""Purchase requests only, like the cards: an issue or a transfer has no supplier."""

	def page(self, search=None, limit=10, offset=0):
		"""One page of suppliers, those that still owe something first. `search` matches the supplier's name."""
		text = (search or "").strip().lower()
		rows = [row for row in self._suppliers() if text in row["supplier_name"].lower()]
		start = max(int(offset), 0)
		return {"total": len(rows), "rows": rows[start : start + min(max(int(limit), 1), MAX_ROWS)]}

	def _suppliers(self):
		where, params = self._where()
		names = [name for (name,) in frappe.db.sql(f"SELECT DISTINCT d.name {self._from()} WHERE {where}", params)]
		return across_requests([line for lines in self._order_lines(names).values() for line in lines])
