import frappe
from frappe.utils.user import get_users_with_role
from frappe.model.workflow import has_approval_access
from frappe.workflow.doctype.workflow_action.workflow_action import get_workflow_action_url

def get_users_next_action_data_for_workflow(transitions, doc):
	user_data_map = {}
	filtered_users = []
	@frappe.request_cache
	def user_has_permission(user: str) -> bool:
		from frappe.permissions import has_permission

		return has_permission(doctype=doc, user=user)

	for transition in transitions:
		users = get_users_with_role(transition.allowed)
		for user in users:
			# The old first branch (project check + workflow flag) appended the same
			# users as this condition, so it only added queries. Same users are picked.
			if has_approval_access(user, doc, transition) and user_has_permission(user):
				filtered_users.append(user)

		if doc.get("owner") in filtered_users and not transition.get("send_email_to_creator"):
			filtered_users.remove(doc.get("owner"))
		for user in filtered_users:
			if not user_data_map.get(user):
				user_data_map[user] = frappe._dict(
					{
						"possible_actions": [],
						"email": frappe.db.get_value("User", user, "email"),
					}
				)

			user_data_map[user].get("possible_actions").append(
				frappe._dict(
					{
						"action_name": transition.action,
						"action_link": get_workflow_action_url(transition.action, doc, user),
					}
				)
			)
	return user_data_map