"""Recent Changes: IT records created or updated in the last few hours or days, newest first.

Each row is one record with its latest change: what happened ("New ticket", "Task completed"),
the record's status now, who made the change and when. It uses the record's own creation and
modified fields, so it shows the last change of each record, not every edit in between.
"What changed" ("Status: Open -> Closed") comes from the Version that Frappe saves with each edit.
Track Changes is on for these doctypes from December 2026 (fixtures/property_setter.json), so older
edits have no Version and show only the event.

The time window replaces the page's period. The other filters and the user's scope still apply,
the same way as on the rest of the page. SQL fragments are fixed strings. User input only travels
as query parameters.
"""
import re

import frappe
from frappe.utils import add_to_date, get_datetime, now_datetime, strip_html

from mkan_customization.it_kpi import company
from mkan_customization.it_kpi import search as text_search
from mkan_customization.it_kpi.inventory import Assets, Sims
from mkan_customization.it_kpi.scope import full_names
from mkan_customization.it_kpi.tasks import BASE as TASK_BASE
from mkan_customization.it_kpi.tasks import Tasks
from mkan_customization.it_kpi.tickets import BASE as TICKET_BASE
from mkan_customization.it_kpi.tickets import Tickets

WINDOWS = (24, 72, 168, 720)  # hours the page offers: 24 hours, 3 days, 7 days, 30 days
DEFAULT_WINDOW = 24
MAX_PAGE_SIZE = 100
# A record saved within this many seconds of its creation counts as new, not as updated.
NEW_SECONDS = 60
IS_NEW = f"TIMESTAMPDIFF(SECOND, h.creation, h.modified) <= {NEW_SECONDS}"
# A Version saved this close to the record's modified time belongs to that change.
VERSION_SECONDS = 10
MAX_FIELDS = 3  # field changes named in one row; more show as "and 2 more"
MAX_VALUE = 40  # characters of an old or new value
# The event a field change turns an "updated" row into, per doctype. Status wins over progress.
SHARPER_EVENT = {
	"Helpdesk Request": [("workflow_state", "Ticket status changed")],
	"Task": [("status", "Task status changed"), ("progress", "Progress updated")],
	"Project": [("status", "Project status changed"), ("percent_complete", "Progress updated")],
	"SIM Management": [("status", "SIM status changed")],
	"IT Asset Management": [("current_status", "Asset status changed")],
}
# The record types of the Recent Changes list, in the order of its type picker. No filter shows all of these.
DEFAULT_DOCTYPES = ("Helpdesk Request", "Task", "Request New SIM", "SIM Management", "IT Asset Management")
# Projects show only when asked for, on the Projects & Tasks tab.
DOCTYPES = (*DEFAULT_DOCTYPES, "Project")
UPDATED_EVENTS = (
	"Ticket updated", "Task updated", "SIM updated", "Asset updated", "SIM request updated", "Project updated")
# Only these fields are named for a doctype listed here. A Project also holds contract values, costs and margins,
# which people who may open this page may not be allowed to see.
SHOWN_FIELDS = {
	"Project": ("project_name", "status", "percent_complete", "expected_start_date", "expected_end_date",
		"department", "priority"),
}

SEARCH_COLUMNS = [
	"u.name LIKE @P@", "u.title LIKE @P@", "u.event LIKE @P@", "u.status LIKE @P@", "u.doctype LIKE @P@",
	"EXISTS (SELECT 1 FROM `tabUser` uu WHERE uu.name = u.by_user AND uu.full_name LIKE @P@)",
]


