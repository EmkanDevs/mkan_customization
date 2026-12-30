"""The budget detail of one project, for the dialog that opens from the Project Financial Summary block.

The figures come from the standard Project Financial Summary page's own functions, project-to-date like the block.
What a user sees depends on the access level of financial.py:
- finance: everything below, plus the contract value and the income and profit of the project.
- manager: the budget, the expense, how it splits into planned and unplanned, the purchase documents and what is
  committed on open orders. Never the contract value, income or profit, and never the ledger lines behind the
  expense (the standard page lists them as "details"; they are left out here).
"""
from contextlib import nullcontext

import frappe
from frappe import _
from frappe.utils import flt, nowdate

from mkan_customization.mkan_customization.page.project_performance import scope
from mkan_customization.mkan_customization.page.project_performance.financial import (
	CACHE_SECONDS,
	access_level,
	checked_project,
	flag,
	may_open_summary,
	project_figures,
	reading_as_administrator,
	standard_page,
)

DOCUMENTS = ("material_requests", "purchase_orders", "purchase_receipts", "purchase_invoices")
LIST_FIELDS = ("name", "status", "docstatus", "date")


class ProjectDetail:
	def __init__(self, project):
		scope.resolve({})  # who may open the page, and Project read
		self.level = access_level()
		if not self.level:
			frappe.throw(_("The project budget is shown to project managers and finance users."), frappe.PermissionError)
		self.project = self._allowed(str(project or "").strip())

	def report(self):
		figures = self._figures()
		# The project is checked, so the document reads can run without the user's own child-table rights:
		# the standard functions read Purchase Order Item, which a finance user may lack.
		with reading_as_administrator():
			classification = standard_page().get_expense_classification(
				self.project, figures["company"], figures["start"], nowdate(), figures["pnl"]["expense"]
			)
			purchase = standard_page().get_purchase_status(self.project, figures["company"])
		return {
			"level": self.level,
			"full_summary": self.level == "finance" and may_open_summary(),
			"cache_minutes": CACHE_SECONDS // 60,
			"project": self._info(figures),
			"budget": self._budget(figures),
			"plan": {key: classification[key] for key in ("total_expense", "planned", "unplanned", "unclassified")},
			"documents": {key: {"submitted": purchase[key]["submitted"], "draft": purchase[key]["draft"]} for key in DOCUMENTS},
			"lists": self._lists(purchase),
			"commitment": purchase["open_po_summary"],
			"finance": self._finance(figures),
		}

	def _figures(self):
		"""Budget and expense under the user's rights for finance, and the ledger reads of a manager as the block does."""
		with reading_as_administrator() if self.level == "manager" else nullcontext():
			return project_figures(self.project)

	def _allowed(self, project):
		"""The project, if it exists and is one the user may open. Anything else is refused the same way."""
		return checked_project(project)

	@staticmethod
	def _info(figures):
		doc = figures["doc"]
		return {
			"name": doc.name,
			"project_name": (doc.project_name or "").strip() or doc.name,
			"status": doc.status,
			"company": figures["company"],
			"currency": frappe.get_cached_value("Company", figures["company"], "default_currency"),
		}

	@staticmethod
	def _budget(figures):
		compare, budget = figures["compare"], figures["budget"]["approved_budget"]
		return {
			"approved": budget,
			"expense": compare["ptd_expense"],
			"left": budget - compare["ptd_expense"] if budget else None,
			"usage_percent": compare["usage_percent"],
			"flag": flag(compare),
		}

	@classmethod
	def _lists(cls, purchase):
		"""The documents behind each purchase card, as the standard page lists them when a card is clicked.

		A Material Request carries a quantity (the lines are added in each line's own unit, so units can mix,
		as on that page), the other three a value: the project's own share of the document. The standard page
		also sends the whole document total, which holds the lines of other projects too, so it is left out.
		"""
		lists = {}
		for key in DOCUMENTS:
			documents = purchase[key]["documents"]
			measures = ("qty", "item_count") if key == "material_requests" else ("amount",)
			lists[key] = {"documents": [{f: d[f] for f in LIST_FIELDS + measures} for d in documents], **cls._totals(documents, measures)}
		return lists

	@staticmethod
	def _totals(documents, measures):
		sums = {f: sum(d[f] for d in documents) for f in measures}
		return {f: (value if f == "item_count" else flt(value, 3 if f == "qty" else 2)) for f, value in sums.items()}

	def _finance(self, figures):
		if self.level != "finance":
			return None
		sales = standard_page().get_sales_order_summary(self.project, figures["company"])
		pnl = figures["pnl"]
		return {
			"contract_value": sales["value"],
			"contract_count": sales["contract_count"],
			"sales_order_count": sales["sales_order_count"],
			"income": pnl["income"],
			"profit_loss": pnl["profit_loss"],
		}
