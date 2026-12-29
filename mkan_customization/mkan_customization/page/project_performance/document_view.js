// The shape every document tab shares: cards, documents by status, a trend, documents by project, and the list.
// A tab is a small subclass that says what the cards, the project table and the list columns hold.
// A click on a status, a project or the first card sets what the list at the bottom shows, and the list says so.

const PPD_STATUS_COLOURS = {
	Draft: "navy", Pending: "amber", "Partially Ordered": "blue", Ordered: "green",
	"Partially Received": "teal", Received: "green", Stopped: "red",
	"To Receive and Bill": "blue", "To Receive": "amber", "To Bill": "purple", Completed: "green", Closed: "indigo", "On Hold": "amber",
	"Partly Billed": "amber", "Return Issued": "pink",
};

class PpdDocumentView {
	// What a subclass must give: spec(), cards(c, previous), project_head(), project_cells(r), columns().
	// spec() is {title, note, dashboard, rows, measures}: the list title, the note line, the two server calls, the trend measures.
	constructor({ parent, call }) {
		this.call = call; // (method, args) -> Promise. The page adds the filters.
		this.state = {};
		this.data = null;
		const spec = this.spec();
		this.$root = $(`
			<div>
				<div class="pu-note text-muted">${PpdUi.esc(__(spec.note))}</div>
				<div class="kpi-cards ppd-cards"></div>
				<div class="pu-compare-note text-muted"></div>
				<div class="kpi-grid-2">
					<div class="kpi-box"><div class="kpi-box-title">${__("By Status")}</div><div class="it-type-bars ppd-statuses"></div></div>
				</div>
				<div class="kpi-box"><div class="kpi-box-title">${__("By Project")}</div><div class="kpi-scroll ppd-projects"></div></div>
			</div>`).appendTo(parent);
		this.trend = new PpdTrend({ parent: this.$root.find(".kpi-grid-2"), title: "Trend", measures: spec.measures });
		this.table = new PpdPagedTable({
			parent: this.$root,
			title: spec.title,
			columns: this.columns(),
			fetch: (offset, limit, search) => this.call(spec.rows, { ...this.state, limit, offset, search }),
		});
		this.$root.on("click", "[data-drill]", (e) => this.apply(PpdUi.read_drill(e.currentTarget), true));
		this.$root.on("click", ".ppd-drill-x", (e) => this.clear($(e.currentTarget).data("key")));
	}

	// Called when the tab opens and after every filter change. A click on a status or project does not survive it.
	load() {
		this.state = {};
		this.table.clear_search();
		const token = (this.token = (this.token || 0) + 1);
		if (!this.data) this.$root.find(".ppd-cards").html(PpdUi.skeleton(5));
		this.call(this.spec().dashboard).then((data) => {
			if (token !== this.token) return;
			this.data = data;
			this.render(data);
		});
		this.refresh_table();
	}

	render({ cards, previous, statuses, trend, by_project }) {
		const range = `${PpdUi.date(previous.from_date)} ${__("to")} ${PpdUi.date(previous.to_date)}`;
		this.$root.find(".pu-compare-note").text(__("Arrows compare with the same number of days just before: {0}.", [range]));
		this.$root.find(".ppd-cards").html(this.cards(cards, previous, range).join(""));
		this.render_statuses(statuses);
		this.trend.render(trend);
		this.$root.find(".ppd-projects").html(this.project_table(by_project));
		this.mark_cards();
	}

	// The footer of a card: an arrow against the previous period.
	foot(range, now, before, shown) {
		return `<div class="pu-card-foot">${PpdUi.change(now, before, `${__("Previous period")} (${range}): ${shown}`)}</div>`;
	}

	// One bar per status, biggest first. A click lists the documents in that status.
	render_statuses(statuses) {
		const rows = statuses.map((s) => [s.label, s.docs, PPD_STATUS_COLOURS[s.label] || "navy", { status: s.label }]);
		this.$root.find(".ppd-statuses").html(rows.length ? PpdUi.bars(rows) : PpdUi.empty());
	}

	// One row per project. A click lists that project's documents.
	project_table(rows) {
		const body = rows.map((r) => `<tr>
			<td><a class="it-drill" ${PpdUi.drill_attr({ project: r.key })}>${PpdUi.esc(__(r.label))}</a></td>
			${this.project_cells(r).map((c) => `<td class="num">${c}</td>`).join("")}</tr>`);
		return PpdUi.table(this.project_head(), body);
	}

	// ---- helpers for the columns of a list

	static open_link(doctype, name) {
		return `<a href="${frappe.utils.get_form_link(doctype, name)}" target="_blank" rel="noopener"><b>${PpdUi.esc(name)}</b></a>`;
	}

	static text(value) {
		return value ? PpdUi.esc(value) : `<span class="text-muted">-</span>`;
	}

	// ---- what the list shows

	apply(drill, scroll = false) {
		this.state = { ...drill };
		this.table.clear_search();
		this.refresh_table();
		if (scroll) this.table.$root[0].scrollIntoView({ behavior: "smooth", block: "start" });
	}

	clear(key) {
		delete this.state[key];
		this.refresh_table();
	}

	refresh_table() {
		this.table.set_actions(this.chips());
		this.table.load(0);
		this.mark_cards();
	}

	// One chip for each click that narrows the list. The cross removes just that one.
	chips() {
		const chip = (key, label) =>
			`<span class="it-chip">${PpdUi.esc(label)}<a class="ppd-drill-x it-chip-x" data-key="${key}" title="${__("Remove")}">&times;</a></span>`;
		const out = [];
		if (this.state.status) out.push(chip("status", `${__("Status")}: ${__(this.state.status)}`));
		if (this.state.project) out.push(chip("project", `${__("Project")}: ${this.project_name(this.state.project)}`));
		return out.length ? `<span style="float:right">${out.join(" ")}</span>` : "";
	}

	project_name(key) {
		const row = this.data && this.data.by_project.find((r) => r.key === key);
		return row ? row.label : key;
	}

	// The first card is active when the list shows every document.
	mark_cards() {
		PpdUi.mark_active(this.$root.find(".ppd-cards"), () => !this.state.status && !this.state.project);
	}
}