class Changes:
	def __init__(self, ctx, hours=DEFAULT_WINDOW):
		self.tickets = Tickets(ctx)
		self.tasks = Tasks(ctx)
		self.assets = Assets(ctx)
		self.sims = Sims(ctx)
		self.picked = ctx["filters"].get("it_user")
		# IT assets and SIM requests have no company, so they belong to CPC and leave a Non-CPC view.
		self.cpc_only = "1 = 0" if ctx["filters"].company_scope == company.NON_CPC else "1 = 1"
		hours = int(hours) if str(hours).isdigit() and int(hours) in WINDOWS else DEFAULT_WINDOW
		self.params = {
			**self.tasks.params,
			**self.tickets.params,
			**self.assets.params,
			**self.sims.params,
			"since": add_to_date(now_datetime(), hours=-hours),
		}
		if self.picked:
			self.params["owner"] = self.picked

	def rows(self, limit=10, offset=0, search=None, doctype=None):
		"""`doctype` narrows the list to one or more record types from DOCTYPES, such as "Project,Task".
		Anything else shows DEFAULT_DOCTYPES."""
		parts = {
			"Helpdesk Request": self._tickets,
			"Task": self._tasks,
			"Project": self._projects,
			"Request New SIM": self._sim_requests,
			"SIM Management": self._sims,
			"IT Asset Management": self._assets,
		}
		asked = str(doctype or "").split(",")
		wanted = [d for d in DOCTYPES if d in asked] or DEFAULT_DOCTYPES
		union = " UNION ALL ".join(parts[d]() for d in wanted)
		params = dict(self.params)
		where = text_search.clause(search, SEARCH_COLUMNS, params)
		total = frappe.db.sql(f"SELECT COUNT(*) FROM ({union}) u WHERE {where}", params)[0][0]
		rows = frappe.db.sql(
			f"""
			SELECT u.doctype, u.name, u.title, u.event, u.status, u.by_user, u.changed_at
			FROM ({union}) u
			WHERE {where}
			ORDER BY u.changed_at DESC, u.name
			LIMIT %(offset)s, %(limit)s
			""",
			{**params, "limit": min(max(int(limit), 1), MAX_PAGE_SIZE), "offset": max(int(offset), 0)},
			as_dict=True,
		)
		names = full_names({r.by_user for r in rows if r.by_user})
		versions = self._versions(rows)
		for r in rows:
			r["by"] = names.get(r.by_user) or r.by_user
			changed = versions.get((r.doctype, r.name), {}).get(r.changed_at)
			r["change"] = self._describe(r, changed)
			r["changed_at"] = str(r.changed_at)[:19]
		return {"total": total, "rows": rows}

	def _versions(self, rows):
		"""The Version saved with each row's change, as {(doctype, name): {changed_at: data}}."""
		docs = [(r.doctype, r.name) for r in rows if r.event in UPDATED_EVENTS]
		if not docs:
			return {}
		found = frappe.db.sql(
			"""
			SELECT ref_doctype, docname, data, creation FROM `tabVersion`
			WHERE (ref_doctype, docname) IN %(docs)s AND creation >= %(since)s
			ORDER BY creation DESC
			""",
			{"docs": tuple(docs), "since": self.params["since"]},
			as_dict=True,
		)
		out = {}
		for r in rows:
			for v in found:
				if (v.ref_doctype, v.docname) == (r.doctype, r.name) and abs(
					(get_datetime(v.creation) - get_datetime(r.changed_at)).total_seconds()) <= VERSION_SECONDS:
					out.setdefault((r.doctype, r.name), {})[r.changed_at] = frappe.parse_json(v.data or "{}")
					break
		return out

	def _describe(self, row, data):
		"""Text such as "Status: Open -> Closed, Progress: 40 -> 60". Sharpens a plain "updated" event."""
		if not data:
			return None
		fields = [c for c in data.get("changed") or [] if c[0] not in ("modified", "modified_by")]
		shown = SHOWN_FIELDS.get(row.doctype)
		if shown:
			fields = [c for c in fields if c[0] in shown]
		names = {f for f, _old, _new in fields}
		for field, event in SHARPER_EVENT.get(row.doctype, []):
			if field in names and row.event in UPDATED_EVENTS:
				row["event"] = event
				break
		meta = frappe.get_meta(row.doctype)
		parts = [
			f"{_label(meta, f)}: {_short(meta, f, old)} → {_short(meta, f, new)}" for f, old, new in fields[:MAX_FIELDS]
		]
		if len(fields) > MAX_FIELDS:
			parts.append(f"and {len(fields) - MAX_FIELDS} more")
		tables = () if shown else (("added", "added"), ("removed", "removed"), ("row_changed", "changed"))
		for key, word in tables:
			for table, count in _rows_by_table(data.get(key)).items():
				parts.append(f"{_label(meta, table)}: {count} {'row' if count == 1 else 'rows'} {word}")
		return ", ".join(parts) or None

	# A person picked in the filter (or an IT User looking at their own page) sees records assigned to
	# them, and records without an assignee that they created or last changed.
	def _own_sql(self, alias):
		return f" AND (%(owner)s IN ({alias}.owner, {alias}.modified_by))" if self.picked else ""

	def _project_sql(self, alias):
		return f" AND {alias}.project = %(project)s" if "project" in self.params else ""

	def _tickets(self):
		return f"""
			SELECT 'Helpdesk Request' AS doctype, x.name, CONCAT_WS(' - ', x.service_type, x.requester) AS title,
				CASE WHEN {IS_NEW} THEN 'New ticket'
					WHEN x.workflow_state = 'Closed' AND x.closed_on >= %(since)s THEN 'Ticket closed'
					ELSE 'Ticket updated' END AS event,
				x.workflow_state AS status, h.modified_by AS by_user, h.modified AS changed_at
			FROM ({TICKET_BASE}) x
			INNER JOIN `tabHelpdesk Request` h ON h.name = x.name
			WHERE h.modified >= %(since)s AND {self.tickets.scope_sql()}
		"""

	def _tasks(self):
		return f"""
			SELECT 'Task' AS doctype, x.name, x.subject AS title,
				CASE WHEN {IS_NEW} THEN 'New task'
					WHEN x.status = 'Completed' AND x.done_on >= DATE(%(since)s) THEN 'Task completed'
					ELSE 'Task updated' END AS event,
				CONCAT(x.status, ', ', ROUND(IFNULL(x.progress, 0)), '%%') AS status,
				h.modified_by AS by_user, h.modified AS changed_at
			FROM ({TASK_BASE}) x
			INNER JOIN `tabTask` h ON h.name = x.name
			WHERE h.modified >= %(since)s AND {self.tasks.scope_sql()}
		"""

	def _projects(self):
		return f"""
			SELECT 'Project' AS doctype, p.name, p.project_name AS title,
				CASE WHEN {IS_NEW.replace("h.", "p.")} THEN 'New project' ELSE 'Project updated' END AS event,
				CONCAT(p.status, ', ', ROUND(IFNULL(p.percent_complete, 0)), '%%') AS status,
				p.modified_by AS by_user, p.modified AS changed_at
			{self.tasks.project_source()} AND p.modified >= %(since)s
		"""

	def _sim_requests(self):
		return f"""
			SELECT 'Request New SIM' AS doctype, h.name,
				CONCAT_WS(' - ', NULLIF(h.full_name, ''), NULLIF(h.reason_of_purchase, '')) AS title,
				CASE WHEN {IS_NEW} THEN 'New SIM request'
					WHEN h.docstatus = 2 THEN 'SIM request cancelled'
					ELSE 'SIM request updated' END AS event,
				COALESCE(NULLIF(h.workflow_state, ''), CASE h.docstatus WHEN 0 THEN 'Draft'
					WHEN 1 THEN 'Submitted' ELSE 'Cancelled' END) AS status,
				h.modified_by AS by_user, h.modified AS changed_at
			FROM `tabRequest New SIM` h
			WHERE h.modified >= %(since)s AND {self.cpc_only}{self._project_sql("h")}{self._own_sql("h")}
		"""

	def _sims(self):
		return f"""
			SELECT 'SIM Management' AS doctype, t.name,
				CONCAT_WS(' - ', NULLIF(t.service_no, ''), NULLIF(t.sim_provider, '')) AS title,
				CASE WHEN {IS_NEW.replace("h.", "t.")} THEN 'New SIM added' ELSE 'SIM updated' END AS event,
				t.status AS status, t.modified_by AS by_user, t.modified AS changed_at
			FROM `tabSIM Management` t
			WHERE t.modified >= %(since)s{self.sims.filter_sql}{self._own_sql("t")}
		"""

	def _assets(self):
		return f"""
			SELECT 'IT Asset Management' AS doctype, t.name,
				CONCAT_WS(' - ', NULLIF(t.asset_local_code, ''), NULLIF(t.item_name, '')) AS title,
				CASE WHEN {IS_NEW.replace("h.", "t.")} THEN 'New asset added' ELSE 'Asset updated' END AS event,
				t.current_status AS status, t.modified_by AS by_user, t.modified AS changed_at
			FROM `tabIT Asset Management` t
			WHERE t.modified >= %(since)s AND {self.cpc_only}{self.assets.filter_sql}{self._own_sql("t")}
		"""


