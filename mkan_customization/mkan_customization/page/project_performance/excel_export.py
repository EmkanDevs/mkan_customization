"""A list of the page as an Excel file: one header row, then one row per document.

A tab says what its columns are (`export_columns` of its stats class). `export_list` gets the rows with the same
filters as the list on screen, so the file holds what the list holds, every page of it, not only the page in view.
"""
import re
from collections import namedtuple
from io import BytesIO

import frappe
import openpyxl
from frappe import _
from frappe.desk.utils import provide_binary_file
from frappe.utils import getdate
from frappe.utils.xlsxutils import ILLEGAL_CHARACTERS_RE, get_excel_date_format
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

# `value(row)` is a text, a number, or a date as text. `kind` picks the cell format. `width` is in characters.
Column = namedtuple("Column", "label value kind width", defaults=("text", None))

NUMBER_FORMATS = {"qty": "#,##0.00", "money": "#,##0.00", "percent": "0", "days": "0"}
DEFAULT_WIDTHS = {"text": 22, "date": 13, "qty": 15, "money": 16, "percent": 12, "days": 11}
HEADER_FILL = "1F2937"


def export_list(stats, status=None, project=None, search=None):
	"""Put the list of a tab in the response as an .xlsx file. `stats` is the tab's DocumentStats."""
	rows = stats.all_rows(status, project, search)
	if not rows:
		frappe.throw(_("There are no {0} to export for this selection.").format(_(stats.TITLE)))
	words = [*stats.export_words(), *([status] if status else [])]
	name = " ".join([_(stats.TITLE), *stats.export_range(), *(_file_word(w) for w in words)])
	provide_binary_file(name, "xlsx", _workbook(_(stats.TITLE), stats.export_columns(), rows))


def _workbook(title, columns, rows):
	wb = openpyxl.Workbook()
	ws = wb.active
	ws.title = re.sub(r"[\\/*?:\[\]]", " ", title)[:31]
	ws.append([_(c.label) for c in columns])
	_style_header(ws, columns)
	date_format = get_excel_date_format()[0]
	for line, row in enumerate(rows, start=2):
		for index, column in enumerate(columns, start=1):
			_fill(ws.cell(row=line, column=index), column, column.value(row), date_format)
	ws.freeze_panes = "A2"
	ws.auto_filter.ref = ws.dimensions
	out = BytesIO()
	wb.save(out)
	return out.getvalue()


def _style_header(ws, columns):
	for index, column in enumerate(columns, start=1):
		cell = ws.cell(row=1, column=index)
		cell.font = Font(bold=True, color="FFFFFF")
		cell.fill = PatternFill("solid", fgColor=HEADER_FILL)
		cell.alignment = Alignment(vertical="center", horizontal="left" if column.kind in ("text", "date") else "right")
		ws.column_dimensions[get_column_letter(index)].width = column.width or DEFAULT_WIDTHS[column.kind]
	ws.row_dimensions[1].height = 22


def _fill(cell, column, value, date_format):
	if column.kind == "date":
		cell.value = getdate(value) if value else None
		cell.number_format = date_format
	elif column.kind in NUMBER_FORMATS:
		cell.value = value
		cell.number_format = NUMBER_FORMATS[column.kind]
	else:
		text = ILLEGAL_CHARACTERS_RE.sub("", str(value or ""))
		cell.value = text or None
		# Names come from user input. Text that starts with "=" must stay text, never a formula.
		cell.data_type = "s"


def _file_word(text):
	"""A word for the file name: letters, digits, spaces and dashes only."""
	return re.sub(r"[^\w\- ]", "", str(text)).strip()
