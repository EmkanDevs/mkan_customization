"""The Project Financial Summary block of the Performance Report tab (it was on the Needs Attention tab until Meet-21112).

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
from frappe import _
from frappe.utils import flt, getdate, nowdate

from mkan_customization.mkan_customization.page.project_performance import scope
from mkan_customization.mkan_customization.page.project_performance.attention import make_tabs

CACHE_SECONDS = 120  # how old the budget and expense figures of a project may be
FIGURE_KEY = "ppd_project_figures"
MAX_ROWS = 50
NEAR_LIMIT = 90  # percent of the budget used from which a project is flagged
FINANCE_ROLES = {"Accounts Manager", "Accounts User", "System Manager"}
MANAGER_ROLES = {"Projects Manager"}


class FinancialSummary:
	def __init__(self, filters):
		self.tabs = make_tabs(filters)

	def rows(self, limit=10, offset=0, with_figures=True):
		"""One page of projects. Without figures it is the list, which is fast, plus the figures that are already kept.
		The figures cost a Profit and Loss report per project, so the page asks for the rest apart (`figures`) and
		fills the rows in as they come. A row without a `flag` is one it still has to ask for."""
		level = access_level()
		if not level:
			return {"allowed": False, "total": 0, "rows": [], "left_out": 0}
		counts = self._activity()
		projects = self._projects(counts)
		start = max(int(offset), 0)
		page = projects[start : start + min(max(int(limit), 1), MAX_ROWS)]
		# A manager's figures are kept under Administrator, so a list that looks them up must run as that too.
		with reading_as_administrator() if level == "manager" else nullcontext():
			rows = [self._row(p, counts[p.name], level, with_figures) for p in page]
		return {
			"allowed": True,
			"level": level,
			# The full page has its own roles and its own finance rule, so a link is only offered where it opens.
			"full_summary": level == "finance" and may_open_summary(),
			"cache_minutes": CACHE_SECONDS // 60,
			"total": len(projects),
			"rows": rows,
			# Documents can carry a project code that has no Project record (demo data). Nothing can be said about those.
			"left_out": len(counts) - len(projects),
		}

	def figures(self, projects):
		"""The figures of the named projects, for rows that `rows(with_figures=False)` listed.

		Every project is checked as the project dialog does, so this cannot be used to read one the user may not open."""
		level = access_level()
		if not level:
			return {"allowed": False, "figures": {}}
		names = scope.picked_projects(projects)
		if len(names) > MAX_ROWS:
			frappe.throw(_("At most {0} projects at a time.").format(MAX_ROWS))
		for name in names:
			checked_project(name)
		with reading_as_administrator() if level == "manager" else nullcontext():
			return {"allowed": True, "level": level, "figures": {name: self._numbers(name, level) for name in names}}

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

	def _row(self, project, docs, level, with_figures=True):
		row = {
			"project": project.name,
			"project_name": (project.project_name or "").strip() or project.name,
			"status": project.status,
			"docs": docs,
		}
		return {**row, **self._numbers(project.name, level, only_kept=not with_figures)}

	@staticmethod
	def _numbers(project_name, level, only_kept=False):
		figures = kept_figures(project_name) if only_kept else project_figures(project_name)
		if not figures:
			return {}
		compare = figures["compare"]
		return {
			"contract_value": standard_page().get_sales_order_summary(project_name, figures["company"])["value"] if level == "finance" else None,
			"budget": figures["budget"]["approved_budget"],
			"expense": compare["ptd_expense"],
			"usage_percent": compare["usage_percent"],
			"flag": flag(compare),
		}


def checked_project(project):
	"""The project, if it exists and the user may open it. Anything else is refused the same way, so a name cannot be probed."""
	allowed = scope.allowed_projects()
	found = project and frappe.db.exists("Project", project)
	if not found or (allowed is not None and project not in allowed) or not frappe.has_permission("Project", "read", project):
		frappe.throw(_("You cannot view project {0}.").format(project), frappe.PermissionError)
	return project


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
	"""Budget and project-to-date expense of one project, from the standard page's functions.

	Kept for CACHE_SECONDS: each project costs a full Profit and Loss report, about 0.1 s, so a page of 10 rows took
	over a second every time. The figures follow the rights of whoever reads them, so the user is part of the key.
	A manager's are read as Administrator, which means all managers share one entry.
	"""
	figures = kept_figures(project_name)
	if figures is None:
		figures = _read_figures(project_name)
		frappe.cache.set_value(_figure_key(project_name), figures, expires_in_sec=CACHE_SECONDS)
	return figures


def kept_figures(project_name):
	"""The figures if they are already kept, else None. Never reads the ledger, so the project list can use it."""
	# expires=True: a value with an expiry must not be copied into the process cache, where it would outlive it.
	return frappe.cache.get_value(_figure_key(project_name), expires=True)


def clear_figure_cache():
	frappe.cache.delete_keys(FIGURE_KEY)


def _figure_key(project_name):
	return f"{FIGURE_KEY}::{frappe.session.user}::{project_name}"


def _read_figures(project_name):
	pfs = standard_page()
	doc = frappe.get_doc("Project", project_name)
	company = doc.company or frappe.defaults.get_user_default("Company")
	budget = pfs.get_approved_cost_budget(project_name, doc)
	start = pfs.get_earliest_accounting_date(project_name, company, doc, _first_fiscal_year(company))
	pnl = pfs.get_pnl_summary(project_name, company, start, nowdate())
	return {
		# Plain data only, so it can be cached: the P&L account lines and the full Project are not needed.
		"doc": frappe._dict(name=doc.name, project_name=doc.project_name, status=doc.status),
		"company": company,
		"budget": budget,
		"start": start,
		"pnl": {key: pnl[key] for key in ("income", "expense", "profit_loss")},
		"compare": pfs.calculate_budget_comparison(budget, pnl["expense"]),
	}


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