def _label(meta, field):
	"""The field's label without a unit sign in front, so "% Progress" reads "Progress"."""
	return meta.get_label(field).lstrip("%# ").strip() or field


def _short(meta, field, value):
	"""The value as the form shows it (40% for a percent, dates in the user's format), cut to MAX_VALUE."""
	if value in (None, ""):
		return "empty"
	# Version keeps some values raw (0.0, 2026-12-31) and some already formatted ("40.0%", "31-12-2026"). Format only
	# the raw ones: reading a formatted date again can swap its day and month.
	df = meta.get_field(field)
	numeric = isinstance(value, (int, float)) and df and df.fieldtype in ("Percent", "Float", "Currency", "Int")
	dated = isinstance(value, str) and re.match(r"\d{4}-\d{2}-\d{2}", value) and df and df.fieldtype in ("Date", "Datetime")
	shown = frappe.format_value(value, df) if numeric or dated else value
	text = re.sub(r"\.0+(?=%?$)", "", " ".join(strip_html(str(shown)).split()))
	return text if len(text) <= MAX_VALUE else text[: MAX_VALUE - 1] + "…"


def _rows_by_table(entries):
	"""Count child rows per table field. Version lists them as [table_field, row, ...]."""
	counts = {}
	for entry in entries or []:
		counts[entry[0]] = counts.get(entry[0], 0) + 1
	return counts
