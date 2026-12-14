# Copyright (c) 2026, Mkan and contributors
# License: GNU General Public License v3. See license.txt

from erpnext.accounts.report.utils import validate_date_range
from erpnext.stock.report.stock_balance.stock_balance import StockBalanceReport


def execute(filters=None):
	validate_date_range(filters)

	return CustomStockBalanceReport(filters).run()


class CustomStockBalanceReport(StockBalanceReport):
	"""Standard Stock Balance report with an extra "Active Items Only" filter."""

	def apply_items_filters(self, query, item_table) -> str:
		# The standard report applies this to both the Stock Ledger Entry query and the
		# Stock Closing Balance (opening) query, so disabled items drop out of both.
		query = super().apply_items_filters(query, item_table)

		if self.filters.get("active_items_only"):
			query = query.where(item_table.disabled == 0)

		return query
