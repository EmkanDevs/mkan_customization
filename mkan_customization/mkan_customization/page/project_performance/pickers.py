"""Link queries for the Item Group and Item filters of the Project Performance page.

The standard Link search needs read permission on Item, and a project manager often has none.
Item and group names are not project data, and every request line shows them, so these queries list them
for anyone who may open the page.
"""
import frappe

from mkan_customization.mkan_customization.page.project_performance import scope


@frappe.whitelist()
def get_item_groups_query(doctype, txt, searchfield, start, page_len, filters, as_dict=False):
	"""Every Item Group, with its parent as a hint. A parent group stands for its whole branch."""
	scope.resolve({})
	return frappe.db.sql(
		"""
		SELECT name, parent_item_group FROM `tabItem Group`
		WHERE name LIKE %(txt)s
		ORDER BY name
		LIMIT %(start)s, %(page_len)s
		""",
		{"txt": f"%{txt}%", "start": int(start), "page_len": int(page_len)},
		as_dict=as_dict,
	)


@frappe.whitelist()
def get_items_query(doctype, txt, searchfield, start, page_len, filters, as_dict=False):
	"""Items by code or name. When an Item Group is picked, only the items in that group and the groups under it."""
	scope.resolve({})
	picked = frappe.parse_json(filters).get("item_group") if filters else None
	_, groups = scope.item_group_branch(picked)
	return frappe.db.sql(
		f"""
		SELECT it.name, it.item_name FROM `tabItem` it
		WHERE (it.name LIKE %(txt)s OR it.item_name LIKE %(txt)s)
			{"AND it.item_group IN %(groups)s" if groups else ""}
		ORDER BY it.item_name
		LIMIT %(start)s, %(page_len)s
		""",
		{"txt": f"%{txt}%", "start": int(start), "page_len": int(page_len), "groups": tuple(groups)},
		as_dict=as_dict,
	)
