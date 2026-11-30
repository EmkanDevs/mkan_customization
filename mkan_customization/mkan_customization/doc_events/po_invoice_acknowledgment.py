import frappe
from frappe import db
from frappe.utils import nowdate, getdate
from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_invoice

def before_save(doc, method):
    if not doc.created_by:
        user = frappe.session.user
        doc.created_by = user
    if doc.acknowledgement:
        frappe.throw("This document is locked and cannot be edited")
    
def validate(doc, method):
    for i in doc.po_acknowledgement:
        po_invoice_created = frappe.db.get_values("Purchase Order Reference", {"purchase_order": i.purchase_order}, ["parent"])
        po_invoice_created = [x for x in po_invoice_created if x[0] != doc.name]
        if po_invoice_created:
            ids = [x[0] for x in po_invoice_created]
            all_po_invoices = ", ".join(ids[:-1]) + " and " + ids[-1] if len(ids) > 1 else ids[0]
            sentence = "The below Purchase Order data is repeated in these PO Invoice Acknowldegement: " + all_po_invoices
            frappe.throw(sentence)

# REVIEW FIX (security): nothing calls this from a screen or script; not callable from the browser.
# @frappe.whitelist()
def get_allowed_roles():
    try:
        settings = frappe.get_single("Accounting Settings")
        roles = [
            row.role for row in settings.table_vuab
            if row.required
        ]
        return roles
    except Exception:
        return []
        
# REVIEW FIX (security): nothing calls this from a screen or script; not callable from the browser.
# @frappe.whitelist()
def lock_document(doctype, docname):
    doc = frappe.get_doc(doctype, docname)
    for row in doc.po_acknowledgement:
        po = frappe.get_doc("Purchase Order", row.purchase_order)

        existing_pi = frappe.db.exists(
            "Purchase Invoice Item",
            {"purchase_order": po.name}
        )
        if existing_pi:
            frappe.msgprint(f"Purchase Invoice already exists for PO {po.name}.")
            return False
            
    for row in doc.po_acknowledgement:
        if row.purchase_order:
            # An invoice used to be built by hand here and then replaced by the
            # line below before it was ever used. Only the line below is kept.
            pi = make_purchase_invoice(po.name)
            pi.insert(ignore_permissions=True)
            doc.append("pi_acknowledgement", {
            "purchase_order": po.name,
            "purchase_invoice": pi.name
            })
            doc.save()
    doc.db_set("acknowledgement", 1)
    user = frappe.session.user
    doc.db_set("acknowledged_by", user)
    return True