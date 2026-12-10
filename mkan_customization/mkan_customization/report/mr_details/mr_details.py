# Copyright (c) 2025, Finbyz and contributors
# For license information, please see license.txt

import frappe

def execute(filters=None):
    """Main function to generate the tree report"""
    if not filters:
        filters = {}

    columns = get_columns()
    data = get_data(filters)

    return columns, data

def get_columns():
    """Define the report columns"""
    return [
        {"label": "Material Request", "fieldname": "material_request", "fieldtype": "Link", "options": "Material Request", "width": 250},
        {"label": "Created By", "fieldname": "owner", "fieldtype": "Data", "width": 150},
        {"label": "Workflow State", "fieldname": "workflow_state", "fieldtype": "Data", "width": 150},
        {"label": "Status", "fieldname": "status", "fieldtype": "Data", "width": 120},
        {"label": "Transaction Date", "fieldname": "transaction_date", "fieldtype": "Date", "width": 150},
        {"label": "Purpose", "fieldname": "material_request_type", "fieldtype": "Select", "width": 150},
        {"label": "Item Code", "fieldname": "item_code", "fieldtype": "Link", "options": "Item", "width": 150},
        {"label": "Item Name", "fieldname": "item_name", "fieldtype": "Data", "width": 150},
        {"label": "Quantity", "fieldname": "qty", "fieldtype": "Float", "width": 100},
        {"label": "Project", "fieldname": "project", "fieldtype": "Link", "options": "Project", "width": 150},
        {"label": "Schedule Date", "fieldname": "schedule_date", "fieldtype": "Date", "width": 120},
        {"label": "Indent", "fieldname": "indent", "fieldtype": "Int", "width": 50,"hidden":1},
        {"label": "Purchase Order", "fieldname": "purchase_order", "fieldtype": "Link", "options": "Purchase Order", "width": 250},
        {"label": "Request for Quotation", "fieldname": "request_for_quotation", "fieldtype": "Link", "options": "Request for Quotation", "width": 250},
        {"label": "Supplier Quotation", "fieldname": "supplier_quotation", "fieldtype": "Link", "options": "Supplier Quotation", "width": 250},
    ]

