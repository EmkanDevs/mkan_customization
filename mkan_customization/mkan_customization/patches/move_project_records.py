"""Move every document dated FROM_DATE onwards from PROJ-0001 to PROJ-0043.

Covers every Link field to Project, in main and child tables, standard and custom.
  No ledger rows (Material Request, Purchase Order, Task, drafts): project update only.
  With ledger rows: project update, then Repost Item Valuation for the stock ledger,
  then Repost Accounting Ledger for GL Entry and Payment Ledger Entry.

A document that cannot be reposted is left as it was and listed at the end. The run stops
if a stock repost changes the company's stock value. Safe to run again: only what is
still on the old project is picked up.

Runs from patches.txt, because Frappe Cloud has no SSH. Take a backup first. Migrate marks
it as done even when some documents failed, so check the Error Log "Project move" after it.
To run it again, add a comment such as `#2` after its line in patches.txt.
"""

import csv
import io
from collections import defaultdict

import frappe
from erpnext.accounts.doctype.repost_accounting_ledger import repost_accounting_ledger
from erpnext.projects.doctype.project.project import update_costing_and_billing
from erpnext.stock import get_warehouse_account_map
from erpnext.stock.doctype.repost_item_valuation.repost_item_valuation import (
	repost as repost_valuation,
)
from frappe.utils import flt, now_datetime

OLD_PROJECT = "PROJ-0001"
NEW_PROJECT = "PROJ-0043"
FROM_DATE = "2026-01-01"

# First one the document has decides if it is in the period. Otherwise its creation date.
DATE_FIELDS = ("posting_date", "transaction_date", "date", "from_date", "start_date")

# ledger: (field that marks a dead row, amount fields that must not change)
LEDGERS = {
	"GL Entry": ("is_cancelled", ("debit", "credit")),
	"Payment Ledger Entry": ("delinked", ("amount",)),
	"Stock Ledger Entry": ("is_cancelled", ("actual_qty", "stock_value_difference")),
}
# Repost Accounting Ledger handles these, plus `repost_allowed_doctypes` in hooks.py.
REPOSTABLE = ("Purchase Invoice", "Sales Invoice", "Purchase Receipt", "Payment Entry", "Journal Entry")
TOLERANCE = 0.05


class StockValueChanged(frappe.ValidationError):
	pass


def execute():
	ProjectMove().run()


class ProjectMove:
	def __init__(self):
		self.moved = 0
		self.failed = []

	def run(self):
		check_projects()
		documents = ProjectRecords().find()
		print("Old values saved in", save_list(documents))

		vouchers = [d for d in documents.values() if d.has_ledger()]
		allow_accounting_repost({v.doctype for v in vouchers if v.doctype in repostable_types()})
		frappe.db.commit()  # nosemgrep: each document is saved on its own

		before = company_totals()
		try:
			for document in documents.values():
				if document not in vouchers:
					self.move(document)
			for voucher in sorted(vouchers, key=lambda v: v.posting_order()):
				self.move(voucher)
		finally:
			self.finish(before)

	def move(self, document):
		try:
			document.move()
			frappe.db.commit()  # nosemgrep: a later failure must not undo this document
			self.moved += 1
		except StockValueChanged:
			raise
		except Exception as error:
			frappe.db.rollback()
			self.failed.append((document.doctype, document.name, str(error)))

	def finish(self, before):
		frappe.db.rollback()  # drop a half-moved document if the run was interrupted
		for project in (OLD_PROJECT, NEW_PROJECT):
			update_costing_and_billing(project)
		frappe.db.commit()  # nosemgrep

		after = company_totals()
		print(f"Moved {self.moved} documents, failed {len(self.failed)}")
		print("Company totals unchanged" if after == before else f"TOTALS CHANGED\n{before}\n{after}")
		failures = [f"FAILED {doctype} {name}: {error}" for doctype, name, error in self.failed]
		print("\n".join(failures))
		if failures or after != before:
			totals = f"Totals before: {before}\nTotals after: {after}"
			frappe.log_error(title="Project move", message="\n".join([*failures, totals]))
			frappe.db.commit()  # nosemgrep: keep the log if the run is stopping on an error


