"""Tests for the Item Code made by set_item_naming.

Every test runs inside one database transaction that is rolled back, and commits
are blocked while the tests run, so no record is left on the site.

Run on a development site only:

    bench --site <dev-site> execute \
        mkan_customization.mkan_customization.doc_events.test_item.run
"""

import unittest
from unittest.mock import patch

import frappe

GROUP_ABBREVIATIONS = ("_TIN L1", "T1"), ("_TIN L2", "T2"), ("_TIN L3", "T3"), ("_TIN L4", "T4")
PREFIX = "T1-T2-T3-T4-"


def make_item_groups():
	parent = "All Item Groups"
	for name, abbreviation in GROUP_ABBREVIATIONS:
		group = frappe.new_doc("Item Group")
		group.item_group_name = name
		group.parent_item_group = parent
		group.is_group = name != "_TIN L4"
		group.custom_abbreviation = abbreviation
		group.insert(ignore_permissions=True)
		parent = name


def insert_item(item_name, item_code=None, in_import=False):
	item = frappe.new_doc("Item")
	item.update(
		{
			"item_code": item_code or f"{PREFIX}####",
			"item_name": item_name,
			"custom_item_group_l1": "_TIN L1",
			"custom_item_group_l2": "_TIN L2",
			"custom_item_group_l3": "_TIN L3",
			"item_group": "_TIN L4",
			"stock_uom": "Nos",
		}
	)
	with patch.dict(frappe.flags, {"in_import": in_import}):
		return item.insert(ignore_permissions=True)


class TestItemNaming(unittest.TestCase):
	def setUp(self):
		frappe.db.savepoint("item_naming_test")
		make_item_groups()

	def tearDown(self):
		frappe.db.rollback(save_point="item_naming_test")

	def test_import_keeps_file_codes_when_rows_are_out_of_order(self):
		rows = [(f"{PREFIX}{number:04d}", f"_TIN item {number}") for number in (3, 4, 1, 2)]
		for item_code, item_name in rows:
			insert_item(item_name, item_code, in_import=True)
		for item_code, item_name in rows:
			self.assertEqual(frappe.db.get_value("Item", item_code, "item_name"), item_name)

	def test_import_makes_serial_when_code_is_missing_or_of_another_group(self):
		self.assertEqual(insert_item("_TIN a", "", in_import=True).name, f"{PREFIX}0001")
		self.assertEqual(insert_item("_TIN b", "XX-YY-0009", in_import=True).name, f"{PREFIX}0002")

	def test_import_of_existing_code_is_refused(self):
		insert_item("_TIN a", f"{PREFIX}0001", in_import=True)
		with self.assertRaises(frappe.DuplicateEntryError):
			insert_item("_TIN b", f"{PREFIX}0001", in_import=True)

	def test_form_always_makes_next_serial(self):
		self.assertEqual(insert_item("_TIN a").name, f"{PREFIX}0001")
		self.assertEqual(insert_item("_TIN b", f"{PREFIX}0050").name, f"{PREFIX}0002")

	def test_serial_continues_after_three_digit_codes(self):
		insert_item("_TIN old", f"{PREFIX}001", in_import=True)
		self.assertEqual(insert_item("_TIN a").name, f"{PREFIX}0002")
		self.assertEqual(insert_item("_TIN b").name, f"{PREFIX}0003")


def run():
	frappe.set_user("Administrator")
	with (
		patch.object(frappe.db, "commit", lambda *args, **kwargs: None),
		patch("frappe.model.document.update_global_search", lambda doc: None),
		patch.dict(frappe.flags, {"in_test": True, "mute_emails": True}),
	):
		try:
			suite = unittest.TestLoader().loadTestsFromTestCase(TestItemNaming)
			result = unittest.TextTestRunner(verbosity=2).run(suite)
		finally:
			frappe.db.rollback()
	return result.wasSuccessful()
