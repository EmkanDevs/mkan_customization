"""Purchase Order numbers for the Project Performance page.

Purchase Orders that are not cancelled are counted, by their order date. Draft orders are in, and show as Draft.
Quantities are in stock units. The amount is the net amount of the lines in the company currency, before tax.
The MR Requester filter matches the person who raised the Material Request an order line came from.
An order that did not come from a request has no requester, so it drops out when a requester is picked.
"""
from mkan_customization.mkan_customization.page.project_performance.documents import LINE_OR_HEADER_PROJECT, DocumentStats


class PurchaseOrders(DocumentStats):
	HEADER = "Purchase Order"
	ITEM = "Purchase Order Item"
	PROJECT = LINE_OR_HEADER_PROJECT
	REQUESTER = "m.owner"
	JOIN = "LEFT JOIN `tabMaterial Request` m ON m.name = i.material_request"
	MEASURES = {
		"qty": "SUM(i.stock_qty)",
		# The received quantity is kept in the unit of the order line, so convert it to stock units.
		"received": "SUM(i.received_qty * i.conversion_factor)",
		"amount": "SUM(i.base_net_amount)",
		"draft_amount": "SUM(IF(d.docstatus = 0, i.base_net_amount, 0))",
	}
	PARTY = "d.supplier_name"
	ROW_COLUMNS = ("d.supplier", "d.supplier_name")
	SEARCH = ("d.supplier LIKE %(like)s", "d.supplier_name LIKE %(like)s", "i.material_request LIKE %(like)s")
