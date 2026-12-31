// Needs Attention tab: what is waiting now, and where the money of the period went.
// The waiting tiles and their list are here. The spend is in its own file. The Project Financial Summary is not here
// any more: it only holds what needs action, so the summary moved to the Performance Report tab (Meet-21112).

const PPD_ATTENTION_NOTE = "Waiting is a snapshot of now, so the period does not apply to it. A draft counts after 3 days, a request after 3 days with nothing ordered. A request is late when a line is past its Required By date and not fully received; its % Received is of those late lines. An order is late when its Required By date has passed and it is not fully received; its % Received is of its lines in your filters. Age is the days since the date shown. The Project, MR Requester, Item Group and Item filters and your project access still apply.";
const PPD_AGE_AMBER = 7; // days waiting from which the age turns amber
const PPD_AGE_RED = 30; // and red
const PPD_TILE_ICONS = { mr_waiting: "clock", mr_late: "alert", po_late: "alert", pr_unbilled: "money", mr_draft: "doc", po_draft: "doc", pr_draft: "doc" };

class PpdAttention {
	constructor({ parent, call }) {
		this.call = call; // (method, args) -> Promise. The page adds the filters.
		this.kind = null;
		this.$root = $(`
			<div>
				<div class="pu-note text-muted">${PpdUi.esc(__(PPD_ATTENTION_NOTE))}</div>
				<div class="kpi-box"><div class="kpi-box-title">${__("Waiting Now")}</div><div class="kpi-cards ppd-waiting"></div></div>
			</div>`).appendTo(parent);
		this.table = new PpdPagedTable({
			parent: this.$root,
			title: "Waiting Documents",
			columns: this.columns(),
			fetch: (offset, limit, search) => this.call("get_attention_rows", { kind: this.kind, limit, offset, search }),
		});
		this.spend = new PpdSpend({ parent: this.$root, call });
		this.$root.on("click", ".ppd-waiting [data-drill]", (e) => this.set_kind(PpdUi.read_drill(e.currentTarget).kind, true));
		this.$root.on("click", ".ppd-kind", (e) => this.set_kind($(e.currentTarget).data("kind") || null));
	}

	// Called when the tab opens and after every filter change.
	load() {
		this.kind = null;
		this.table.clear_search();
		const token = (this.token = (this.token || 0) + 1);
		this.$root.find(".ppd-waiting").html(PpdUi.skeleton(6));
		this.call("get_attention").then((tiles) => {
			if (token !== this.token) return;
			this.titles = Object.fromEntries(tiles.map((t) => [t.kind, t.title]));
			this.$root.find(".ppd-waiting").html(tiles.map((t) => this.tile(t)).join(""));
			this.mark_tiles();
		});
		this.refresh_table();
		this.spend.load();
	}

	// A count, what the documents are worth, and a click that lists them.
	tile(t) {
		const worth = `<div class="pu-card-foot"><b>${PpdUi.money(t.amount, 0)}</b></div>`;
		return PpdUi.stat(t.title, t.count, __(t.sub), t.colour, { kind: t.kind }, PPD_TILE_ICONS[t.kind] || "doc", worth);
	}

	set_kind(kind, scroll = false) {
		this.kind = kind;
		this.table.clear_search();
		this.refresh_table();
		this.mark_tiles();
		if (scroll) this.table.$root[0].scrollIntoView({ behavior: "smooth", block: "start" });
	}

	refresh_table() {
		const all = `<a class="ppd-kind btn btn-xs ${this.kind ? "btn-default" : "btn-primary"}" data-kind="">${__("All waiting")}</a>`;
		const one = this.kind ? ` <span class="it-chip">${PpdUi.esc(__((this.titles || {})[this.kind] || this.kind))}<a class="ppd-kind it-chip-x" data-kind="" title="${__("Remove")}">&times;</a></span>` : "";
		this.table.set_actions(`<span style="float:right">${one} ${all}</span>`);
		this.table.load(0);
	}

	mark_tiles() {
		PpdUi.mark_active(this.$root.find(".ppd-waiting"), (d) => d.kind === this.kind);
	}

	columns() {
		const view = PpdDocumentView;
		return [
			{ label: "Issue", cell: (r) => PpdUi.esc(__(r.label)) },
			{ label: "Document", nowrap: true, cell: (r) => view.open_link(r.doctype, r.name) },
			{ label: "Supplier", cell: (r) => view.text(r.party) },
			{ label: "Requester", cell: (r) => PpdUi.person(r.requester) },
			{ label: "Project", cell: (r) => view.text(r.project_name) },
			{ label: "Since", nowrap: true, cell: (r) => PpdUi.date(r.since) },
			{ label: "Age (days)", num: true, cell: (r) => this.age(r.age_days) },
			// Only the late kinds say how much arrived; for the others a dash, as the lists of the tabs do for no value.
			{ label: "% Received", num: true, nowrap: true, cell: (r) => (r.received_pct == null ? `<span class="text-muted">-</span>` : `${r.received_pct}%`) },
			{ label: "Amount", num: true, cell: (r) => PpdUi.money(r.amount) },
		];
	}

	// The longer a document waits, the louder the number.
	age(days) {
		const level = days >= PPD_AGE_RED ? "red" : days >= PPD_AGE_AMBER ? "amber" : "";
		return `<span class="ppd-age ${level ? `ppd-age-${level}` : ""}">${days}</span>`;
	}
}
