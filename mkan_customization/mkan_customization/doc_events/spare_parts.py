import frappe

SPARE_PARTS_GROUP = "SPARE PARTS"
OVERRIDE_ROLES = ("System Manager", "Procurement Manager")


def set_is_spare_parts(doc, method=None):
	"""Set Is Spare Parts from the items, unless an authorized user set it by hand."""
	if can_override_spare_parts():
		if doc.custom_is_spare_parts_manual:
			return
	elif keep_previous_manual_value(doc):
		return

	doc.custom_is_spare_parts = int(has_spare_parts_item(doc.items))


def can_override_spare_parts():
	return bool(set(OVERRIDE_ROLES) & set(frappe.get_roles()))


def keep_previous_manual_value(doc):
	"""Discard edits from users without an override role.

	Return True when an earlier manual value must stay as it is.
	"""
	before = doc.get_doc_before_save()
	doc.custom_is_spare_parts_manual = before.custom_is_spare_parts_manual if before else 0
	if not doc.custom_is_spare_parts_manual:
		return False

	doc.custom_is_spare_parts = before.custom_is_spare_parts
	return True


def has_spare_parts_item(items):
	"""Return True when the Item Group of any item is SPARE PARTS or a group under it.

	The Item Group is read from the Item master, so items with or without
	the L1/L2/L3 fields are both covered.
	"""
	item_codes = list({row.item_code for row in items if row.item_code})
	if not item_codes:
		return False

	spare_parts = frappe.db.get_value("Item Group", SPARE_PARTS_GROUP, ["lft", "rgt"], as_dict=True)
	if not spare_parts:
		return False

	item_groups = frappe.get_all(
		"Item", filters={"name": ["in", item_codes]}, pluck="item_group", distinct=True
	)
	if not item_groups:
		return False

	return bool(
		frappe.db.exists(
			"Item Group",
			{
				"name": ["in", item_groups],
				"lft": [">=", spare_parts.lft],
				"rgt": ["<=", spare_parts.rgt],
			},
		)
	)
