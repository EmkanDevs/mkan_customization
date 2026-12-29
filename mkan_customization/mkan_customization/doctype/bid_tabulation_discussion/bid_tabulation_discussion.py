from frappe.model.document import Document
import frappe
from frappe import _
from frappe.model.mapper import get_mapped_doc
from frappe.utils import flt, cint, escape_html
from mkan_customization.mkan_customization.access import has_role_permission, is_desk_user
from mkan_customization.mkan_customization.override import assign_to


class BidTabulationDiscussion(Document):
	def after_insert(self):
		# assign to selected user group
		doc = frappe.get_doc("User Group",self.user_list)
		for row in doc.user_group_members:
			assign_to.add(
				dict(
					assign_to=[row.user],
					doctype="Bid Tabulation Discussion",
					name=self.name,
					priority= "Medium",
					notify=True,
				),
				ignore_permissions=True,
			)
		data = frappe.get_doc("Request for Quotation", self.request_for_quotation)
		value = data.items[0].material_request if data.items else ""
		self.material_request = value
		if self.material_request:
			doc = frappe.get_doc("Material Request",self.material_request)
			assign_to.add(
				dict(
					assign_to=[doc.owner],
					doctype="Bid Tabulation Discussion",
					name=self.name,
					priority= "Medium",
					notify=True,
				),
				ignore_permissions=True,
			)
	def before_insert(self):
		# throw an error on duplicate entry of Big Tabulation
		existing_doc = frappe.get_all(
			"Bid Tabulation Discussion",
			filters={
				"docstatus": ["<", 2],  
				"request_for_quotation": self.request_for_quotation,
				"name": ["!=", self.name]  
			},
			fields=["name"]
		)
		
		if existing_doc:
			for row in existing_doc:
				doc_name = row.name
				frappe.throw(
					f"""
					Bid Tabulation is already created for this Request for Quotation.
					<a href="/app/bid-tabulation-discussion/{doc_name}" style="color:blue;">Click here to view it.</a>
					""",
					title="Duplicate Bid Tabulation"
				)
		data = frappe.get_doc("Request for Quotation", self.request_for_quotation)
		value = data.items[0].material_request if data.items else ""
		self.material_request = value
		if self.request_for_quotation:
			doc = frappe.get_doc("Request for Quotation",self.request_for_quotation)
			if len(doc.suppliers) < 3:
				frappe.throw("At least 3 suppliers are required to create Bid tabulation")
	def before_save(self):
		# append supplier, reason and user in discussion
		if self.supplier and not self.reason:
			frappe.throw("Please add reason for supplier")
		elif self.reason and not self.supplier:
			frappe.throw("Please set supplier")
			
		if self.supplier and self.reason:
			
			self.append("discussion", {
				"supplier": self.supplier,
				"reason": self.reason,
				"user": frappe.session.user,
			})
			
			self.supplier = None
			self.reason = None
		

	def before_submit(self):
		supplier_count = {}
		# find total suppliers and set supplier quotation
		for row in self.discussion:
			supplier = row.supplier
			if supplier and row.selected_supplier:
				supplier_count[supplier] = supplier_count.get(supplier, 0) + 1
		
		if supplier_count:
			final_supplier = max(supplier_count, key=supplier_count.get)
			self.final_supplier = final_supplier
		else:
			frappe.throw(_("No suppliers found in the discussion table."))
		# The Supplier Quotation must be the final supplier's own, not just any quotation of the RFQ.
		# A quotation already chosen for this supplier is kept; otherwise take the latest one.
		quotations = get_submitted_quotations(self.request_for_quotation, self.final_supplier)
		if not quotations:
			frappe.throw(
				_("{0} has no submitted Supplier Quotation for {1}.").format(
					self.final_supplier, self.request_for_quotation
				)
			)
		if self.supplier_quotation not in quotations:
			self.supplier_quotation = quotations[0]