def get_data(filters):
    """Fetches and organizes the report data in a tree format.

    PO, RFQ, Supplier Quotation and item rows are fetched in batches for all
    the Material Requests at once, instead of running queries per Material Request.
    """
    conditions = []
    values = {}

    # Handle multiple Material Request IDs
    if filters.get("id"):
        if isinstance(filters["id"], list):
            conditions.append("name IN %(ids)s")
            values["ids"] = tuple(filters["id"])
        else:
            conditions.append("name = %(id)s")
            values["id"] = filters["id"]

    # Handle project filtering
    if filters.get("project"):
        if isinstance(filters["project"], list):
            conditions.append("EXISTS (SELECT 1 FROM `tabMaterial Request Item` mri WHERE mri.parent = mr.name AND mri.project IN %(projects)s)")
            values["projects"] = tuple(filters["project"])
        else:
            conditions.append("EXISTS (SELECT 1 FROM `tabMaterial Request Item` mri WHERE mri.parent = mr.name AND mri.project = %(project)s)")
            values["project"] = filters["project"]

    if filters.get("from_date") and filters.get("to_date"):
        conditions.append("""
            EXISTS (
                SELECT 1
                FROM `tabMaterial Request Item` mri
                WHERE mri.parent = mr.name
                AND mri.schedule_date BETWEEN %(from_date)s AND %(to_date)s
            )
        """)
        values["from_date"] = filters["from_date"]
        values["to_date"] = filters["to_date"]

    condition_str = " AND ".join(conditions) if conditions else "1=1"

    parent_rows = frappe.db.sql(f"""
        SELECT
            mr.name AS material_request,
            mr.owner,
            mr.workflow_state,
            mr.status,
            mr.transaction_date,
            mr.material_request_type,
            NULL AS item_code,
            NULL AS item_name,
            NULL AS qty,
            NULL AS project,
            NULL AS schedule_date,
            NULL AS parent_material_request,
            0 AS indent
        FROM `tabMaterial Request` mr
        WHERE {condition_str}
        ORDER BY mr.creation DESC
    """, values, as_dict=True)

    if not parent_rows:
        return []

    names = [row["material_request"] for row in parent_rows]
    purchase_orders = get_linked_documents(
        "Purchase Order", "Purchase Order Item", "material_request", names
    )
    rfqs = get_linked_documents(
        "Request for Quotation", "Request for Quotation Item", "material_request", names
    )

    # Supplier Quotations are linked to the Material Request through its RFQs
    rfq_to_mrs = {}
    for mr_name, rfq_names in rfqs.items():
        for rfq_name in rfq_names:
            rfq_to_mrs.setdefault(rfq_name, set()).add(mr_name)

    supplier_quotations = {}
    for rfq_name, sq_names in get_linked_documents(
        "Supplier Quotation", "Supplier Quotation Item", "request_for_quotation", list(rfq_to_mrs)
    ).items():
        for mr_name in rfq_to_mrs[rfq_name]:
            supplier_quotations.setdefault(mr_name, set()).update(sq_names)

    children = get_child_rows(names, filters.get("project"))

    data = []
    for parent in parent_rows:
        mr_name = parent["material_request"]
        child_rows = children.get(mr_name)

        # Only add parent and children if there are child rows
        if not child_rows:
            continue

        parent["purchase_order"] = ", ".join(sorted(purchase_orders.get(mr_name, ()))) or None
        parent["request_for_quotation"] = ", ".join(sorted(rfqs.get(mr_name, ()))) or None
        parent["supplier_quotation"] = ", ".join(sorted(supplier_quotations.get(mr_name, ()))) or None

        data.append(parent)
        data.extend(child_rows)

    return data


def get_linked_documents(doctype, child_doctype, link_field, link_values):
    """Returns {link_value: {document names}} for the given child table link, in batches"""
    result = {}
    for chunk in batches(link_values):
        rows = frappe.db.sql(f"""
            SELECT DISTINCT child.`{link_field}` AS link_value, doc.name
            FROM `tab{doctype}` doc
            JOIN `tab{child_doctype}` child ON child.parent = doc.name
            WHERE child.`{link_field}` IN %(chunk)s
        """, {"chunk": tuple(chunk)}, as_dict=True)

        for row in rows:
            result.setdefault(row["link_value"], set()).add(row["name"])

    return result


def get_child_rows(material_requests, project):
    """Returns {material_request: [item rows]} for all the Material Requests"""
    values = {}
    project_condition = ""
    if project:
        if isinstance(project, list):
            project_condition = " AND (mri.project IN %(project)s OR mri.project IS NULL)"
            values["project"] = tuple(project)
        else:
            project_condition = " AND (mri.project = %(project)s OR mri.project IS NULL)"
            values["project"] = project

    children = {}
    for chunk in batches(material_requests):
        values["chunk"] = tuple(chunk)
        rows = frappe.db.sql(f"""
            SELECT
                NULL AS material_request,
                NULL AS Owner,
                NULL AS workflow_state,
                NULL AS status,
                NULL AS transaction_date,
                NULL AS material_request_type,
                mri.item_code,
                mri.item_name,
                mri.qty,
                IFNULL(CAST(mri.project AS CHAR), '') AS project,
                mri.schedule_date,
                mri.parent AS parent_material_request,
                1 AS indent
            FROM `tabMaterial Request Item` AS mri
            WHERE mri.parent IN %(chunk)s {project_condition}
            ORDER BY mri.parent, mri.idx
        """, values, as_dict=True)

        for row in rows:
            children.setdefault(row["parent_material_request"], []).append(row)

    return children


def batches(values, size=1000):
    values = list(values)
    for start in range(0, len(values), size):
        yield values[start:start + size]