class ProjectRecords:
	"""Finds every row on the old project and groups the rows by document."""

	def __init__(self):
		self.documents = {}

	def find(self):
		for doctype, fieldname in all_project_fields():
			if frappe.get_meta(doctype).istable:
				self.find_child_rows(doctype, fieldname)
			else:
				self.find_documents(doctype, fieldname)
		self.find_unfinished_vouchers()
		return self.documents

	def find_documents(self, doctype, fieldname):
		date = document_date(doctype)
		for (name,) in frappe.db.sql(
			f"select d.name from `tab{doctype}` d where d.`{fieldname}` = %s and {date} >= %s",
			(OLD_PROJECT, FROM_DATE),
		):
			self.document(doctype, name).rows.append((doctype, name, fieldname))

	def find_child_rows(self, child_doctype, fieldname):
		parent_types = frappe.db.sql_list(
			f"select distinct parenttype from `tab{child_doctype}` where `{fieldname}` = %s", OLD_PROJECT
		)
		for parent_type in parent_types:
			if parent_type == "Project" or not parent_type or not frappe.db.table_exists(parent_type):
				continue
			date = document_date(parent_type)
			for name, parent in frappe.db.sql(
				f"""select c.name, c.parent from `tab{child_doctype}` c
				join `tab{parent_type}` d on d.name = c.parent
				where c.parenttype = %s and c.`{fieldname}` = %s and {date} >= %s""",
				(parent_type, OLD_PROJECT, FROM_DATE),
			):
				self.document(parent_type, parent).rows.append((child_doctype, name, fieldname))

	def find_unfinished_vouchers(self):
		"""Vouchers whose ledger is still on the old project, such as after an interrupted run."""
		for ledger, (dead_flag, _) in LEDGERS.items():
			for voucher in frappe.get_all(
				ledger,
				filters={"project": OLD_PROJECT, "posting_date": [">=", FROM_DATE], dead_flag: 0},
				fields=["voucher_type", "voucher_no"],
				distinct=True,
			):
				self.document(voucher.voucher_type, voucher.voucher_no)

	def document(self, doctype, name):
		return self.documents.setdefault((doctype, name), ProjectDocument(doctype, name))


