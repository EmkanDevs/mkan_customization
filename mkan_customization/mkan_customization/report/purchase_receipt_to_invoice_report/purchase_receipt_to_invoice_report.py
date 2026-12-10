# Copyright (c) 2026, Finbyz and contributors
# For license information, please see license.txt

import frappe


def execute(filters=None):
    filters = filters or {}

    columns = [
        {
            "label": "Purchase Receipt",
            "fieldname": "purchase_receipt",
            "fieldtype": "Link",
            "options": "Purchase Receipt",
            "width": 150,
        },
        {
            "label": "Date",
            "fieldname": "date",
            "fieldtype": "Date",
            "width": 100,
        },
        {
            "label": "Supplier Code",
            "fieldname": "supplier_code",
            "fieldtype": "Link",
            "options": "Supplier",
            "width": 150,
        },
        {
            "label": "Supplier Name",
            "fieldname": "supplier_name",
            "fieldtype": "Data",
            "width": 180,
        },
        {
            "label": "Project Code",
            "fieldname": "project_code",
            "fieldtype": "Link",
            "options": "Project",
            "width": 150,
        },
        {
            "label": "Purchase Receipt Amount",
            "fieldname": "purchase_receipt_amount",
            "fieldtype": "Currency",
            "width": 150,
        },
        {
            "label": "Purchase Receipt Status",
            "fieldname": "purchase_receipt_status",
            "fieldtype": "Data",
            "width": 150,
        },
        {
            "label": "No. of Invoices",
            "fieldname": "no_of_invoices",
            "fieldtype": "Int",
            "width": 120,
        },
        {
            "label": "Purchase Invoices Amount",
            "fieldname": "purchase_invoices_amount",
            "fieldtype": "Currency",
            "width": 160,
        },
        {
            "label": "Pending Amount",
            "fieldname": "pending_amount",
            "fieldtype": "Currency",
            "width": 140,
        },
    ]

    conditions = [
        "pr.docstatus = 1",
        "pr.posting_date BETWEEN %(from_date)s AND %(to_date)s",
    ]

    if filters.get("purchase_receipt"):
        conditions.append("pr.name = %(purchase_receipt)s")

    if filters.get("supplier"):
        conditions.append("pr.supplier = %(supplier)s")

    if filters.get("project"):
        conditions.append("pr.project = %(project)s")

    # The invoice totals are worked out once for all the receipts in the date range.
    # A derived table cannot refer to the outer receipt (pr.name), so this is a join,
    # not a subquery per receipt.
    query = f"""
        SELECT
            pr.name AS purchase_receipt,
            pr.posting_date AS date,
            pr.supplier AS supplier_code,
            pr.supplier_name AS supplier_name,
            pr.project AS project_code,
            pr.total AS purchase_receipt_amount,
            pr.workflow_state AS purchase_receipt_status,
            COALESCE(inv.no_of_invoices, 0) AS no_of_invoices,
            COALESCE(inv.invoices_amount, 0) AS purchase_invoices_amount,
            pr.total - COALESCE(inv.invoices_amount, 0) AS pending_amount

        FROM `tabPurchase Receipt` pr

        LEFT JOIN (
            SELECT
                invoice_items.purchase_receipt,
                COUNT(DISTINCT invoice_items.invoice) AS no_of_invoices,
                SUM(invoice_items.net_amount) AS invoices_amount
            FROM (
                SELECT DISTINCT
                    pri.parent AS purchase_receipt,
                    pii.name AS invoice_item,
                    pii.parent AS invoice,
                    pii.net_amount
                FROM `tabPurchase Receipt` prh
                INNER JOIN `tabPurchase Receipt Item` pri
                    ON pri.parent = prh.name
                INNER JOIN `tabPurchase Invoice Item` pii
                    ON (
                        pii.pr_detail = pri.name

                        OR (
                            pii.pr_detail IS NULL
                            AND pii.purchase_order = pri.purchase_order
                            AND pii.po_detail = pri.purchase_order_item
                        )
                    )
                INNER JOIN `tabPurchase Invoice` pi
                    ON pi.name = pii.parent
                    AND pi.docstatus = 1
                WHERE
                    prh.docstatus = 1
                    AND prh.posting_date BETWEEN %(from_date)s AND %(to_date)s
                    AND pii.docstatus = 1
            ) invoice_items
            GROUP BY invoice_items.purchase_receipt
        ) inv
            ON inv.purchase_receipt = pr.name

        WHERE {" AND ".join(conditions)}

        ORDER BY pr.posting_date DESC
    """

    data = frappe.db.sql(
        query,
        {
            "from_date": filters.get("from_date"),
            "to_date": filters.get("to_date"),
            "purchase_receipt": filters.get("purchase_receipt"),
            "supplier": filters.get("supplier"),
            "project": filters.get("project"),
        },
        as_dict=True,
    )

    return columns, data