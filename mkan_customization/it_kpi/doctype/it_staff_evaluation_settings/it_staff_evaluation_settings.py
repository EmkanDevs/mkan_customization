import frappe
from frappe import _
from frappe.model.document import Document


class ITStaffEvaluationSettings(Document):
	def validate(self):
		if self.send_weekly_email and not self.email_recipients():
			frappe.throw(_("Add at least one enabled user to Send To before turning on the weekly email."))

	def active_questions(self):
		return [q.question for q in self.questions if q.is_active]

	def email_recipients(self):
		"""Email addresses of the chosen users. A user disabled later stops getting the email."""
		users = [row.user for row in self.weekly_email_recipients]
		if not users:
			return []
		return frappe.get_all("User", filters={"name": ("in", users), "enabled": 1}, pluck="email", distinct=True)
