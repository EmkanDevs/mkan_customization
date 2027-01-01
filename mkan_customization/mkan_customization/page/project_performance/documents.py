"""The numbers behind one document tab (Material Requests, Purchase Orders, Purchase Receipts).

One row of the base query is one document line, because the project sits on the line, not on the header.
A document with lines in two projects counts once in each project, and once in the totals of the page.
A tab is a small subclass that says which tables, which date and which sums to use.

Aliases in every query: `d` is the document, `i` is its line.
"""
import frappe
from frappe import _
from frappe.utils import add_days, date_diff, getdate

from mkan_customization.mkan_customization.page.project_performance import scope

NO_PROJECT = "No project"
MAX_ROWS = 100  # one page of the list
MAX_EXPORT_ROWS = 5000  # one Excel file
# The line's project wins. Many lines have none, but their document has one, so fall back to that.
LINE_OR_HEADER_PROJECT = "COALESCE(NULLIF(i.project, ''), NULLIF(d.project, ''))"


class DocumentStats:
	TITLE = ""  # name of the list, for the Excel file. A tab with an Excel file also gives `export_columns()`
	HEADER = ""  # DocType of the document, for example "Purchase Order"
	ITEM = ""  # DocType of its lines
	DATE = "transaction_date"  # the date the period filter works on
	DUE = "schedule_date"  # the "required by" date shown in the list. None if the document has no such date
	PROJECT = "i.project"  # SQL for the project of a line
	REQUESTER = "d.owner"  # SQL for the person the MR Requester filter matches
	JOIN = ""  # extra join, for a tab that reaches the requester through another document
	WHERE = ()  # extra conditions that make the tab what it is
	MEASURES = {}  # name -> SQL sum. Every card, bar, table row and list row carries these
	PARTY = "''"  # SQL for the supplier name the Needs Attention list shows. A request has none
	ROW_COLUMNS = ()  # extra header columns the list shows, for example the supplier
	ROW_EXTRA = {}  # name -> SQL sum or list of a line column, for what the list shows beside the header columns
	SEARCH = ()  # extra conditions the search box looks in

	def __init__(self, filters):
		self.ctx = scope.resolve(filters)
		self.filters = self.ctx["filters"]

	def dashboard(self):
		return {
			"cards": self._cards(self.filters.from_date, self.filters.to_date),
			"previous": self._previous(),
			"statuses": self._statuses(),
			"trend": self._trend(),
			"by_project": self._by_project(),
		}

	def rows(self, status=None, project=None, search=None, limit=10, offset=0):
		"""One page of documents with the numbers of their lines that are in scope."""
		where, params = self._where()
		where += self._drill(params, status, project)
		where = self._searched(where, params, search)
		params.update({"limit": min(max(int(limit), 1), MAX_ROWS), "offset": max(int(offset), 0)})
		return {"total": self._count(where, params), "rows": self._document_rows(where, params, "LIMIT %(offset)s, %(limit)s")}

	def export_words(self):
		"""Words a tab adds to the name of its Excel file, after the period. By default none."""
		return []

	def export_range(self):
		"""The words of the file name that say which dates the file covers. By default the period."""
		return [self.filters.from_date, "to", self.filters.to_date]

	def all_rows(self, status=None, project=None, search=None):
		"""Every document the list holds for these filters, for the Excel file. Refuses a list that is too long."""
		where, params = self._where()
		where += self._drill(params, status, project)
		where = self._searched(where, params, search)
		total = self._count(where, params)
		if total > MAX_EXPORT_ROWS:
			frappe.throw(_("{0} documents match. An Excel file holds at most {1}. Choose a shorter period or a status.").format(total, MAX_EXPORT_ROWS))
		return self._document_rows(where, params, "")

	# ---- what the Needs Attention tab asks of a tab. `condition` and `since` are fixed SQL of this package, never user input.

	def summary(self):
		"""The cards of the period and of the period before it, without the charts."""
		return {"cards": self._cards(self.filters.from_date, self.filters.to_date), "previous": self._previous()}

	def waiting_totals(self, condition, measure):
		"""How many documents match `condition` now, whatever their date, and what they are worth."""
		where, params = self._where(period=False)
		return frappe.db.sql(
			f"""SELECT COUNT(DISTINCT d.name) AS docs, COALESCE({self.MEASURES[measure]}, 0) AS amount
			{self._from()} WHERE {where} AND ({condition})""",
			params,
			as_dict=True,
		)[0]

	def waiting_select(self, kind, condition, since, measure, search=None, progress=False):
		"""(sql, params) of one SELECT with the fixed columns of the Needs Attention list.

		`since` may look at the lines (a line's required date), so it is aggregated: the earliest one wins.
		`progress` adds the share received of the lines the condition keeps, for the kinds that are about delivery."""
		where, params = self._where(period=False)
		where = self._searched(f"{where} AND ({condition})", params, search)
		sql = f"""
			SELECT '{kind}' AS kind, '{self.HEADER}' AS doctype, d.name, {self.PARTY} AS party,
				MIN({self.REQUESTER}) AS person,
				GROUP_CONCAT(DISTINCT NULLIF({self.PROJECT}, '') ORDER BY {self.PROJECT} SEPARATOR ', ') AS project,
				MIN({since}) AS since, COALESCE({self.MEASURES[measure]}, 0) AS amount,
				{self._received_pct() if progress else "NULL"} AS received_pct
			{self._from()} WHERE {where}
			GROUP BY d.name, {self.PARTY}"""
		return sql, params

	def _received_pct(self):
		"""Received over ordered (or requested), in whole percent, from the sums of the tab. Not capped, as on the request list."""
		return f"ROUND({self.MEASURES['received']} / NULLIF({self.MEASURES['qty']}, 0) * 100)"

	def grouped(self, expr, measure, order="amount DESC", limit=None):
		"""One measure of the submitted documents of the period, per value of `expr` (a supplier, a month)."""
		where, params = self._where()
		rows = frappe.db.sql(
			f"""SELECT {expr} AS label, COALESCE({self.MEASURES[measure]}, 0) AS amount
			{self._from()} WHERE {where} AND d.docstatus = 1
			GROUP BY label ORDER BY {order} {f"LIMIT {int(limit)}" if limit else ""}""",
			params,
			as_dict=True,
		)
		return [{"label": r.label, "amount": float(r.amount)} for r in rows]

	def project_counts(self):
		"""Documents of the period per project code, without the lines that have no project."""
		where, params = self._where()
		return dict(frappe.db.sql(
			f"""SELECT {self.PROJECT} AS code, COUNT(DISTINCT d.name) {self._from()}
			WHERE {where} AND IFNULL({self.PROJECT}, '') != '' GROUP BY code""",
			params,
		))

	# ---- the parts of the dashboard

	def _cards(self, from_date, to_date):
		where, params = self._where(from_date, to_date)
		row = frappe.db.sql(
			f"""
			SELECT {self._totals()}, COUNT(*) AS line_count, COALESCE(SUM(IFNULL(i.rate, 0) = 0), 0) AS lines_without_rate
			{self._from()} WHERE {where}
			""",
			params,
			as_dict=True,
		)[0]
		return {key: float(value) if key != "docs" else int(value) for key, value in row.items()}

	def _previous(self):
		"""The same number of days straight before the chosen period. The arrows on the cards compare with it."""
		span = date_diff(self.filters.to_date, self.filters.from_date) + 1
		to_date = add_days(self.filters.from_date, -1)
		from_date = add_days(to_date, -(span - 1))
		return {"from_date": str(from_date), "to_date": str(to_date), **self._cards(from_date, to_date)}

	def _statuses(self):
		where, params = self._where()
		return frappe.db.sql(
			f"""
			SELECT COALESCE(NULLIF(d.status, ''), 'Draft') AS label, {self._totals()}
			{self._from()} WHERE {where}
			GROUP BY label ORDER BY docs DESC, label
			""",
			params,
			as_dict=True,
		)

	def _trend(self):
		"""One value per day for the documents and every measure. Quiet days are zero."""
		where, params = self._where()
		found = {
			str(r.day): r
			for r in frappe.db.sql(
				f"""SELECT d.{self.DATE} AS day, {self._totals()} {self._from()} WHERE {where} GROUP BY d.{self.DATE}""",
				params,
				as_dict=True,
			)
		}
		days = self._days()
		pick = lambda key: [round(float(found[d][key]), 2) if d in found else 0 for d in days]
		return {"dates": days, **{key: pick(key) for key in ("docs", *self.MEASURES)}}

	def _by_project(self):
		where, params = self._where()
		rows = frappe.db.sql(
			f"""
			SELECT COALESCE(NULLIF({self.PROJECT}, ''), '{NO_PROJECT}') AS `key`, {self._totals()}
			{self._from()} WHERE {where}
			GROUP BY `key` ORDER BY docs DESC, `key`
			""",
			params,
			as_dict=True,
		)
		names = self._project_names(r.key for r in rows)
		return [{**r, "label": names.get(r.key, r.key)} for r in rows]

	# ---- the query pieces

	def _count(self, where, params):
		return frappe.db.sql(f"SELECT COUNT(DISTINCT d.name) {self._from()} WHERE {where}", params)[0][0]

	def _document_rows(self, where, params, page):
		"""One row per document, newest first. `page` is a LIMIT clause, or empty for every row."""
		columns = ["d.name", f"d.{self.DATE}", "d.status", *([f"d.{self.DUE}"] if self.DUE else []), *self.ROW_COLUMNS]
		extra = "".join(f"{c}, " for c in self.ROW_COLUMNS) + "".join(f"{sql} AS {name}, " for name, sql in self.ROW_EXTRA.items())
		due = f"d.{self.DUE}" if self.DUE else "NULL"
		rows = frappe.db.sql(
			f"""
			SELECT d.name, d.{self.DATE} AS posting_date, d.status, {due} AS required_by,
				{extra}
				MIN({self.REQUESTER}) AS person,
				GROUP_CONCAT(DISTINCT NULLIF({self.PROJECT}, '') ORDER BY {self.PROJECT} SEPARATOR ', ') AS project,
				{self._totals()}
			{self._from()}
			WHERE {where}
			GROUP BY {", ".join(columns)}
			ORDER BY d.{self.DATE} DESC, d.name DESC
			{page}
			""",
			params,
			as_dict=True,
		)
		self._show_names(rows)
		self._extend(rows)
		return rows

	def _from(self):
		return f"""
			FROM `tab{self.HEADER}` d
			INNER JOIN `tab{self.ITEM}` i ON i.parent = d.name
			{self.JOIN}
		"""

	def _totals(self):
		sums = ", ".join(f"COALESCE({sql}, 0) AS {name}" for name, sql in self.MEASURES.items())
		return f"COUNT(DISTINCT d.name) AS docs, {sums}"

	def _where(self, from_date=None, to_date=None, period=True):
		"""The WHERE of every query (without the word) and its parameters. Project access is applied here.
		`period=False` drops the date range, for what is waiting now whatever its date."""
		f = self.filters
		params = {"from_date": from_date or f.from_date, "to_date": to_date or f.to_date} if period else {}
		where = [*self.WHERE, "d.docstatus < 2"]
		if period:
			where.append(f"d.{self.DATE} BETWEEN %(from_date)s AND %(to_date)s")
		if f.requester:
			where.append(f"{self.REQUESTER} = %(requester)s")
			params["requester"] = f.requester
		where.extend(self._item_clauses(params))
		projects = scope.effective_projects(self.ctx)
		if projects is not None:
			where.append(f"{self.PROJECT} IN %(projects)s" if projects else "1 = 0")
			params["projects"] = tuple(projects)
		return " AND ".join(where), params

	def _item_clauses(self, params):
		"""The Item and Item Group filters. They work on the line, so every number counts only the lines of that item or group."""
		f, clauses = self.filters, []
		if f.item_code:
			clauses.append("i.item_code = %(item_code)s")
			params["item_code"] = f.item_code
		if f.item_groups:
			# The group of the Item itself, not the copy on the line: 223 request lines hold an old group.
			clauses.append("i.item_code IN (SELECT it.name FROM `tabItem` it WHERE it.item_group IN %(item_groups)s)")
			params["item_groups"] = tuple(f.item_groups)
		return clauses

	def _searched(self, where, params, search):
		"""`where` narrowed to the documents the search box finds. One matching line finds its document, and the
		document's other lines still count in its numbers."""
		text = (search or "").strip()
		if not text:
			return where
		params["like"] = f"%{text}%"
		matches = " OR ".join(self._search_terms())
		return f"{where} AND d.name IN (SELECT d.name {self._from()} WHERE {where} AND ({matches}))"

	def _drill(self, params, status, project):
		"""Extra conditions from a click on a status or a project. They only narrow."""
		extra = ""
		if status:
			extra += " AND COALESCE(NULLIF(d.status, ''), 'Draft') = %(status)s"
			params["status"] = status
		if project == NO_PROJECT:
			extra += f" AND IFNULL({self.PROJECT}, '') = ''"
		elif project:
			extra += f" AND {self.PROJECT} = %(project)s"
			params["project"] = project
		return extra

	def _search_terms(self):
		return [
			"d.name LIKE %(like)s",
			f"{self.REQUESTER} LIKE %(like)s",
			f"EXISTS (SELECT 1 FROM `tabUser` u WHERE u.name = {self.REQUESTER} AND u.full_name LIKE %(like)s)",
			f"EXISTS (SELECT 1 FROM `tabProject` p WHERE p.name = {self.PROJECT} AND p.project_name LIKE %(like)s)",
			f"""EXISTS (SELECT 1 FROM `tab{self.ITEM}` x WHERE x.parent = d.name
				AND (x.item_name LIKE %(like)s OR x.item_code LIKE %(like)s))""",
			*self.SEARCH,
		]

	def _days(self):
		first, last = getdate(self.filters.from_date), getdate(self.filters.to_date)
		return [str(add_days(first, n)) for n in range(date_diff(last, first) + 1)]

	# ---- names for display

	def _show_names(self, rows):
		"""Replace the project codes and the user id with the names people read."""
		projects = self._project_names(c for r in rows for c in (r.project or "").split(", "))
		people = self._full_names({r.person for r in rows if r.person})
		for r in rows:
			r.project_name = ", ".join(projects.get(c, c) for c in (r.project or "").split(", ") if c)
			r.requester = people.get(r.person, r.person)
			r.posting_date, r.required_by = str(r.posting_date), str(r.required_by or "") or None
			for key in self.MEASURES:
				r[key] = float(r[key])

	def _extend(self, rows):
		"""A tab adds here what only it knows to one page of rows. By default nothing."""

	@staticmethod
	def _project_names(codes):
		codes = {c for c in codes if c and c != NO_PROJECT}
		if not codes:
			return {}
		found = frappe.get_all("Project", filters={"name": ["in", list(codes)]}, fields=["name", "project_name"])
		return {r.name: (r.project_name or "").strip() or r.name for r in found}

	@staticmethod
	def _full_names(users):
		if not users:
			return {}
		found = {r.name.lower(): r for r in frappe.get_all("User", filters={"name": ["in", list(users)]}, fields=["name", "full_name"])}
		# Keyed by the spelling asked for: old documents hold some user ids in another letter case.
		return {u: " ".join((found[u.lower()].full_name or "").split()) or found[u.lower()].name for u in users if u.lower() in found}
