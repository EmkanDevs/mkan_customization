import re

import frappe
from frappe import _

def validate_stock_blanket_exclusivity(doc, method):
    if doc.is_stock_item and doc.blanket_order_po_exemption:
        frappe.throw(
            _("You can only enable either <b>Maintain Stock</b> or <b>Blanket Order PO Exemption</b>, not both."),
            title=_("Invalid Selection")
        )



def set_item_naming(doc, method=None):
    l1 = (doc.custom_abbreviation_l1 or "").strip()
    l2 = (doc.custom_abbreviation_l2 or "").strip()
    l3 = (doc.custom_abbreviation_l3 or "").strip()
    abbr = (doc.custom_abbreviation or "").strip()

    if not all([l1, l2, l3, abbr]):
        frappe.throw(
            _("Cannot generate Item Code because one or more abbreviations are missing."),
            title=_("Missing Abbreviation")
        )

    prefix = f"{l1}-{l2}-{l3}-{abbr}-"

    # Data Import: keep the code given in the file. Rows are inserted in file
    # order, so a new serial would put the item name on another item's code.
    if frappe.flags.in_import and is_code_of_group(doc.item_code, prefix):
        doc.item_code = doc.item_code.strip()
        return

    # Just set item_code — Item's autoname will copy this into doc.name
    # right after before_insert runs.
    doc.item_code = f"{prefix}{get_last_item_number(prefix) + 1:04d}"


def is_code_of_group(item_code, prefix):
    """True if item_code is the group prefix followed by a serial number only."""
    return bool(re.fullmatch(re.escape(prefix) + r"[0-9]+", (item_code or "").strip()))


def get_last_item_number(prefix):
    """Return the highest serial used for the prefix, 0 if there is none.

    Compared as numbers, because old codes have 3 digits and new ones have 4:
    as text "001" sorts above "0002", which gave the same serial again.
    """
    like_prefix = prefix.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
    item_codes = frappe.db.sql(
        "SELECT name FROM `tabItem` WHERE name LIKE %s FOR UPDATE",
        (like_prefix + "%",),
        pluck=True,
    )
    return max(
        (int(code[len(prefix):]) for code in item_codes if is_code_of_group(code, prefix)),
        default=0,
    )
