"""Compares the period cards with the same stretch of time before the period.

A named period moves back by its own unit, so 1 to 26 December is compared with 1 to 26 November, and a week
starts on the same weekday. Any other range is compared with the same number of days right before it.
"""
import frappe
from frappe.utils import add_days, add_months, date_diff

WEEK = "This Week"
MONTHS = {"This Month": 1, "This Quarter": 3, "This Half Year": 6, "This Year": 12}


def previous_ctx(ctx):
	"""The same scope and filters, for the period before."""
	filters = frappe._dict(ctx["filters"])
	filters.from_date, filters.to_date = previous_range(filters)
	return {**ctx, "filters": filters}


def previous_range(filters):
	from_date, to_date, period = filters.from_date, filters.to_date, filters.get("period")
	if period in MONTHS:
		return tuple(str(add_months(day, -MONTHS[period])) for day in (from_date, to_date))
	days = 7 if period == WEEK else date_diff(to_date, from_date) + 1
	return tuple(str(add_days(day, -days)) for day in (from_date, to_date))


def changes(now, before):
	"""Map each number to {"before", "percent"}. There is no percent when the earlier number is 0."""
	return {
		key: {"before": before[key], "percent": round((now[key] - before[key]) * 100 / before[key]) if before[key] else None}
		for key in before
	}
