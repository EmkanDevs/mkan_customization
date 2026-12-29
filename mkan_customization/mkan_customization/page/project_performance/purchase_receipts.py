"""Purchase Receipt numbers for the Project Performance page.

Purchase Receipts that are not cancelled are counted, by their posting date. Draft receipts are in, and show as Draft.
Return receipts are left out: they take goods back, they are not goods received.
Quantities are the accepted quantity in stock units. The amount is the net amount of the lines in the company currency.
The MR Requester filter matches the person who raised the Material Request a receipt line is linked to.
Most receipts are not linked to a request, and they have no requester, so they drop out when a requester is picked.
"""
from mkan_customization.mkan_customization.page.project_performance.documents import LINE_OR_HEADER_PROJECT, DocumentStats


class PurchaseReceipts(DocumentStats):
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
		# What a submitted receipt still waits to be invoiced for. The billed amount is in the document currency.
		"unbilled": """SUM(IF(d.docstatus = 1,
			GREATEST(i.base_net_amount - i.billed_amt * IF(d.conversion_rate = 0, 1, d.conversion_rate), 0), 0))""",
		"no_request": "SUM(IFNULL(i.material_request, '') = '')",
	}
	PARTY = "d.supplier_name"
	ROW_COLUMNS = ("d.supplier", "d.supplier_name")
	ROW_EXTRA = {"purchase_orders": "GROUP_CONCAT(DISTINCT NULLIF(i.purchase_order, '') ORDER BY i.purchase_order SEPARATOR ', ')"}
	SEARCH = ("d.supplier LIKE %(like)s", "d.supplier_name LIKE %(like)s", "i.purchase_order LIKE %(like)s", "i.material_request LIKE %(like)s")
