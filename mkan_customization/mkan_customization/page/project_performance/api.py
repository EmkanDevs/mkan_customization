"""Whitelisted calls of the Project Performance page.

Every call goes through `scope.resolve` first, so project access is enforced on the server.
"""
import frappe
from frappe.utils import cint

from mkan_customization.mkan_customization.page.project_performance import scope
from mkan_customization.mkan_customization.page.project_performance.attention import Attention
from mkan_customization.mkan_customization.page.project_performance.excel_export import export_list
from mkan_customization.mkan_customization.page.project_performance.financial import FinancialSummary
from mkan_customization.mkan_customization.page.project_performance.material_requests import MaterialRequests
from mkan_customization.mkan_customization.page.project_performance.performance import RequesterPerformance
from mkan_customization.mkan_customization.page.project_performance.project_detail import ProjectDetail
from mkan_customization.mkan_customization.page.project_performance.purchase_orders import PurchaseOrders
from mkan_customization.mkan_customization.page.project_performance.purchase_receipts import PurchaseReceipts
from mkan_customization.mkan_customization.page.project_performance.request_suppliers import RequestSuppliers
from mkan_customization.mkan_customization.page.project_performance.supplier_pending import SupplierPending


@frappe.whitelist()
def get_page_context():
	"""What the page needs before it draws: the currency, and whether the user's projects are limited."""
	ctx = scope.resolve({})
	company = frappe.defaults.get_user_default("Company") or frappe.db.get_single_value("Global Defaults", "default_company")
	return {
		"company": company,
		"currency": frappe.get_cached_value("Company", company, "default_currency") if company else None,
		"restricted": ctx["restricted"],
		"project_count": None if ctx["projects"] is None else len(ctx["projects"]),
	}


@frappe.whitelist()
def get_material_requests(filters=None):
	"""Cards, statuses, trend and by-project numbers of the Material Requests tab. Purchase requests only."""
	return MaterialRequests(filters).dashboard()


@frappe.whitelist()
def get_material_request_rows(filters=None, status=None, project=None, search=None, limit=10, offset=0, purpose=None):
	"""One page of Material Requests. `status` and `project` come from a click, `search` from the box.
	`purpose` is one request type or "All"; without it the list is Purchase requests, like the cards."""
	return MaterialRequests(filters, purpose).rows(status, project, search, limit, offset)


@frappe.whitelist()
def export_material_requests(filters=None, status=None, project=None, search=None, purpose=None):
	"""The Material Request list as an Excel file. Every row for these filters, not one page."""
	return export_list(MaterialRequests(filters, purpose), status, project, search)


@frappe.whitelist()
def get_request_suppliers(filters=None, request=None):
	"""One Material Request supplier by supplier: orders, quantities and what is pending."""
	return RequestSuppliers(filters).report(request)


@frappe.whitelist()
def get_supplier_pending_rows(filters: str | dict | None = None, search: str | None = None, limit: int = 10, offset: int = 0):
	"""What each supplier still has to deliver for the Purchase requests of these filters, one page of suppliers."""
	return SupplierPending(filters).page(search, limit, offset)


@frappe.whitelist()
def get_purchase_orders(filters=None):
	"""Cards, statuses, trend and by-project numbers of the Purchase Orders tab."""
	return PurchaseOrders(filters).dashboard()


@frappe.whitelist()
def get_purchase_order_rows(filters=None, status=None, project=None, search=None, limit=10, offset=0, due_from=None, due_to=None):
	"""One page of Purchase Orders. `status` and `project` come from a click, `search` from the box.
	`due_from` and `due_to` limit the list to a Required By range. Then the period does not apply to the list."""
	return PurchaseOrders(filters, due_from, due_to).rows(status, project, search, limit, offset)


@frappe.whitelist()
def export_purchase_orders(filters=None, status=None, project=None, search=None, due_from=None, due_to=None):
	"""The Purchase Order list as an Excel file. Every row for these filters, not one page."""
	return export_list(PurchaseOrders(filters, due_from, due_to), status, project, search)


@frappe.whitelist()
def get_purchase_receipts(filters=None):
	"""Cards, statuses, trend and by-project numbers of the Purchase Receipts tab."""
	return PurchaseReceipts(filters).dashboard()


@frappe.whitelist()
def get_purchase_receipt_rows(filters=None, status=None, project=None, search=None, limit=10, offset=0):
	"""One page of Purchase Receipts. `status` and `project` come from a click, `search` from the box."""
	return PurchaseReceipts(filters).rows(status, project, search, limit, offset)


@frappe.whitelist()
def export_purchase_receipts(filters=None, status=None, project=None, search=None):
	"""The Purchase Receipt list as an Excel file. Every row for these filters, not one page."""
	return export_list(PurchaseReceipts(filters), status, project, search)


@frappe.whitelist()
def get_attention(filters=None):
	"""The tiles of what is waiting now. The period does not apply."""
	return Attention(filters).tiles()


@frappe.whitelist()
def get_attention_rows(filters=None, kind=None, search=None, limit=10, offset=0):
	"""One page of the waiting documents. `kind` comes from a click on a tile."""
	return Attention(filters).rows(kind, search, limit, offset)


@frappe.whitelist()
def get_spend(filters=None):
	"""Cards, suppliers and months of the spend block."""
	return Attention(filters).spend()


@frappe.whitelist()
def get_financial_rows(filters=None, limit=10, offset=0, with_figures=1):
	"""One page of the project financial summary. Empty with `allowed` false for a user without financial access.

	`with_figures=0` returns only the list of projects, quickly. The page then asks `get_financial_figures`."""
	return FinancialSummary(filters).rows(limit, offset, bool(cint(with_figures)))


@frappe.whitelist()
def get_financial_figures(filters=None, projects=None):
	"""Budget and expense of a few projects of the summary. Each project must be one the user may open."""
	return FinancialSummary(filters).figures(projects)


@frappe.whitelist()
def get_project_detail(filters=None, project=None):
	"""The budget detail of one project for the dialog. Project to date, so the page filters do not apply."""
	return ProjectDetail(project).report()


@frappe.whitelist()
def get_performance(filters=None):
	"""The Performance Report: one row per MR Requester, the total, and the whole team when one person is picked."""
	return RequesterPerformance(filters).report()


@frappe.whitelist()
def get_requesters_query(doctype, txt, searchfield, start, page_len, filters, as_dict=False):
	"""Link query for the MR Requester filter: people who raised a Purchase Material Request in the user's projects."""
	projects = scope.resolve({})["projects"]
	if projects is not None and not projects:
		return []
	project_clause = (
		"" if projects is None else "AND EXISTS (SELECT 1 FROM `tabMaterial Request Item` i WHERE i.parent = mr.name AND i.project IN %(projects)s)"
	)
	return frappe.db.sql(
		f"""
		SELECT u.name, u.full_name
		FROM `tabUser` u
		WHERE (u.name LIKE %(txt)s OR u.full_name LIKE %(txt)s)
			AND EXISTS (
				SELECT 1 FROM `tabMaterial Request` mr
				WHERE mr.owner = u.name AND mr.docstatus < 2 AND mr.material_request_type = 'Purchase' {project_clause}
			)
		ORDER BY u.full_name ASC
		LIMIT %(start)s, %(page_len)s
		""",
		{
			"txt": f"%{txt}%",
			"start": int(start),
			"page_len": int(page_len),
			"projects": tuple(projects or ()),
		},
		as_dict=as_dict,
	)