def check_quotation_access(request_for_quotation: str):
	"""Allow buyers, and everyone who can open the Bid Tabulation of this Request for Quotation.

	Reviewers such as Projects Manager can read the Bid Tabulation but not the Request for Quotation,
	so checking the Request for Quotation alone would lock them out of the form.
	"""
	if is_desk_user():
		if has_role_permission("Supplier Quotation") and frappe.has_permission(
			"Request for Quotation", "read", doc=request_for_quotation
		):
			return

		if has_role_permission("Bid Tabulation Discussion", "create"):
			return

		if request_for_quotation in get_readable_requests():
			return

	frappe.throw(_("Not permitted to view supplier quotations of this request"), frappe.PermissionError)


def get_readable_requests() -> list[str]:
	"""Return the Requests for Quotation whose Bid Tabulation the user can open, by role or by share."""
	if not frappe.has_permission("Bid Tabulation Discussion", "read"):
		return []
	return frappe.get_list("Bid Tabulation Discussion", pluck="request_for_quotation", limit_page_length=0)


def check_item_price_access(item_code: str):
	"""Allow readers of Purchase Order or Bid Tabulation, and assignees for the items they compare."""
	if is_desk_user():
		if has_role_permission("Purchase Order") or has_role_permission("Bid Tabulation Discussion"):
			return

		requests = get_readable_requests()
		if requests and frappe.db.exists(
			"Request for Quotation Item", {"parent": ["in", requests], "item_code": str(item_code)}
		):
			return

	frappe.throw(_("Not permitted to view purchase prices"), frappe.PermissionError)


@frappe.whitelist()
def set_supplier_quotation(request_for_quotation: str):
	check_quotation_access(request_for_quotation)
    # return parent name to set supplier quotation 
	doc = frappe.db.sql("""
	SELECT
		sqi.name AS item_name,
		sq.name AS parent_name,
		sq.supplier AS supplier_name
	FROM
		`tabSupplier Quotation Item` sqi
	JOIN
		`tabSupplier Quotation` sq
	ON
		sqi.parent = sq.name
	WHERE
		sqi.request_for_quotation = %s
	
""", (request_for_quotation,), as_dict=True)
	return [row.parent_name for row in doc]

@frappe.whitelist()
def fetch_attachments_and_display(request_for_quotation: str):
	check_quotation_access(request_for_quotation)
	# fetch attachments from supplier quotation and display
	doc = frappe.db.sql("""
		SELECT
			sqi.name AS item_name,
			sq.name AS parent_name,
			sq.supplier AS supplier_id
		FROM
			`tabSupplier Quotation Item` sqi
		JOIN
			`tabSupplier Quotation` sq
		ON
			sqi.parent = sq.name
		WHERE
			sqi.request_for_quotation = %s and 
			sq.docstatus = 1
		GROUP BY sq.name
	""", (request_for_quotation,), as_dict=True)
	
	if not doc:
		return "<p style='color: red;'>No supplier quotations found.</p>"
	
	html_content = """
		<div style="border: 1px solid #ddd; padding: 10px; border-radius: 5px; background-color: #fafafa;">
			<div style="display: flex; flex-direction: column; gap: 10px;">
	"""
	
	total_suppliers = len(doc)
	rows_needed = (total_suppliers + 1) // 2 
	
	for row_index in range(rows_needed):
		html_content += "<div style='display: flex; width: 100%; gap: 10px;'>"
		
		start_index = row_index * 2
		end_index = min(start_index + 2, total_suppliers)
		
		for i in range(start_index, end_index):
			row = doc[i]
			raw_supplier_name = frappe.db.get_value("Supplier", row.supplier_id, "supplier_name") or "Unknown Supplier"
			supplier_name = escape_html(str(raw_supplier_name))
			supplier_id = escape_html(str(row.supplier_id or ""))
			parent_name = escape_html(str(row.parent_name or ""))
			
			files = frappe.get_all("File", filters={
				"attached_to_doctype": "Supplier Quotation",
				"attached_to_name": row.parent_name
			}, fields=["file_name", "file_url"])
			
			file_links = "".join(
				f'<a href="{escape_html(str(file["file_url"] or ""))}" target="_blank" style="display: block; color: #007bff; text-decoration: none; padding: 3px 0;">📎 {escape_html(str(file["file_name"] or ""))}</a>'
				for file in files
			) if files else "<span style='color: gray;'>No Attachments</span>"
			
			quotation_link = frappe.utils.get_url_to_form("Supplier Quotation", row.parent_name)
			
			html_content += f"""
				<div style="flex: 1; min-width: 45%; padding: 10px; border: 1px solid #ccc; border-radius: 5px; background: white;">
					<strong style="color: #333;">Supplier:</strong> {supplier_id} ({supplier_name}) <br>
					<strong style="color: #333;">Supplier Quotation:</strong> <a href="{quotation_link}" target="_blank" style="color: #28a745; text-decoration: none; font-weight: bold;">{parent_name}</a><br>
					<strong style="color: #333;">Attachments:</strong> {file_links}
				</div>
			"""
		
		if end_index - start_index == 1:
			html_content += """
				<div style="flex: 1; min-width: 45%;"></div>
			"""
		
		html_content += "</div>"
	
	html_content += "</div></div>"
	
	return html_content



