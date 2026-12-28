"""Weekly email summary of the IT Staff Performance page.

It is off until someone turns it on and picks the recipients in IT Staff Evaluation Settings.
It covers the seven full days before the day it is sent. Evaluation scores are confidential and are never in it.
"""
import frappe
from frappe import _
from frappe.utils import add_days, formatdate, get_url, get_url_to_form, get_weekday, getdate, nowdate

from mkan_customization.it_kpi import scope
from mkan_customization.it_kpi.attention import Attention
from mkan_customization.it_kpi.overview import Overview
from mkan_customization.it_kpi.tasks import Tasks
from mkan_customization.it_kpi.tickets import Tickets

SETTINGS = "IT Staff Evaluation Settings"
TEMPLATE = "it_weekly_summary"
MAX_ROWS = 10


def send_if_due():
	"""Runs every morning (hooks.py). Sends once, on the chosen day."""
	settings = frappe.get_cached_doc(SETTINGS)
	today = getdate(nowdate())
	if not settings.send_weekly_email or get_weekday(today) != settings.weekly_email_day:
		return
	if settings.weekly_email_last_sent and getdate(settings.weekly_email_last_sent) == today:
		return
	recipients = settings.email_recipients()
	if not recipients:
		return
	summary = WeeklySummary()
	frappe.sendmail(recipients=recipients, subject=summary.subject(), template=TEMPLATE, args=summary.data())
	frappe.db.set_single_value(SETTINGS, "weekly_email_last_sent", today, update_modified=False)


@frappe.whitelist()
def preview():
	"""The email as it would look today, for the Preview button. Nothing is sent."""
	frappe.has_permission(SETTINGS, "read", throw=True)
	summary = WeeklySummary()
	html = frappe.render_template(f"templates/emails/{TEMPLATE}.html", summary.data())
	return {"subject": summary.subject(), "html": html}


class WeeklySummary:
	def __init__(self):
		today = nowdate()
		self.ctx = scope.resolve({"from_date": add_days(today, -7), "to_date": add_days(today, -1)})

	def subject(self):
		return _("IT weekly summary, {0}").format(self._period())

	def data(self):
		attention = Attention(self.ctx)
		overdue = attention.rows("overdue_tasks", MAX_ROWS)
		projects = Tasks(self.ctx).projects(MAX_ROWS, open_only=True)
		return {
			"period": self._period(),
			"activity": self._activity(),
			"waiting": self._waiting(attention, overdue["total"]),
			"overdue": self._with_links(overdue, "Task"),
			"projects": self._with_links(projects, "Project"),
			"page_url": get_url(f"/app/{scope.PAGE}"),
		}

	def _period(self):
		filters = self.ctx["filters"]
		return _("{0} to {1}").format(formatdate(filters.from_date, "d MMM"), formatdate(filters.to_date, "d MMM yyyy"))

	def _activity(self):
		"""What was done in the week, beside the week before."""
		cards, trends = Overview(self.ctx).compared_cards()
		labels = (("tickets_raised", _("Tickets raised")), ("tickets_closed", _("Tickets closed")),
			("tasks_started", _("Tasks started")), ("tasks_done", _("Tasks done")))
		return [{"label": label, "count": cards[key], "before": trends[key]["before"]} for key, label in labels]

	def _waiting(self, attention, overdue):
		"""What is open today."""
		tickets, tasks = Tickets(self.ctx).overview()["cards"], Tasks(self.ctx).overview()["cards"]
		return [
			{"label": _("Open tickets"), "count": tickets["open_now"]},
			{"label": _("Tickets with nobody assigned"), "count": attention.rows("unassigned_tickets", 1)["total"]},
			{"label": _("Open tasks"), "count": tasks["open_now"]},
			{"label": _("Overdue tasks"), "count": overdue},
		]

	@staticmethod
	def _with_links(page, doctype):
		for row in page["rows"]:
			row["url"] = get_url_to_form(doctype, row["name"])
		return {**page, "more": page["total"] - len(page["rows"])}
