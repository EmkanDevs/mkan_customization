// The shape every document tab shares: cards, documents by status, a trend, documents by project, and the list.
// A tab is a small subclass that says what the cards, the project table and the list columns hold.
// A click on a status, a project or the first card sets what the list at the bottom shows, and the list says so.

const PPD_STATUS_COLOURS = {
	Draft: "navy", Pending: "amber", "Partially Ordered": "blue", Ordered: "green",
	"Partially Received": "teal", Received: "green", Stopped: "red",
	"To Receive and Bill": "blue", "To Receive": "amber", "To Bill": "purple", Completed: "green", Closed: "indigo", "On Hold": "amber",
	"Partly Billed": "amber", "Return Issued": "pink",
	Issued: "green", Transferred: "green", Delivered: "green",
};

class PpdDocumentView {
	// What a subclass must give: spec(), cards(c, previous), project_head(), project_cells(r), columns().
	// spec() is {title, note, dashboard, rows, measures, statuses, export}: the list title, the note line, the two server calls,
	// the trend measures, the statuses of the box above the list, and the server call that builds the Excel file.
	// Without `statuses` the list has no status box. Without `export` it has no Excel button.
	constructor({ parent, call, download }) {
		this.call = call; // (method, args) -> Promise. The page adds the filters.
		this.download = download; // (method, args) -> Promise. Saves the file the server builds. The page adds the filters.
		this.state = {};
		this.data = null;
		const spec = this.spec();
		this.statuses = spec.statuses || null;
		this.export_call = spec.export || null;
		this.downloading = false;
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
			fetch: (offset, limit, search) => this.call(spec.rows, { ...this.extra_args(), ...this.state, limit, offset, search }),
			empty_state: () => this.empty_state(),
		});
		this.$root.on("click", "[data-drill]", (e) => this.apply(PpdUi.read_drill(e.currentTarget), true));
		this.$root.on("click", ".ppd-drill-x", (e) => this.clear($(e.currentTarget).data("key")));
		this.$root.on("change", ".ppd-status-filter", (e) => this.set_status(e.target.value));
		this.$root.on("click", ".ppd-status-reset", () => this.set_status(""));
		this.$root.on("click", ".ppd-download", () => this.download_list());
	}

	// Called when the tab opens and after every filter change. A click on a status bar or a project does not survive it.
	load() {
		this.state = this.kept_state();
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
		return `<a href="${frappe.utils.get_form_link(doctype, name)}" target="_blank" rel="noopener"><b>${PpdDocumentView.breakable(name)}</b></a>`;
	}

	// An amended document is "PUR-ORD-2025-00394-2". In a cell that may wrap, it can break before the "-2", so the column
	// is as wide as a plain number. The plain part stays on one line. A cell with nowrap ignores the break.
	static breakable(name) {
		const [, base, amendment] = name.match(/^(.+-\d{4}-\d+)(-\d+)$/) || [null, name, ""];
		return `<span class="ppd-po-base">${PpdUi.esc(base)}</span>${amendment ? `<wbr>${PpdUi.esc(amendment)}` : ""}`;
	}

	static text(value) {
		return value ? PpdDocumentView.softwrap(value) : `<span class="text-muted">-</span>`;
	}

	// A name such as "FLOORING&FURNITURE" has no space, so it would hold its column wide. It may break after & / _ , or a dot.
	static softwrap(value) {
		return String(value).replace(/([&/_,.])(?=\S)/g, "$1\u200b").split("\u200b").map((part) => PpdUi.esc(part)).join("<wbr>");
	}

	// ---- what the list shows

	// A click on a project keeps the status of the box. A click that means "everything" (an empty drill) clears it.
	apply(drill, scroll = false) {
		this.state = Object.keys(drill).length ? { ...this.kept_state(), ...drill } : {};
		this.table.clear_search();
		this.refresh_table();
		if (scroll) this.table.$root[0].scrollIntoView({ behavior: "smooth", block: "start" });
	}

	clear(key) {
		delete this.state[key];
		this.refresh_table();
	}

	refresh_table() {
		this.show_actions();
		this.table.load(0);
		this.mark_cards();
	}

	show_actions() {
		this.table.set_actions(this.filter_boxes() + this.chips() + this.download_button());
	}

	// ---- the Excel file. It holds every row of the list for what is chosen now, not only the page in view.

	download_list() {
		if (this.downloading) return;
		this.downloading = true;
		this.show_actions();
		this.download(this.export_call, { ...this.extra_args(), ...this.state, search: this.table.query }).finally(() => {
			this.downloading = false;
			this.show_actions();
		});
	}

	download_button() {
		if (!this.export_call) return "";
		const label = this.downloading ? __("Preparing...") : __("Download Excel");
		return `<button class="btn btn-xs btn-default ppd-download" ${this.downloading ? "disabled" : ""}
			title="${__("Download every row of this list, with the filters you chose, as an Excel file")}">${PpdUi.icon("download", 14)} ${label}</button>`;
	}

	// ---- what a tab may change. By default nothing: no extra arguments for the list and file calls, one fixed list of
	// statuses, and only the status box in the header of the list.

	extra_args() {
		return {};
	}

	filter_boxes() {
		return this.status_box();
	}

	status_list() {
		return this.statuses;
	}

	// ---- the status box above the list. It shows everything until a status is chosen.

	set_status(status) {
		if (status) this.state.status = status;
		else delete this.state.status;
		this.refresh_table();
	}

	// The box is the page's own choice, so it stays when the period or another page filter changes.
	// That matters: a finished request is often older than the default period.
	kept_state() {
		return this.statuses && this.state.status ? { status: this.state.status } : {};
	}

	status_box() {
		if (!this.statuses) return "";
		const current = this.state.status || "";
		// A status that came from a click on a bar is shown even if the box does not list it.
		const all = this.status_list();
		const listed = current && !all.includes(current) ? [...all, current] : all;
		const options = [["", "All Statuses"], ...listed.map((s) => [s, s])]
			.map(([value, label]) => `<option value="${PpdUi.esc(value)}" ${value === current ? "selected" : ""}>${PpdUi.esc(__(label))}</option>`)
			.join("");
		return `<select class="form-control ppd-status-filter ${current ? "ppd-filter-active" : ""}" aria-label="${__("Status")}">${options}</select>`;
	}

	// The shared empty box offers "Clear filters", which does not clear this box. Say what is set and how to undo it.
	empty_state() {
		if (!this.state.status) return null;
		return PpdUi.empty("Nothing with this status in this period", "Try a wider period, or choose another status.",
			`<a class="ppd-status-reset">${__("Show all statuses")}</a>`);
	}

	// One chip for each click that narrows the list. The cross removes just that one.
	chips() {
		const chip = (key, label) =>
			`<span class="it-chip">${PpdUi.esc(label)}<a class="ppd-drill-x it-chip-x" data-key="${key}" title="${__("Remove")}">&times;</a></span>`;
		const out = [];
		// A tab with the status box shows its status there, not as a chip too.
		if (this.state.status && !this.statuses) out.push(chip("status", `${__("Status")}: ${__(this.state.status)}`));
		if (this.state.project) out.push(chip("project", `${__("Project")}: ${this.project_name(this.state.project)}`));
		return out.length ? `<span style="float:right">${out.join(" ")}</span>` : "";
	}

	project_name(key) {
		const row = this.data && this.data.by_project.find((r) => r.key === key);
		return row ? row.label : key;
	}

	// The first card is active when the list shows every document.
	mark_cards() {
		PpdUi.mark_active(this.$root.find(".ppd-cards"), (drill) => this.shows(drill));
	}

	// An empty drill means everything. Another drill is shown when the list already holds those values.
	shows(drill) {
		const keys = Object.keys(drill);
		if (!keys.length) return !this.state.status && !this.state.project;
		return keys.every((key) => this.state[key] === drill[key]);
	}
}
