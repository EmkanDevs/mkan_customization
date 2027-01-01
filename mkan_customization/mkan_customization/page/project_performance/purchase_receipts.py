"""Purchase Receipt numbers for the Project Performance page.

Purchase Receipts that are not cancelled are counted, by their posting date. Draft receipts are in, and show as Draft.
Return receipts are left out: they take goods back, they are not goods received.
Quantities are the accepted quantity in stock units. The amount is the net amount of the lines in the company currency.
The MR Requester filter matches the person who raised the Material Request a receipt line is linked to.
Most receipts are not linked to a request, and they have no requester, so they drop out when a requester is picked.
"""
from mkan_customization.mkan_customization.page.project_performance.documents import LINE_OR_HEADER_PROJECT, DocumentStats
from mkan_customization.mkan_customization.page.project_performance.excel_export import Column


# Accepted quantity of a receipt line that was sent back, in stock units. returned_qty counts rejected goods too, so a
# line with rejected goods is read from its return lines, leaving out those taken from the rejected warehouse.
LINE_RETURNED = """IF(i.rejected_qty > 0 AND i.returned_qty > 0,
	(SELECT IFNULL(SUM(ABS(r.stock_qty)), 0) FROM `tabPurchase Receipt Item` r
		INNER JOIN `tabPurchase Receipt` h ON h.name = r.parent
		WHERE r.purchase_receipt_item = i.name AND h.docstatus = 1 AND h.is_return = 1
			AND r.return_qty_from_rejected_warehouse = 0),
	i.returned_qty)"""

# What one receipt line still waits to be invoiced for, in company currency: the share of its net amount that is
# neither sent back nor invoiced. The invoiced share compares billed_amt with amount, as ERPNext does, because the
# net amount leaves out tax held in the rate.
LINE_UNBILLED = f"""(i.base_net_amount * GREATEST(1
	- IFNULL({LINE_RETURNED} / NULLIF(i.stock_qty, 0), 0)
	- IFNULL(i.billed_amt / NULLIF(i.amount, 0), 0), 0))"""


class PurchaseReceipts(DocumentStats):
	TITLE = "Purchase Receipts"
	HEADER = "Purchase Receipt"
	ITEM = "Purchase Receipt Item"
	DATE = "posting_date"
	DUE = None  # a receipt has no required-by date
	PROJECT = LINE_OR_HEADER_PROJECT
	REQUESTER = "m.owner"
	JOIN = "LEFT JOIN `tabMaterial Request` m ON m.name = i.material_request"
	WHERE = ("d.is_return = 0",)
	MEASURES = {
		"qty": "SUM(i.stock_qty)",
		"amount": "SUM(i.base_net_amount)",
		"draft_amount": "SUM(IF(d.docstatus = 0, i.base_net_amount, 0))",
		"unbilled": f"SUM(IF(d.docstatus = 1 AND d.status NOT IN ('Closed', 'Return Issued'), {LINE_UNBILLED}, 0))",
		"no_request": "SUM(IFNULL(i.material_request, '') = '')",
	}
	PARTY = "d.supplier_name"
	ROW_COLUMNS = ("d.supplier", "d.supplier_name")
	ROW_EXTRA = {"purchase_orders": "GROUP_CONCAT(DISTINCT NULLIF(i.purchase_order, '') ORDER BY i.purchase_order SEPARATOR ', ')"}
	SEARCH = ("d.supplier LIKE %(like)s", "d.supplier_name LIKE %(like)s", "i.purchase_order LIKE %(like)s", "i.material_request LIKE %(like)s")

	def export_columns(self):
		"""The columns of the list on screen, in the same order."""
		return [
			Column("Purchase Receipt", lambda r: r.name),
			Column("Date", lambda r: r.posting_date, "date"),
			Column("Supplier", lambda r: r.supplier_name or r.supplier, width=30),
			Column("Requester", lambda r: r.requester),
			Column("Project", lambda r: r.project_name, width=28),
			Column("Status", lambda r: r.status),
			Column("Purchase Order", lambda r: r.purchase_orders, width=26),
			Column("Received Qty", lambda r: r.qty, "qty"),
			Column("Amount", lambda r: r.amount, "money"),
			Column("Not Yet Billed", lambda r: r.unbilled, "money"),
		]