@frappe.whitelist()
def get_supplier_options(docname: str):
	check_quotation_access(docname)
    # return supplier 
	doc = frappe.get_doc("Request for Quotation", docname)
	return [row.supplier for row in doc.suppliers]

# @frappe.whitelist()
# def get_supplier_details(docname):
#     # get all details of supplier
# 	rfq_doc = frappe.get_doc("Request for Quotation", docname)

# 	processed_suppliers = set()
# 	processed_items = set()

# 	supplier_details = []

# 	supplier_quotations = frappe.get_all(
# 		"Supplier Quotation",
# 		filters={"request_for_quotation": rfq_doc.name,"docstatus":1},
# 		fields=["name", "supplier", "total", "total_qty"],
# 		group_by = "name"
# 	)

# 	for sq in supplier_quotations:
# 		if sq.supplier not in processed_suppliers:
# 			supplier_name = frappe.db.get_value("Supplier", sq.supplier, "supplier_name") or ""
# 			supplier_details.append({
# 				"supplier": sq.supplier,
# 				"supplier_name": supplier_name,  # Added supplier name
# 				"item_code": None,
# 				"item_name": None,
# 				"qty": None,
# 				"uom": None,
# 				"price": None,
# 				"amount": None,
# 				"is_supplier_row": True,
# 				"total_qty": sq.total_qty,  # Total quantity
# 				"total": sq.total           # Total amount
# 			})
# 			processed_suppliers.add(sq.supplier)

# 		items = frappe.get_all(
# 			"Supplier Quotation Item",
# 			filters={"parent": sq.name,"docstatus":1},
# 			fields=["item_code", "item_name", "qty", "uom", "rate", "amount"]
# 		)
# 		for item in items:
# 			unique_item_key = f"{sq.supplier}-{item.item_code}-{item.qty}-{item.rate}"
# 			if unique_item_key not in processed_items:
# 				supplier_details.append({
# 					"supplier": sq.supplier,
# 					"supplier_name": supplier_name, 
# 					"item_code": item.item_code,
# 					"item_name": item.item_name,
# 					"qty": item.qty,
# 					"uom": item.uom,
# 					"price": item.rate,
# 					"amount": item.amount,
# 					"is_supplier_row": False
# 				})
# 				processed_items.add(unique_item_key)
# 	supplier_details = sorted(supplier_details, key=lambda i: i['supplier'], reverse=True)
# 	return supplier_details


