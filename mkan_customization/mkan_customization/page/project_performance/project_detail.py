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
from frappe.utils import nowdate

from mkan_customization.mkan_customization.page.project_performance import scope
from mkan_customization.mkan_customization.page.project_performance.financial import (
	access_level,
	flag,
	may_open_summary,
	project_figures,
	reading_as_administrator,
	standard_page,
)

DOCUMENTS = ("material_requests", "purchase_orders", "purchase_receipts", "purchase_invoices")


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
			"project": self._info(figures),
			"budget": self._budget(figures),
			"plan": {key: classification[key] for key in ("total_expense", "planned", "unplanned", "unclassified")},
			"documents": {key: {"submitted": purchase[key]["submitted"], "draft": purchase[key]["draft"]} for key in DOCUMENTS},
			"commitment": purchase["open_po_summary"],
			"finance": self._finance(figures),
		}

	def _figures(self):
		"""Budget and expense under the user's rights for finance, and the ledger reads of a manager as the block does."""
		with reading_as_administrator() if self.level == "manager" else nullcontext():
			return project_figures(self.project)

	def _allowed(self, project):
		"""The project, if it exists and is one the user may open. Anything else is refused the same way."""
		allowed = scope.allowed_projects()
		found = project and frappe.db.exists("Project", project)
		if not found or (allowed is not None and project not in allowed) or not frappe.has_permission("Project", "read", project):
			frappe.throw(_("You cannot view project {0}.").format(project), frappe.PermissionError)
		return project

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
