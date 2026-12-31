import frappe
from frappe import _


def execute(filters=None):
    data = get_data(filters)
    columns = get_columns(get_tag_column_width(data))
    return columns, data


def get_columns(tag_width=140):
    return [
        {
            "label": _("Employee Number"),
            "fieldname": "custody_holder_id",
            "fieldtype": "Link",
            "options": "Employee",
            "width": 150
        },
        {
            "label": _("Employee Full Name"),
            "fieldname": "custody_holder_name",
            "fieldtype": "Data",
            "width": 180
        },
        {
            "label": _("Department"),
            "fieldname": "department",
            "fieldtype": "Data",
            "width": 150
        },
        {
            "label": _("Designation"),
            "fieldname": "designation",
            "fieldtype": "Data",
            "width": 150
        },
        {
            "label": _("Project"),
            "fieldname": "project",
            "fieldtype": "Link",
            "options": "Project",
            "width": 140
        },
        {
            "label": _("Item Code"),
            "fieldname": "item_code",
            "fieldtype": "Link",
            "options": "Item",
            "width": 140
        },
        {
            "label": _("Item Name"),
            "fieldname": "item_name",
            "fieldtype": "Data",
            "width": 180
        },
        {
            "label": _("Item Group"),
            "fieldname": "item_group",
            "fieldtype": "Data",
            "width": 140
        },
        {
            "label": _("Stock / Asset"),
            "fieldname": "stock_asset",
            "fieldtype": "Data",
            "width": 120
        },
        {
            "label": _("Tag Number"),
            "fieldname": "tag_number",
            "fieldtype": "Data",
            "width": tag_width
        },
        {
            "label": _("Balance Qty"),
            "fieldname": "balance_qty",
            "fieldtype": "Float",
            "width": 120
        }
    ]


def get_data(filters):

    conditions = ""

    if filters.get("custody_holder_id"):
        conditions += " AND elr.custody_holder_id = %(custody_holder_id)s"

    if filters.get("project"):
        conditions += " AND eli.project = %(project)s"

    if filters.get("transaction_type"):
        conditions += " AND elr.transaction_type = %(transaction_type)s"

    # ✅ Use COALESCE so whichever date field is filled gets checked
    date_conditions = ""
    if filters.get("from_date"):
        date_conditions += """
            AND COALESCE(elr.receiving_date, elr.return_date) >= %(from_date)s
        """

    if filters.get("to_date"):
        date_conditions += """
            AND COALESCE(elr.receiving_date, elr.return_date) <= %(to_date)s
        """

    records = frappe.db.sql(f"""
        SELECT
            elr.custody_holder_id,
            elr.custody_holder_name,
            emp.department,
            emp.designation,
            eli.project,
            eli.item_code,
            eli.item_name,
            eli.item_group,
            eli.fixed_asset,
            eli.tag_number,
            eli.quantity,
            elr.transaction_type

        FROM `tabEquipment Log Register` elr

        INNER JOIN `tabEquipment Log Item` eli
            ON eli.parent = elr.name

        LEFT JOIN `tabEmployee` emp
            ON emp.name = elr.custody_holder_id

        WHERE elr.docstatus = 1

        {conditions}
        {date_conditions}

        ORDER BY elr.custody_holder_id, eli.item_code, eli.tag_number

    """, filters, as_dict=1)

    balance_map = {}
    tag_balance_map = {}

    for row in records:

        if row.fixed_asset:
            # Each unique tag = separate physical asset
            key = (
                row.custody_holder_id,
                row.project,
                row.item_code,
                row.tag_number
            )

            if key not in balance_map:
                balance_map[key] = {
                    "custody_holder_id": row.custody_holder_id,
                    "custody_holder_name": row.custody_holder_name,
                    "department": row.department,
                    "designation": row.designation,
                    "project": row.project,
                    "item_code": row.item_code,
                    "item_name": row.item_name,
                    "item_group": row.item_group,
                    "stock_asset": "Asset",
                    "tag_number": row.tag_number,
                    "balance_qty": 0
                }

            if row.transaction_type == "Issue / Receiving":
                balance_map[key]["balance_qty"] += 1
            elif row.transaction_type == "Return":
                balance_map[key]["balance_qty"] -= 1

        else:
            # Stock: sum quantities
            key = (
                row.custody_holder_id,
                row.project,
                row.item_code
            )

            if key not in balance_map:
                balance_map[key] = {
                    "custody_holder_id": row.custody_holder_id,
                    "custody_holder_name": row.custody_holder_name,
                    "department": row.department,
                    "designation": row.designation,
                    "project": row.project,
                    "item_code": row.item_code,
                    "item_name": row.item_name,
                    "item_group": row.item_group,
                    "stock_asset": "Stock",
                    "tag_number": "",
                    "balance_qty": 0
                }

            if row.transaction_type == "Issue / Receiving":
                balance_map[key]["balance_qty"] += (row.quantity or 0)
            elif row.transaction_type == "Return":
                balance_map[key]["balance_qty"] -= (row.quantity or 0)

            add_tag_balance(tag_balance_map, key, row)

    final_data = []

    for key, value in balance_map.items():

        # Stock rows are grouped without tag, so collect the tags of the group
        if value["stock_asset"] == "Stock":
            value["tag_number"] = get_tag_numbers(
                tag_balance_map.get(key, {}), value["balance_qty"]
            )

        # Show only items currently with employee
        if filters.get("with_employee"):

            if value["balance_qty"] > 0:
                final_data.append(value)

        # Show all balances
        else:
            final_data.append(value)

    return final_data


def add_tag_balance(tag_balance_map, key, row):
    # Net quantity per tag, so a returned tag can be left out of the list
    if not row.tag_number:
        return

    tag_balance = tag_balance_map.setdefault(key, {})
    tag_balance.setdefault(row.tag_number, 0)

    if row.transaction_type == "Issue / Receiving":
        tag_balance[row.tag_number] += (row.quantity or 0)
    elif row.transaction_type == "Return":
        tag_balance[row.tag_number] -= (row.quantity or 0)


def get_tag_column_width(data):
    # Grow the column with the longest tag list; the cap keeps the table usable
    longest = max((len(row["tag_number"] or "") for row in data), default=0)
    return min(max(140, longest * 9 + 24), 500)


def get_tag_numbers(tag_balance, balance_qty):
    # Tags still with the employee. With nothing left (All Balances view), show every tag seen
    with_employee = [tag for tag, qty in tag_balance.items() if qty > 0]
    return ", ".join(with_employee if balance_qty > 0 else tag_balance)