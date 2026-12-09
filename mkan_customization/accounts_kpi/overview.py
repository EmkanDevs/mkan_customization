"""Dashboard cards and trend, and the one-row-per-accountant table of the Performance Report tab."""
from frappe.utils import add_days, date_diff

from mkan_customization.accounts_kpi.documents import Documents
from mkan_customization.accounts_kpi.evaluation_summary import EvaluationSummary
from mkan_customization.accounts_kpi.scope import full_names, users_in_scope
from mkan_customization.accounts_kpi.sources import SOURCES


class Overview:
	def __init__(self, ctx):
		self.ctx = ctx
		self.users = users_in_scope(ctx)
		self.documents = {s.key: Documents(ctx, s) for s in SOURCES}

	def data(self):
		return {
			"types": [self._type(s) for s in SOURCES],
			"trend": self._trend(),
		}

	def staff_rows(self):
		"""One row per accountant. The Performance Report tab and the export share this."""
		per_user = {key: docs.per_user() for key, docs in self.documents.items()}
		names = full_names(self.users)
		scores = EvaluationSummary(self.ctx).scores_by_user()
		rows = [self._staff_row(user, names[user], per_user, scores.get(user)) for user in self.users]
		return sorted(rows, key=lambda r: r["full_name"].lower())

	def _type(self, source):
		cards = self.documents[source.key].cards()
		return {"key": source.key, "docs": cards["docs"], "drafts": cards["drafts"], "amount": cards["amount"]}

	@staticmethod
	def _staff_row(user, full_name, per_user, eval_score):
		counts = {key: users.get(user, {"docs": 0, "drafts": 0, "amount": 0}) for key, users in per_user.items()}
		return {
			"user": user,
			"full_name": full_name,
			"eval_score": eval_score,
			"types": counts,
			"total_docs": sum(c["docs"] for c in counts.values()),
			"total_drafts": sum(c["drafts"] for c in counts.values()),
		}

	def _trend(self):
		"""One value per day for each document type, as counts and as amounts. Quiet days are zero."""
		days = self._days()
		daily = {s.key: self.documents[s.key].daily() for s in SOURCES}

		def series(index):
			return [
				{"name": s.title, "values": [daily[s.key].get(d, [0, 0])[index] for d in days]} for s in SOURCES
			]

		return {"dates": days, "documents": series(0), "amount": series(1)}

	def _days(self):
		filters = self.ctx["filters"]
		count = date_diff(filters.to_date, filters.from_date) + 1
		return [str(add_days(filters.from_date, i)) for i in range(count)]
