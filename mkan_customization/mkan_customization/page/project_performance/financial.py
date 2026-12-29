"""The Project Financial Summary block of the Needs Attention tab.

One row per project that has a Material Request, Purchase Order or Purchase Receipt in the period (and in the user's
access). The figures are the ones of the standard Project Financial Summary page: its own functions are called, so the
two cannot disagree. They are project-to-date, so the period only decides which projects are listed.
Who sees them:
- Finance users (accounts roles, or the right to read the ledger), as on that page: every column.
- Project managers (role Projects Manager, no ledger rights): the budget and the expense of the projects they may open,
  not the contract value. Their figures are read on their behalf, because the standard functions check ledger rights.
"""
from collections import Counter
from contextlib import contextmanager, nullcontext

import frappe
from frappe.utils import flt, getdate, nowdate

from mkan_customization.mkan_customization.page.project_performance.attention import make_tabs

MAX_ROWS = 50
NEAR_LIMIT = 90  # percent of the budget used from which a project is flagged
FINANCE_ROLES = {"Accounts Manager", "Accounts User", "System Manager"}
MANAGER_ROLES = {"Projects Manager"}


class FinancialSummary:
	def __init__(self, filters):
		self.tabs = make_tabs(filters)

	def rows(self, limit=10, offset=0):
		level = access_level()
		if not level:
			return {"allowed": False, "total": 0, "rows": [], "left_out": 0}
		counts = self._activity()
		projects = self._projects(counts)
		start = max(int(offset), 0)
		page = projects[start : start + min(max(int(limit), 1), MAX_ROWS)]
		with reading_as_administrator() if level == "manager" else nullcontext():
			rows = [self._row(p, counts[p.name], level) for p in page]
		return {
			"allowed": True,
			"level": level,
			# The full page has its own roles and its own finance rule, so a link is only offered where it opens.
			"full_summary": level == "finance" and may_open_summary(),
			"total": len(projects),
			"rows": rows,
			# Documents can carry a project code that has no Project record (demo data). Nothing can be said about those.
			"left_out": len(counts) - len(projects),
		}

	def _activity(self):
		"""Documents of the period per project code, over the three tabs."""
		counts = Counter()
		for tab in self.tabs.values():
			counts.update(tab.project_counts())
		return counts

	def _projects(self, counts):
		if not counts:
			return []
		found = frappe.get_all("Project", filters={"name": ["in", list(counts)]}, fields=["name", "project_name", "status", "company"])
		return sorted(found, key=lambda p: (-counts[p.name], p.name))

	def _row(self, project, docs, level):
		figures = project_figures(project.name)
		compare = figures["compare"]
		return {
			"project": project.name,
			"project_name": (project.project_name or "").strip() or project.name,
			"status": project.status,
			"docs": docs,
			"contract_value": standard_page().get_sales_order_summary(project.name, figures["company"])["value"] if level == "finance" else None,
			"budget": figures["budget"]["approved_budget"],
			"expense": compare["ptd_expense"],
			"usage_percent": compare["usage_percent"],
			"flag": flag(compare),
		}


def access_level():
	"""finance (the rule of the standard page: accounts roles, or the right to read the ledger), manager, or None."""
	roles = set(frappe.get_roles())
	if roles & FINANCE_ROLES or frappe.has_permission("GL Entry", "read"):
		return "finance"
	return "manager" if roles & MANAGER_ROLES else None


@contextmanager
def reading_as_administrator():
	"""Run the standard functions as Administrator, for the figures of projects the manager may already open.

	Only the user name is switched, and always put back. frappe.set_user would also wipe the session data and the
	form of the request."""
	session = frappe.local.session
	user = session.user
	session.user = "Administrator"
	try:
		yield
	finally:
		session.user = user


def may_open_summary():
	"""Whether the user may open the full page: it has its own role list."""
	return frappe.get_doc("Page", "project-financial-summary").is_permitted()


def project_figures(project_name):
	"""Budget and project-to-date expense of one project, from the standard page's functions."""
	pfs = standard_page()
	doc = frappe.get_doc("Project", project_name)
	company = doc.company or frappe.defaults.get_user_default("Company")
	budget = pfs.get_approved_cost_budget(project_name, doc)
	start = pfs.get_earliest_accounting_date(project_name, company, doc, _first_fiscal_year(company))
	pnl = pfs.get_pnl_summary(project_name, company, start, nowdate())
	return {"doc": doc, "company": company, "budget": budget, "start": start, "pnl": pnl, "compare": pfs.calculate_budget_comparison(budget, pnl["expense"])}


def standard_page():
	# Imported when needed, so this page still loads on a site without the construction app.
	from cpc_construction_management.cpc_construction_management.page.project_financial_summary import project_financial_summary

	return project_financial_summary


def _first_fiscal_year(company):
	from erpnext.accounts.utils import get_fiscal_years

	years = get_fiscal_years(company=company)
	return getdate(years[-1].year_start_date) if years else None


def flag(compare):
	"""over, near, none (no budget) or ok.
	A budget of 0 counts as no budget: the cost budget field of a project saves as 0 when nobody filled it,
	and the standard page reads that as "over budget" for any expense."""
	if not compare["is_available"] or not compare["approved_budget"]:
		return "none"
	if compare["is_over_budget"]:
		return "over"
	return "near" if flt(compare["usage_percent"]) >= NEAR_LIMIT else "ok"
