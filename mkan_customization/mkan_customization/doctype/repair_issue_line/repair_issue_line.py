# Copyright (c) 2026, info@finbyz.tech and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class RepairIssueLine(Document):
	"""Private attribution of one Stock Entry Detail row to one automatic Asset Repair.

	Written only by mkan_customization.mkan_customization.asset_repair.
	The unique stock_entry_detail column makes a second attribution of the same row fail
	at database level, even under concurrent submissions.
	"""

	pass
