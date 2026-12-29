// The Project Financial Summary block of the Needs Attention tab: one row per project, against its budget.
// The figures come from the standard Project Financial Summary page, and a click on a project opens its budget detail.

const PPD_FINANCE_NOTE = "One row per project with a request, order or receipt in the period. Budget and expense are project-to-date, like the Project Financial Summary page, so the period only picks the projects. Click a project for its budget detail.";
const PPD_FINANCE_MANAGER = " You see the projects you have access to. The contract value is shown to finance users only.";
const PPD_FLAGS = { over: ["red", "Over Budget"], near: ["amber", "Near Limit"], none: ["slate", "No Budget"], ok: ["green", "Within Budget"] };

class PpdFinancial {
	constructor({ parent, call }) {
		this.call = call;
		this.data = { level: "finance" };
		this.detail = new PpdProjectDetail({ call });
		this.$root = $(`<div class="ppd-finance"><div class="pu-note text-muted">${PpdUi.esc(__(PPD_FINANCE_NOTE))}</div></div>`).appendTo(parent);
		this.table = new PpdPagedTable({
			parent: this.$root,
			title: "Project Financial Summary",
			columns: this.columns(),
			searchable: false,
			fetch: (offset, limit) => this.fetch(offset, limit),
		});
		this.$note = $(`<div class="pu-note text-muted ppd-finance-note"></div>`).appendTo(this.$root);
		this.$root.on("click", ".ppd-project-detail", (e) => this.detail.open($(e.currentTarget).attr("data-project")));
	}

	load() {
		this.table.load(0);
	}

	// A user who may not read financial reports gets one sentence instead of a table.
	fetch(offset, limit) {
		return this.call("get_financial_rows", { limit, offset }).then((data) => {
			this.data = data;
			this.table.columns = this.columns();
			this.table.$root.toggle(data.allowed);
			this.$root.find(".pu-note").first().toggle(data.allowed).text(this.note());
			this.$note.text(data.allowed ? this.left_out(data.left_out) : __("The Project Financial Summary is shown to users who may read financial reports."));
			return data;
		});
	}

	note() {
		return __(PPD_FINANCE_NOTE) + (this.data.level === "manager" ? __(PPD_FINANCE_MANAGER) : "");
	}

	left_out(count) {
		return count ? __("{0} project codes on documents have no Project record, so they are left out.", [count]) : "";
	}

	// A click opens the budget detail of the project. The full page, where the user may open it, is linked from there.
	link(r) {
		return `<a class="ppd-project-detail" data-project="${PpdUi.esc(r.project)}" title="${__("Budget detail")}">${PpdUi.esc(r.project_name)}</a>`;
	}

	columns() {
		const money = (v) => (v == null ? `<span class="text-muted">-</span>` : PpdUi.money(v, 0));
		const contract = { label: "Contract Value", num: true, cell: (r) => money(r.contract_value) };
		return [
			{ label: "Project", cell: (r) => this.link(r) },
			{ label: "Documents", num: true, cell: (r) => r.docs },
			...(this.data.level === "manager" ? [] : [contract]),
			{ label: "Approved Budget", num: true, cell: (r) => money(r.budget || null) },
			{ label: "Actual Expense", num: true, cell: (r) => money(r.expense) },
			{ label: "Budget Used", num: true, cell: (r) => this.used(r) },
			{ label: "Left", num: true, cell: (r) => (r.budget ? this.left(r.budget - r.expense) : money(null)) },
			{ label: "Status", cell: (r) => this.flag(r.flag) },
		];
	}

	used(r) {
		return r.usage_percent == null ? `<span class="text-muted">-</span>` : `<span class="ppd-age ${r.flag === "over" ? "ppd-age-red" : r.flag === "near" ? "ppd-age-amber" : ""}">${r.usage_percent}%</span>`;
	}

	// A negative amount left is an overspend, so it is red.
	left(value) {
		// The sign goes in front of the whole amount, or the Arabic currency sign pulls it to the wrong side.
		return `<span class="${value < 0 ? "ppd-age-red" : ""}">${value < 0 ? "-" : ""}${PpdUi.money(Math.abs(value), 0)}</span>`;
	}

	flag(key) {
		const [colour, label] = PPD_FLAGS[key] || PPD_FLAGS.ok;
		return `<span class="kpi-pill kpi-pill-${colour}">${__(label)}</span>`;
	}
}