@frappe.whitelist()
def get_supplier_details(docname: str):
    check_quotation_access(docname)

    rfq_doc = frappe.get_doc("Request for Quotation", docname)

    suppliers = []
    items_map = {}
    processed_suppliers = set()

    supplier_quotations = frappe.get_all(
        "Supplier Quotation",
        filters={
            "request_for_quotation": rfq_doc.name,
            "docstatus": 1
        },
        fields=[
            "name",
            "supplier",
            "supplier_name",
            "total",
            "taxes_and_charges_added",
            "grand_total"
        ],
        order_by="supplier asc"
    )

    for sq in supplier_quotations:

        # Prevent duplicate supplier quotation processing
        if sq.name in processed_suppliers:
            continue

        processed_suppliers.add(sq.name)

        supplier_data = {
            "supplier": sq.supplier,
            "supplier_name": sq.supplier_name,
            "total_amount": flt(sq.total),
            "vat_amount": flt(sq.taxes_and_charges_added),
            "net_total": flt(sq.grand_total),
            "item_map": {}
        }

        sq_items = frappe.get_all(
            "Supplier Quotation Item",
            filters={
                "parent": sq.name
            },
            fields=[
                "item_code",
                "item_name",
                "qty",
                "uom",
                "rate",
                "amount"
            ],
            order_by="idx asc"
        )

        for item in sq_items:

            # Unique item row creation
            unique_key = f"{item.item_code}-{item.uom}"

            if unique_key not in items_map:

                items_map[unique_key] = {
                    "item_code": item.item_code,
                    "item_name": item.item_name,
                    "qty": flt(item.qty),
                    "uom": item.uom
                }

            # Supplier-wise comparison mapping
            supplier_data["item_map"][item.item_code] = {
                "rate": flt(item.rate),
                "amount": flt(item.amount)
            }

        suppliers.append(supplier_data)

    items = list(items_map.values())

    return {
        "suppliers": suppliers,
        "items": items
    }


@frappe.whitelist()
def make_purchase_order(source_name, target_doc=None):

    bid_tabulation = frappe.flags.args.get("bid_tabulation")

    # Get WBS from Bid Tabulation parent
    parent_wbs = None
    if bid_tabulation:
        parent_wbs = frappe.db.get_value(
            "Bid Tabulation Discussion",
            bid_tabulation,
            # "wbs"
        )

    def set_missing_values(source, target):
        target.run_method("set_missing_values")
        target.run_method("get_schedule_dates")
        target.run_method("calculate_taxes_and_totals")

        # Link Bid Tabulation
        target.bid_tabulation = bid_tabulation

        # Set WBS in PO Items
        # if parent_wbs:
        #     for item in target.items:
        #         item.custom_wbs = parent_wbs

    def update_item(obj, target, source_parent):
        target.stock_qty = flt(obj.qty) * flt(obj.conversion_factor)

    doc = get_mapped_doc(
        "Supplier Quotation",
        source_name,
        {
            "Supplier Quotation": {
                "doctype": "Purchase Order",
                "validation": {
                    "docstatus": ["=", 1],
                },
            },

            "Supplier Quotation Item": {
                "doctype": "Purchase Order Item",

                "field_map": {
                    "name": "supplier_quotation_item",
                    "parent": "supplier_quotation",
                    "material_request": "material_request",
                    "material_request_item": "material_request_item",
                    "sales_order": "sales_order",

                    # Your existing mappings
                    "item_code": "item_code",
                    "qty": "qty",
                    "rate": "rate",
                    "amount": "amount",
                },

                "postprocess": update_item,
            },

            "Purchase Taxes and Charges": {
                "doctype": "Purchase Taxes and Charges",
            },
        },
        target_doc,
        set_missing_values,
    )

    return doc