class ProjectDocument:
	def __init__(self, doctype, name):
		self.doctype = doctype
		self.name = name
		self.rows = []

	def move(self):
		if not self.has_ledger():
			self.update_project()
			return

		self.check_can_repost()
		before = self.totals()
		self.update_project()
		# Stock first: GL Entry takes its project from the Stock Ledger Entry.
		if self.active_rows("Stock Ledger Entry"):
			self.repost_stock()
		self.repost_accounts()
		self.check_result(before)

	def update_project(self):
		for doctype, name, fieldname in self.rows:
			values = {fieldname: NEW_PROJECT, **copied_project_values(doctype, fieldname)}
			frappe.db.set_value(doctype, name, values)
		frappe.clear_document_cache(self.doctype, self.name)

	def check_can_repost(self):
		"""Fail before anything is changed: missing masters, serial items, different amounts."""
		if self.doctype not in repostable_types():
			frappe.throw(f"{self.doctype} is not supported by Repost Accounting Ledger")
		self.accounting_repost().validate()
		if self.active_rows("Stock Ledger Entry"):
			self.check_warehouses()
			self.stock_repost().validate()

		current, rebuilt = self.current_gl(), self.rebuilt_gl()
		for account in set(current) | set(rebuilt):
			if abs(current[account] - rebuilt[account]) > TOLERANCE:
				frappe.throw(f"Repost would change {account} from {current[account]} to {rebuilt[account]}")

	def check_warehouses(self):
		"""Repost Item Valuation saves as it runs, so a missing warehouse would leave a half-moved document."""
		filters = self.ledger_filters("Stock Ledger Entry")
		for warehouse in frappe.get_all("Stock Ledger Entry", filters=filters, pluck="warehouse", distinct=True):
			if not frappe.db.exists("Warehouse", warehouse):
				frappe.throw(f"Warehouse {warehouse} does not exist")

	def current_gl(self):
		rows = frappe.get_all("GL Entry", self.ledger_filters("GL Entry"), ["account", "debit", "credit"])
		return net_by_account(rows)

	def rebuilt_gl(self):
		doc = frappe.get_doc(self.doctype, self.name)
		if self.doctype in ("Payment Entry", "Journal Entry"):
			return net_by_account(doc.build_gl_map())
		if self.doctype in ("Purchase Receipt", "Stock Entry"):
			return net_by_account(doc.get_gl_entries(get_warehouse_account_map(doc.company)))
		return net_by_account(doc.get_gl_entries())

	def repost_stock(self):
		stock_value = company_stock_value()
		repost = self.stock_repost().insert()
		repost.submit()
		# Run now instead of waiting for the hourly job. ERPNext commits inside this call.
		repost_valuation(repost)
		stop_unless_completed(repost)
		if abs(company_stock_value() - stock_value) > TOLERANCE:
			raise StockValueChanged(f"{self.doctype} {self.name}: stock repost changed the company stock value")

	def repost_accounts(self):
		repost = self.accounting_repost().insert()
		repost.submit()
		# Before ERPNext 15.119, submit itself reposts, and raises if it fails.
		if hasattr(repost_accounting_ledger, "repost"):
			# Run now, so it can be checked here. The queued job then finds nothing left to do.
			repost_accounting_ledger.repost(repost.name, commit=False)
			stop_unless_completed(repost)

	def stock_repost(self):
		date, time = self.posting_order()[:2]
		return frappe.get_doc(
			doctype="Repost Item Valuation",
			based_on="Transaction",
			voucher_type=self.doctype,
			voucher_no=self.name,
			posting_date=date,
			posting_time=time,
			recreate_stock_ledgers=1,  # without this the stock ledger keeps the old project
		)

	def accounting_repost(self):
		return frappe.get_doc(
			doctype="Repost Accounting Ledger",
			company=frappe.db.get_value(self.doctype, self.name, "company"),
			delete_cancelled_entries=0,  # keep the old rows as cancelled history
			vouchers=[{"voucher_type": self.doctype, "voucher_no": self.name}],
		)

	def check_result(self, before):
		left = [ledger for ledger in LEDGERS if self.active_rows(ledger, {"project": OLD_PROJECT})]
		if left:
			frappe.throw(f"Still on {OLD_PROJECT} in {', '.join(left)}")
		after = self.totals()
		if after != before:
			frappe.throw(f"Totals changed from {before} to {after}")

	def posting_order(self):
		has_field = frappe.get_meta(self.doctype).has_field
		date, time = (
			frappe.db.get_value(self.doctype, self.name, field) if has_field(field) else None
			for field in ("posting_date", "posting_time")
		)
		return str(date or ""), str(time or "00:00:00").zfill(8), self.name

	def has_ledger(self):
		return any(self.active_rows(ledger) for ledger in LEDGERS)

	def active_rows(self, ledger, filters=None):
		return frappe.db.count(ledger, {**self.ledger_filters(ledger), **(filters or {})})

	def totals(self):
		totals = {}
		for ledger, (_, fields) in LEDGERS.items():
			rows = frappe.get_all(ledger, filters=self.ledger_filters(ledger), fields=list(fields))
			totals[ledger] = [flt(sum(flt(row[field]) for row in rows), 2) for field in fields]
		if frappe.get_meta(self.doctype).has_field("outstanding_amount"):
			totals["outstanding"] = frappe.db.get_value(self.doctype, self.name, "outstanding_amount")
		return totals

	def ledger_filters(self, ledger):
		return {"voucher_type": self.doctype, "voucher_no": self.name, LEDGERS[ledger][0]: 0}


def check_projects():
	old, new = (frappe.db.get_value("Project", project, "company") for project in (OLD_PROJECT, NEW_PROJECT))
	if not old or old != new:
		frappe.throw(f"{OLD_PROJECT} and {NEW_PROJECT} must both exist in the same company")


