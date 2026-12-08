import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.utils import cstr, flt

import erpnext.accounts.report.asset_depreciation_ledger.asset_depreciation_ledger as core_report

_orig_execute = None


def apply_monkey_patches():
	"""Wrap core Asset Depreciation Ledger to add Project columns and remove N+1 queries."""
	global _orig_execute
	if getattr(core_report, "_project_columns_patched", False):
		return

	_orig_execute = core_report.execute
	core_report.get_data = get_data_optimized
	core_report.execute = execute_with_project_columns
	core_report._project_columns_patched = True


def execute_with_project_columns(filters=None):
	"""Run optimized report and insert Project Code and Project Name after Asset Name."""
	columns, data = _orig_execute(filters)
	columns = _insert_project_columns(columns)

	if not data:
		return columns, data

	je_projects = _get_je_project_map([row.get("depreciation_entry") for row in data])
	for row in data:
		project_code, project_name = je_projects.get(row.get("depreciation_entry"), ("", ""))
		row["project_code"] = project_code
		row["project_name"] = project_name

	return columns, data


def get_data_optimized(filters):
	"""Same logic as core get_data, batching Depreciation Schedule lookups to avoid N+1 queries."""
	data = []
	depreciation_accounts = frappe.db.sql_list(
		"""select name from tabAccount
		where ifnull(account_type, '') = 'Depreciation'"""
	)

	filters_data = [
		["company", "=", filters.get("company")],
		["posting_date", ">=", filters.get("from_date")],
		["posting_date", "<=", filters.get("to_date")],
		["against_voucher_type", "=", "Asset"],
		["account", "in", depreciation_accounts],
		["is_cancelled", "=", 0],
	]

	if filters.get("asset"):
		filters_data.append(["against_voucher", "=", filters.get("asset")])

	if filters.get("asset_category"):
		assets = frappe.db.sql_list(
			"""select name from tabAsset
			where asset_category = %s and docstatus=1""",
			filters.get("asset_category"),
		)
		filters_data.append(["against_voucher", "in", assets])

	finance_book = _resolve_finance_book(filters)
	if finance_book:
		or_filters_data = [["finance_book", "in", ["", finance_book]], ["finance_book", "is", "not set"]]
	else:
		or_filters_data = [["finance_book", "in", [""]], ["finance_book", "is", "not set"]]

	gl_entries = frappe.get_all(
		"GL Entry",
		filters=filters_data,
		or_filters=or_filters_data,
		fields=["against_voucher", "debit_in_account_currency as debit", "voucher_no", "posting_date"],
		order_by="against_voucher, posting_date",
	)

	if not gl_entries:
		return data

	unique_assets = list({d.against_voucher for d in gl_entries if d.against_voucher})
	unique_dates = list({d.posting_date for d in gl_entries if d.posting_date})

	assets_details = core_report.get_assets_details(unique_assets)
	schedule_accumulated = _get_schedule_accumulated_map(unique_assets, unique_dates)

	for d in gl_entries:
		asset_data = assets_details.get(d.against_voucher)
		if not asset_data:
			continue

		if not asset_data.get("accumulated_depreciation_amount"):
			asset_data.accumulated_depreciation_amount = schedule_accumulated.get(
				(d.against_voucher, d.posting_date), 0
			)
		else:
			asset_data.accumulated_depreciation_amount += d.debit

		asset_data.opening_accumulated_depreciation = asset_data.accumulated_depreciation_amount - d.debit

		row = frappe._dict(asset_data)
		row.update(
			{
				"depreciation_amount": d.debit,
				"depreciation_date": d.posting_date,
				"value_after_depreciation": (
					flt(row.gross_purchase_amount) - flt(row.accumulated_depreciation_amount)
				),
				"depreciation_entry": d.voucher_no,
			}
		)
		data.append(row)

	return data


def _resolve_finance_book(filters):
	company_fb = frappe.get_cached_value("Company", filters.get("company"), "default_finance_book")

	if filters.get("include_default_book_assets") and company_fb:
		if filters.get("finance_book") and cstr(filters.get("finance_book")) != cstr(company_fb):
			frappe.throw(_("To use a different finance book, please uncheck 'Include Default FB Assets'"))
		return company_fb
	if filters.get("finance_book"):
		return filters.get("finance_book")
	return None


def _get_schedule_accumulated_map(assets, dates):
	"""Batch-fetch accumulated_depreciation_amount keyed by (asset, schedule_date)."""
	if not assets or not dates:
		return {}

	AssetDepreciationSchedule = DocType("Asset Depreciation Schedule")
	DepreciationSchedule = DocType("Depreciation Schedule")
	rows = (
		frappe.qb.from_(DepreciationSchedule)
		.join(AssetDepreciationSchedule)
		.on(DepreciationSchedule.parent == AssetDepreciationSchedule.name)
		.select(
			AssetDepreciationSchedule.asset,
			DepreciationSchedule.schedule_date,
			DepreciationSchedule.accumulated_depreciation_amount,
		)
		.where(
			(AssetDepreciationSchedule.asset.isin(assets))
			& (DepreciationSchedule.parenttype == "Asset Depreciation Schedule")
			& (DepreciationSchedule.schedule_date.isin(dates))
		)
	).run(as_dict=True)

	result = {}
	for r in rows:
		result.setdefault((r.asset, r.schedule_date), r.accumulated_depreciation_amount)
	return result


def _insert_project_columns(columns):
	project_cols = _get_project_columns()
	updated = []
	inserted = False
	for col in columns:
		updated.append(col)
		if col.get("fieldname") == "asset_name":
			updated.extend(project_cols)
			inserted = True
	if not inserted:
		updated.extend(project_cols)
	return updated


def _get_project_columns():
	return [
		{
			"label": _("Project Code"),
			"fieldname": "project_code",
			"fieldtype": "Link",
			"options": "Project",
			"width": 120,
		},
		{
			"label": _("Project Name"),
			"fieldname": "project_name",
			"fieldtype": "Data",
			"width": 160,
		},
	]


def _get_je_project_map(voucher_nos):
	"""Return {journal_entry_name: (project_code, project_name)} from Journal Entry.custom_project.

	Journal Entry Account rows can hold different projects, so they are not used here.
	"""
	unique_vouchers = sorted({v for v in voucher_nos if v})
	if not unique_vouchers:
		return {}

	project_by_je = {
		je.name: je.custom_project
		for je in frappe.get_all(
			"Journal Entry",
			filters={"name": ["in", unique_vouchers]},
			fields=["name", "custom_project"],
		)
		if je.custom_project
	}
	if not project_by_je:
		return {}

	names_by_id = dict(
		frappe.get_all(
			"Project",
			filters={"name": ["in", list(set(project_by_je.values()))]},
			fields=["name", "project_name"],
			as_list=True,
		)
	)

	return {je: (project, names_by_id.get(project) or "") for je, project in project_by_je.items()}