def update_item(obj, target, source_parent):
		# update item
	target.stock_qty = flt(obj.qty) * flt(obj.conversion_factor)


	doclist = get_mapped_doc(
		"Supplier Quotation",
		source_name,
		{
			"Supplier Quotation": {
				"doctype": "Purchase Order",
				"validation": {
					"docstatus": ["=", 1],
				},
			},
			"Supplier Quotation Item": {
				"doctype": "Purchase Order Item",
				"field_map": [
					["name", "supplier_quotation_item"],
					["parent", "supplier_quotation"],
					["material_request", "material_request"],
					["material_request_item", "material_request_item"],
					["sales_order", "sales_order"],
				],
				"postprocess": update_item,
			},
			"Purchase Taxes and Charges": {
				"doctype": "Purchase Taxes and Charges",
			},
		},
		target_doc,
		set_missing_values,
	)
	return doclist

@frappe.whitelist()
def make_quotation(source_name, target_doc=None):
    # make quotation
	bid_tabulation = frappe.flags.args.bid_tabulation
	def set_missing_values(source, target):
		# set missing value
		target.bid_tabulation = bid_tabulation
	doclist = get_mapped_doc(
		"Supplier Quotation",
		source_name,
		{
			"Supplier Quotation": {
				"doctype": "Quotation",
				"field_map": {
					"name": "supplier_quotation",
				},
				"validation": {
					"docstatus": ["=", 1],
				},
			},
			"Supplier Quotation Item": {
				"doctype": "Quotation Item",
				"condition": lambda doc: frappe.db.get_value("Item", doc.item_code, "is_sales_item") == 1,
				"add_if_empty": True,
			},
		},
		target_doc,
		set_missing_values
	)

	return doclist

@frappe.whitelist()
def set_supplier_quotation_value(request_for_quotation: str, supplier: str):
	check_quotation_access(request_for_quotation)
	return get_submitted_quotations(request_for_quotation, supplier)


def get_submitted_quotations(request_for_quotation, supplier):
	"""Return the supplier's submitted quotations for the request, latest first."""
	doc = frappe.db.sql("""
		SELECT
			sq.name AS parent_name,
			sq.supplier AS supplier_name
		FROM
			`tabSupplier Quotation Item` sqi
		JOIN
			`tabSupplier Quotation` sq
		ON
			sqi.parent = sq.name
		WHERE
			sqi.request_for_quotation = %s and sq.supplier = %s and sq.docstatus = 1
		GROUP BY sq.name, sq.supplier
		ORDER BY sq.creation DESC
	""", (request_for_quotation,supplier,), as_dict=True)

	return [row.parent_name for row in doc]



@frappe.whitelist()
def get_last_po_for_item(item_code: str):
    check_item_price_access(item_code)

    settings_list = frappe.get_all(
        "Price Settings",           
        fields=["limit_for_last_fetched_po"],
        limit=1                
    )
    
    limit_val = cint(settings_list[0].limit_for_last_fetched_po) if settings_list else 5

    po_list = frappe.db.sql("""
        SELECT 
            po.name AS purchase_order,
			po.supplier AS party,
            po.transaction_date,
			po.supplier_name AS party_name,
            poi.discount_amount,
            poi.rate,
            poi.price_list_rate,
			poi.item_code,
            po.supplier AS supplier_name
        FROM `tabPurchase Order Item` poi
        LEFT JOIN `tabPurchase Order` po ON poi.parent = po.name
        WHERE poi.item_code = %s
        ORDER BY po.transaction_date DESC
        LIMIT %s
    """, (item_code, limit_val), as_dict=True)

    return po_list

{
    "suppliers": [
        {
            "supplier_name": "ABC Supplier",
            "total_amount": 1000,
            "vat_amount": 150,
            "net_total": 1150,
            "item_map": {
                "ITEM-001": {
                    "rate": 100,
                    "amount": 500
                }
            }
        }
    ],

    "items": [
        {
            "item_code": "ITEM-001",
            "item_name": "Cement",
            "qty": 5,
            "uom": "Bag"
        }
    ]
}