def save_list(documents):
	"""Attach the old values to the new project, so they can be downloaded from Desk."""
	content = io.StringIO()
	writer = csv.writer(content)
	writer.writerow(["document_type", "document", "row_doctype", "row_name", "fieldname", "old_value"])
	for document in documents.values():
		for row in document.rows:
			writer.writerow([document.doctype, document.name, *row, OLD_PROJECT])
	file = frappe.get_doc(
		doctype="File",
		file_name=f"project_move_{now_datetime():%Y%m%d_%H%M%S}.csv",
		attached_to_doctype="Project",
		attached_to_name=NEW_PROJECT,
		is_private=1,
		content=content.getvalue(),
	).insert(ignore_permissions=True)
	return file.file_url


def allow_accounting_repost(voucher_types):
	settings = frappe.get_doc("Repost Accounting Ledger Settings")
	allowed = {row.document_type for row in settings.allowed_types if row.allowed}
	missing = sorted(voucher_types - allowed)
	if missing:
		for voucher_type in missing:
			settings.append("allowed_types", {"document_type": voucher_type, "allowed": 1})
		settings.save()


def stop_unless_completed(repost):
	doc = frappe.get_doc(repost.doctype, repost.name)
	if doc.status != "Completed":
		errors = [doc.error_log, *(row.traceback for row in doc.get("vouchers") or [])]
		frappe.throw(f"{doc.doctype} is {doc.status}: " + "\n".join(error for error in errors if error))


def all_project_fields():
	filters = {"fieldtype": "Link", "options": "Project"}
	fields = set(frappe.get_all("DocField", filters, ["parent", "fieldname"], as_list=True))
	fields |= set(frappe.get_all("Custom Field", filters, ["dt", "fieldname"], as_list=True))
	return sorted((doctype, field) for doctype, field in fields if has_records(doctype, field))


def has_records(doctype, fieldname):
	# Ledgers are rebuilt by the reposts. The project's own record stays as it is.
	if doctype == "Project" or doctype in LEDGERS:
		return False
	info = frappe.db.get_value("DocType", doctype, ["issingle", "is_virtual"], as_dict=True)
	if not info or info.issingle or info.is_virtual:
		return False
	return frappe.db.table_exists(doctype) and frappe.db.has_column(doctype, fieldname)


def copied_project_values(doctype, link_field):
	"""Project names copied onto the document. Cost center and other links are left alone."""
	values = {}
	for field in frappe.get_meta(doctype).fields:
		link, _, source = (field.fetch_from or "").partition(".")
		if link == link_field and field.fieldtype == "Data" and frappe.db.has_column(doctype, field.fieldname):
			value = frappe.get_cached_value("Project", NEW_PROJECT, source)
			if value:
				values[field.fieldname] = value
	return values


def document_date(doctype):
	meta = frappe.get_meta(doctype)
	for fieldname in DATE_FIELDS:
		field = meta.get_field(fieldname)
		if field and field.fieldtype in ("Date", "Datetime") and frappe.db.has_column(doctype, fieldname):
			return f"coalesce(d.`{fieldname}`, d.creation)"
	return "d.creation"


def repostable_types():
	return {*REPOSTABLE, *frappe.get_hooks("repost_allowed_doctypes")}


def net_by_account(rows):
	net = defaultdict(float)
	for row in rows:
		net[row.get("account")] += flt(row.get("debit")) - flt(row.get("credit"))
	return net


def company_stock_value():
	return flt(frappe.db.sql("select sum(stock_value_difference) from `tabStock Ledger Entry` where is_cancelled = 0")[0][0], 2)


def company_totals():
	return {
		ledger: [
			flt(value, 2)
			for value in frappe.db.sql(
				f"select {', '.join(f'sum(`{field}`)' for field in fields)} from `tab{ledger}` where `{dead_flag}` = 0"
			)[0]
		]
		for ledger, (dead_flag, fields) in LEDGERS.items()
	}
