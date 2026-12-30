"""Move every document dated FROM_DATE onwards from PROJ-0001 to PROJ-0043.

Covers every Link field to Project, in main and child tables, standard and custom, and
the project on the GL, Payment Ledger and Stock Ledger rows.

The ledgers are updated directly and not reposted: on live, Repost Item Valuation changed
old stock values, and it commits as it runs, so it cannot be undone. Only the project
changes here, never an amount, so the accounts freeze date does not matter either.

All or nothing: everything is one transaction. If a check fails, the migrate stops and
nothing is saved. Safe to run again: only what is still on the old project is picked up.
"""

import csv
import io

import frappe
from erpnext.projects.doctype.project.project import update_costing_and_billing
from frappe.utils import flt, now_datetime

OLD_PROJECT = "PROJ-0001"
NEW_PROJECT = "PROJ-0043"
FROM_DATE = "2026-01-01"

# First one the document has decides if it is in the period. Otherwise its creation date.
DATE_FIELDS = ("posting_date", "transaction_date", "date", "from_date", "start_date")

# ledger: amount fields that must not change
LEDGERS = {
	"GL Entry": ("debit", "credit"),
	"Payment Ledger Entry": ("amount",),
	"Stock Ledger Entry": ("actual_qty", "stock_value_difference"),
}


def execute():
	check_projects()
	before = ledger_totals()

	rows = find_document_rows() + find_ledger_rows()
	print("Old values saved in", save_list(rows))
	for doctype, name, fieldname, *_ in rows:
		move_row(doctype, name, fieldname)

	check_result(before)
	for project in (OLD_PROJECT, NEW_PROJECT):
		update_costing_and_billing(project)
	print_summary(rows)


def check_projects():
	old, new = (frappe.db.get_value("Project", project, "company") for project in (OLD_PROJECT, NEW_PROJECT))
	if not old or old != new:
		frappe.throw(f"{OLD_PROJECT} and {NEW_PROJECT} must both exist in the same company")


def find_document_rows():
	"""Return (doctype, name, fieldname, document type, document) for each value to change."""
	rows = []
	for doctype, fieldname in all_project_fields():
		if frappe.get_meta(doctype).istable:
			rows += find_child_rows(doctype, fieldname)
		else:
			rows += find_documents(doctype, fieldname)
	return rows


def find_documents(doctype, fieldname):
	names = frappe.db.sql_list(
		f"select d.name from `tab{doctype}` d where d.`{fieldname}` = %s and {document_date(doctype)} >= %s",
		(OLD_PROJECT, FROM_DATE),
	)
	return [(doctype, name, fieldname, doctype, name) for name in names]


def find_child_rows(child_doctype, fieldname):
	"""A child row has no date of its own, it follows its parent document."""
	rows = []
	parent_types = frappe.db.sql_list(
		f"select distinct parenttype from `tab{child_doctype}` where `{fieldname}` = %s", OLD_PROJECT
	)
	for parent_type in parent_types:
		if parent_type == "Project" or not parent_type or not frappe.db.table_exists(parent_type):
			continue
		found = frappe.db.sql(
			f"""select c.name, c.parent from `tab{child_doctype}` c
			join `tab{parent_type}` d on d.name = c.parent
			where c.parenttype = %s and c.`{fieldname}` = %s and {document_date(parent_type)} >= %s""",
			(parent_type, OLD_PROJECT, FROM_DATE),
		)
		rows += [(child_doctype, name, fieldname, parent_type, parent) for name, parent in found]
	return rows


def find_ledger_rows():
	"""Cancelled rows move too, so a voucher and its reversal stay on the same project."""
	rows = []
	for ledger in LEDGERS:
		entries = frappe.get_all(
			ledger,
			filters={"project": OLD_PROJECT, "posting_date": [">=", FROM_DATE]},
			fields=["name", "voucher_type", "voucher_no"],
		)
		rows += [(ledger, entry.name, "project", entry.voucher_type, entry.voucher_no) for entry in entries]
	return rows


def move_row(doctype, name, fieldname):
	"""Direct update, because submitted documents and ledger rows cannot be saved."""
	values = {fieldname: NEW_PROJECT, **copied_project_values(doctype, fieldname)}
	frappe.db.set_value(doctype, name, values, update_modified=False)


def check_result(before):
	left = find_document_rows() + find_ledger_rows()
	if left:
		frappe.throw(f"{len(left)} records are still on {OLD_PROJECT}, such as {left[0]}")
	after = ledger_totals()
	if after != before:
		frappe.throw(f"Ledger totals changed from {before} to {after}")


def ledger_totals():
	"""Row count and amounts of both projects together. The move must not change these."""
	totals = {}
	for ledger, fields in LEDGERS.items():
		sums = ", ".join(f"sum(`{field}`)" for field in fields)
		row = frappe.db.sql(
			f"select count(*), {sums} from `tab{ledger}` where project in %s", ((OLD_PROJECT, NEW_PROJECT),)
		)[0]
		totals[ledger] = [flt(value, 2) for value in row]
	return totals


def print_summary(rows):
	counts = {}
	for doctype, *_ in rows:
		counts[doctype] = counts.get(doctype, 0) + 1
	for doctype, count in sorted(counts.items()):
		print(f"{doctype}: {count}")
	print(f"Moved {len(rows)} values from {OLD_PROJECT} to {NEW_PROJECT}. Ledger totals unchanged.")


def save_list(rows):
	"""Attach the old values to the new project, so they can be downloaded from Desk."""
	content = io.StringIO()
	writer = csv.writer(content)
	writer.writerow(["document_type", "document", "row_doctype", "row_name", "fieldname", "old_value"])
	for doctype, name, fieldname, document_type, document in rows:
		writer.writerow([document_type, document, doctype, name, fieldname, OLD_PROJECT])
	file = frappe.get_doc(
		doctype="File",
		file_name=f"project_move_{now_datetime():%Y%m%d_%H%M%S}.csv",
		attached_to_doctype="Project",
		attached_to_name=NEW_PROJECT,
		is_private=1,
		content=content.getvalue(),
	).insert(ignore_permissions=True)
	return file.file_url


def all_project_fields():
	filters = {"fieldtype": "Link", "options": "Project"}
	fields = set(frappe.get_all("DocField", filters, ["parent", "fieldname"], as_list=True))
	fields |= set(frappe.get_all("Custom Field", filters, ["dt", "fieldname"], as_list=True))
	return sorted((doctype, field) for doctype, field in fields if has_records(doctype, field))


def has_records(doctype, fieldname):
	# Ledgers are found by their own posting date. The project's own record stays as it is.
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
