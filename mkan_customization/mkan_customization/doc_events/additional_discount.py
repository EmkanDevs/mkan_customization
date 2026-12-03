"""Store a typed Additional Discount Amount on a Purchase Order as a percentage.

ERPNext copies a fixed Additional Discount Amount from a PO to the first partial
Purchase Receipt in full, and gives later receipts only what is left. A percentage
is recalculated on every receipt and invoice, so each one gets its share by value.
The percentage is stored with 9 decimals so the amount stays exact. The field keeps
the site precision for display; Frappe and ERPNext do not round this header field
on save, only when a user types into it.
"""

import frappe
from frappe.utils import flt

PERCENTAGE_PRECISION = 9


def set_percentage_from_discount_amount(doc, method=None):
	if not needs_percentage(doc):
		return

	discount_amount = flt(doc.discount_amount)
	base = get_total_before_discount(doc)
	if not base:
		doc.discount_amount = discount_amount
		return

	doc.additional_discount_percentage = flt(discount_amount * 100 / base, PERCENTAGE_PRECISION)
	doc.calculate_taxes_and_totals()


def needs_percentage(doc):
	return (
		doc.docstatus == 0
		and doc.get("apply_discount_on")
		and flt(doc.get("discount_amount"))
		and not flt(doc.get("additional_discount_percentage"))
		and not doc.get("is_return")
	)


def get_total_before_discount(doc):
	"""Net Total or Grand Total with no additional discount, the base ERPNext uses for the percentage."""
	doc.discount_amount = 0
	doc.calculate_taxes_and_totals()
	return flt(doc.get(frappe.scrub(doc.apply_discount_on)))
