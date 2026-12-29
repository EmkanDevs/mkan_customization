import frappe
from frappe import _
from frappe.utils import flt


def validate(doc, method=None):
	validate_balance_before_stock_type(doc)


def validate_balance_before_stock_type(doc):
	"""Allow an account to become account type 'Stock' only when its balance is 0."""
	if doc.account_type != "Stock":
		return

	before = doc.get_doc_before_save()
	if before and before.account_type == "Stock":
		return

	if doc.is_new():
		return

	balance = get_account_balance(doc)
	if flt(balance, 2):
		frappe.throw(
			_(
				"Account {0} cannot be set to Account Type {1} because its current balance is {2}. "
				"Bring the balance to 0 first."
			).format(
				frappe.bold(doc.name),
				frappe.bold(_("Stock")),
				frappe.bold(frappe.format_value(balance, {"fieldtype": "Currency"})),
			),
			title=_("Account Has Balance"),
		)


def get_account_balance(doc):
	"""Net debit minus credit (company currency) of all non-cancelled GL Entries,
	including child accounts when the account is a group."""
	result = frappe.db.sql(
		"""
		select sum(gle.debit) - sum(gle.credit)
		from `tabGL Entry` gle
		inner join `tabAccount` acc on acc.name = gle.account
		where gle.is_cancelled = 0
			and acc.lft >= %(lft)s and acc.rgt <= %(rgt)s
			and gle.company = %(company)s
		""",
		{"lft": doc.lft, "rgt": doc.rgt, "company": doc.company},
	)
	return flt(result[0][0]) if result else 0.0
