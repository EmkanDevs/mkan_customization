"""Whitelisted methods for the IT Staff Performance page."""
import frappe
from frappe import _
from frappe.utils import cint

from mkan_customization import kpi_export
from mkan_customization.it_kpi import company, evaluations, scope, summary, todo
from mkan_customization.it_kpi.attention import Attention
from mkan_customization.it_kpi.changes import Changes
from mkan_customization.it_kpi.evaluation_summary import EvaluationSummary
from mkan_customization.it_kpi.inventory import Assets, Sims
from mkan_customization.it_kpi.overview import Overview, team_average
from mkan_customization.it_kpi.tickets import Tickets
from mkan_customization.it_kpi.scope import MANAGER_ROLE, STAFF_ROLE
from mkan_customization.it_kpi.tasks import Tasks

ALLOWED_ROLES = (STAFF_ROLE, MANAGER_ROLE, "System Manager")
MAX_PAGE_SIZE = 100


@frappe.whitelist()
def get_page_context():
	"""Role flags for the UI."""
	_check_access()
	is_manager = scope.resolve()["is_manager"]
	return {"is_staff_only": not is_manager, "can_evaluate": is_manager}


@frappe.whitelist()
def get_scope(filters=None):
	"""Resolved dates and users."""
	ctx = _resolve(filters)
	users = scope.users_in_scope(ctx)
	names = scope.full_names(users)
	return {
		"from_date": ctx["filters"].from_date,
		"to_date": ctx["filters"].to_date,
		"users": [{"user": u, "full_name": names[u]} for u in users],
	}


@frappe.whitelist()
def get_company_names(filters=None):
	"""Companies for the filter list: every Branch, plus any SIM supplier company."""
	return company.names(_resolve(filters))


@frappe.whitelist()
def get_companies(filters=None):
	"""One row per non-CPC company for the By Company block."""
	return company.breakdown(_resolve(filters))


@frappe.whitelist()
def get_dashboard(filters=None):
	return Overview(_resolve(filters)).data()


@frappe.whitelist()
def get_staff(filters=None):
	return Overview(_resolve(filters)).staff_rows()


@frappe.whitelist()
def get_tickets(filters=None):
	return Tickets(_resolve(filters)).overview()


@frappe.whitelist()
def get_ticket_rows(filters=None, group=None, type=None, scope="raised", limit=10, offset=0, search=None):
	mode = scope if scope in ("raised", "closed", "open") else "raised"
	return Tickets(_resolve(filters)).rows(group, type, mode, _limit(limit), _offset(offset), search)


@frappe.whitelist()
def get_tasks(filters=None):
	return Tasks(_resolve(filters)).overview()


@frappe.whitelist()
def get_task_rows(filters=None, kind="all", scope="started", limit=10, offset=0, status=None, search=None):
	kind = kind if kind in ("project", "standalone") else "all"
	mode = scope if scope in ("done", "open", "overdue") else "started"
	return Tasks(_resolve(filters)).rows(kind, mode, _limit(limit), _offset(offset), status or None, search)


@frappe.whitelist()
def get_project_rows(filters=None, limit=10, offset=0, search=None):
	return Tasks(_resolve(filters)).projects(_limit(limit), _offset(offset), search)


@frappe.whitelist()
def get_evaluations(filters=None):
	_check_access()
	return evaluations.list_evaluations(filters)


@frappe.whitelist()
def get_evaluation(name):
	_check_access()
	return evaluations.get_evaluation(name)


@frappe.whitelist()
def get_evaluation_form():
	_check_access()
	return evaluations.get_form_data()


@frappe.whitelist(methods=["POST"])
def save_evaluation(data, submit=0):
	_check_access()
	return evaluations.save_evaluation(data, submit)


@frappe.whitelist()
def get_evaluation_facts(it_user, from_date, to_date):
	"""The numbers of one IT user for a period, shown beside the ratings in the evaluation dialog."""
	_check_access()
	evaluations.require_evaluator()
	ctx = scope.resolve({"it_user": it_user, "from_date": from_date, "to_date": to_date})
	rows = Overview(ctx).staff_rows()
	return rows[0] if rows else None


@frappe.whitelist()
def get_evaluation_history(filters=None):
	return EvaluationSummary(_resolve(filters)).history()


@frappe.whitelist()
def get_team_average(filters=None):
	"""Average per team member, for the comparison on a person's page. Never a colleague's own numbers."""
	return team_average(_resolve(filters))


@frappe.whitelist()
def get_todo(filters=None):
	"""The oldest records a person has to deal with: aged tickets, overdue tasks, reopened tickets."""
	return todo.get_todo(_resolve(filters))


@frappe.whitelist()
def get_nudges(view_as=None):
	"""A short warning for a person looking at their own records. None for anyone else."""
	return todo.get_nudges(_resolve({"view_as": view_as}))


@frappe.whitelist()
def get_evaluation_summary(filters=None):
	return EvaluationSummary(_resolve(filters)).data()


@frappe.whitelist(methods=["POST"])
def export_excel(filters=None):
	"""Queue the workbook for the same filters and scope as the screen. The page downloads it when ready."""
	_check_access()
	scope.resolve(filters)  # report bad filters or scope now, not from the background job
	return kpi_export.start("it", "mkan_customization.it_kpi.export.build_export", filters)


@frappe.whitelist()
def get_attention(filters=None):
	return Attention(_resolve(filters)).data()


@frappe.whitelist()
def get_attention_rows(filters=None, kind="pending", limit=10, offset=0, search=None):
	return Attention(_resolve(filters)).rows(kind, _limit(limit), _offset(offset), search)


@frappe.whitelist()
def get_recent_changes(filters=None, hours=72, limit=10, offset=0, search=None, doctype=None):
	"""Records created or updated in the last `hours`, newest first. The window replaces the period filter.
	`doctype` shows one record type only, such as "Task". Changes ignores an unknown one."""
	return Changes(_resolve(filters), hours).rows(_limit(limit), _offset(offset), search, doctype)


@frappe.whitelist()
def get_document_summary(doctype, name):
	_check_access()
	return summary.get_summary(doctype, name)


@frappe.whitelist()
def get_assets(filters=None):
	return Assets(_resolve(filters)).overview()


@frappe.whitelist()
def get_asset_rows(filters=None, type=None, scope="added", limit=10, offset=0, status=None, search=None):
	return Assets(_resolve(filters)).rows(type, _scope(scope), _limit(limit), _offset(offset), _status(status), search)


@frappe.whitelist()
def get_sims(filters=None):
	return Sims(_resolve(filters)).overview()


@frappe.whitelist()
def get_sim_rows(filters=None, type=None, scope="added", limit=10, offset=0, status=None, search=None):
	return Sims(_resolve(filters)).rows(type, _scope(scope), _limit(limit), _offset(offset), _status(status), search)


def _resolve(filters):
	_check_access()
	return scope.resolve(filters)


def _check_access():
	if not set(frappe.get_roles()) & set(ALLOWED_ROLES):
		frappe.throw(_("You are not permitted to view this page."), frappe.PermissionError)


def _status(value):
	return value if value in ("In Use", "In Storage", "Other") else None


def _scope(value):
	return "all" if value == "all" else "added"


def _limit(value):
	return min(max(cint(value), 1), MAX_PAGE_SIZE)


def _offset(value):
	return max(cint(value), 0)
