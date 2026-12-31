// The Project Financial Summary block of the Performance Report tab: one row per project, against its budget.
// The figures come from the standard Project Financial Summary page, and a click on a project opens its budget detail.

const PPD_FINANCE_NOTE = "One row per project with a request, order or receipt in the period. Budget and expense are project-to-date, like the Project Financial Summary page, so the period only picks the projects. Click a project for its budget detail.";
const PPD_FINANCE_MANAGER = " You see the projects you have access to. The contract value is shown to finance users only.";
const PPD_FLAGS = { over: ["red", "Over Budget"], near: ["amber", "Near Limit"], none: ["slate", "No Budget"], ok: ["green", "Within Budget"] };
const PPD_FIGURE_CHUNK = 3; // projects in one call for the figures
const PPD_FIGURE_CALLS = 4; // calls at once, about the number of web workers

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
			sizes: [10, 25, 50], // the server gives at most 50 rows a page
			fetch: (offset, limit) => this.fetch(offset, limit),
		});
		this.$note = $(`<div class="pu-note text-muted ppd-finance-note"></div>`).appendTo(this.$root);
		this.$root.on("click", ".ppd-project-detail", (e) => this.detail.open($(e.currentTarget).attr("data-project")));
	}

	load() {
		this.table.load(0);
	}

	// The list of projects comes first and is quick. The figures of a project cost a Profit and Loss report, so they
	// are asked for in small calls that run side by side, and each row fills in as its answer comes.
	// A user who may not read financial reports gets one sentence instead of a table.
	fetch(offset, limit) {
		const token = (this.fill_token = (this.fill_token || 0) + 1); // a newer page or filter stops the older fill
		return this.call("get_financial_rows", { limit, offset, with_figures: 0 }).then((data) => {
			this.data = data;
			this.table.columns = this.columns();
			this.table.$root.toggle(data.allowed);
			this.$root.find(".pu-note").first().toggle(data.allowed).text(this.note());
			this.$note.text(data.allowed ? this.left_out(data.left_out) : __("The Project Financial Summary is shown to users who may read financial reports."));
			if (data.allowed && token === this.fill_token) this.fill(data, token);
			return data;
		});
	}

	// The list already carries the figures the server kept (a row with a flag). Only the other rows are asked for.
	fill(data, token) {
		data.rows.forEach((r) => (r.pending = !r.flag));
		const missing = data.rows.filter((r) => r.pending);
		const parts = [];
		for (let i = 0; i < missing.length; i += PPD_FIGURE_CHUNK) parts.push(missing.slice(i, i + PPD_FIGURE_CHUNK));
		const next = () => {
			const part = parts.shift();
			if (!part || token !== this.fill_token) return;
			return this.call("get_financial_figures", { projects: part.map((r) => r.project) }, true)
				.then((res) => part.forEach((r) => Object.assign(r, res.figures[r.project])))
				.catch(() => {}) // Frappe shows the error; these rows stay without figures
				.then(() => {
					part.forEach((r) => (r.pending = false));
					if (token === this.fill_token) this.table.render(data);
					return next();
				});
		};
		// Count first: each call takes a part off the list, so the length changes while the loop runs.
		const at_once = Math.min(PPD_FIGURE_CALLS, parts.length);
		for (let i = 0; i < at_once; i++) next();
	}

	note() {
		// The server keeps the figures of a project for a short time, because each one costs a full Profit and Loss report.
		const fresh = this.data.cache_minutes ? " " + __("Figures can be up to {0} minutes old.", [this.data.cache_minutes]) : "";
		return __(PPD_FINANCE_NOTE) + (this.data.level === "manager" ? __(PPD_FINANCE_MANAGER) : "") + fresh;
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
		// A grey bar until the figures of the row arrive.
		const later = (cell) => (r) => (r.pending ? `<span class="ppd-pending"></span>` : cell(r));
		const contract = { label: "Contract Value", num: true, cell: later((r) => money(r.contract_value)) };
		return [
			{ label: "Project", cell: (r) => this.link(r) },
			{ label: "Documents", num: true, cell: (r) => r.docs },
			...(this.data.level === "manager" ? [] : [contract]),
			{ label: "Approved Budget", num: true, cell: later((r) => money(r.budget || null)) },
			{ label: "Actual Expense", num: true, cell: later((r) => money(r.expense)) },
			{ label: "Budget Used", num: true, cell: later((r) => this.used(r)) },
			{ label: "Left", num: true, cell: later((r) => (r.budget ? this.left(r.budget - r.expense) : money(null))) },
			{ label: "Status", cell: later((r) => this.flag(r.flag)) },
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
		// No key means the figures of this row did not load. Say nothing, rather than "Within Budget".
		if (!key) return `<span class="text-muted">-</span>`;
		const [colour, label] = PPD_FLAGS[key] || PPD_FLAGS.ok;
		return `<span class="kpi-pill kpi-pill-${colour}">${__(label)}</span>`;
	}
}
