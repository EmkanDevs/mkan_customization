// A table that loads one page at a time from the server, with a search box and a pager.

class PpdPagedTable {
	// `fetch(offset, limit, search)` returns a promise of {total, rows}.
	// Each column is {label, num, nowrap, cell(row) -> html}. A number or date should not break over two lines.
	// `searchable: false` leaves the search box out, for a list the server cannot search.
	// `sizes` are the page sizes offered. A list whose server caps a page must not offer more than the cap.
	// `empty_state()` may return the html of an empty list (when no search is set), or null for the usual one.
	constructor({ parent, title, columns, fetch, searchable = true, sizes = [10, 25, 50, 100], empty_state = null }) {
		this.columns = columns;
		this.fetch = fetch;
		this.sizes = sizes;
		this.empty_state = empty_state;
		this.size = 10;
		this.offset = 0;
		this.query = "";
		this.$root = $(`
			<div class="kpi-box">
				<div class="kpi-box-title"><span class="it-title">${__(title)}</span>${searchable ? this.search_box() : ""}<span class="it-actions"></span></div>
				<div class="kpi-scroll it-body"></div>
				<div class="kpi-pager"></div>
			</div>`).appendTo(parent);
		this.bind_search();
		this.$root.on("change", ".kpi-size", (e) => this.set_size(+e.target.value));
		this.$root.on("click", ".kpi-prev", () => this.load(this.offset - this.size));
		this.$root.on("click", ".kpi-next", () => this.load(this.offset + this.size));
	}

	search_box() {
		return `<span class="it-search-wrap">
			<svg class="it-search-icon" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor"
				stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="8"></circle><line x1="21" y1="21" x2="16.65" y2="16.65"></line></svg>
			<input type="text" class="it-search" placeholder="${__("Search records...")}" autocomplete="off" maxlength="120">
			<a class="it-search-clear" title="${__("Clear search")}">&times;</a>
		</span>`;
	}

	// Typing searches after a short pause. Escape or the cross clears the box.
	bind_search() {
		const run = frappe.utils.debounce((text) => this.set_search(text), 300);
		this.$root.on("input", ".it-search", (e) => run(e.target.value));
		// Do not return the comparison: jQuery treats a returned false as preventDefault, which blocks typing.
		this.$root.on("keydown", ".it-search", (e) => {
			if (e.key === "Escape") this.clear_search(true);
		});
		this.$root.on("click", ".it-search-clear, .it-search-reset", () => this.clear_search(true));
	}

	set_search(text) {
		const query = text.trim();
		if (query === this.query) return;
		this.query = query;
		this.$root.find(".it-search-wrap").toggleClass("has-text", !!query);
		this.load(0);
	}

	// Views call this with no argument when the list changes under it, and reload themselves afterwards.
	clear_search(reload = false) {
		const had_text = !!this.query || !!this.$root.find(".it-search").val();
		this.query = "";
		this.$root.find(".it-search").val("");
		this.$root.find(".it-search-wrap").removeClass("has-text");
		if (reload && had_text) this.load(0);
	}

	set_actions(html) {
		this.$root.find(".it-actions").html(html);
	}

	load(offset = 0) {
		this.offset = Math.max(0, offset);
		// Until the first page arrives the box would be blank. Later pages keep the old rows in view.
		const $body = this.$root.find(".it-body");
		if (!$body.find("table").length) $body.html(PpdUi.skeleton(1));
		const token = (this.token = (this.token || 0) + 1);
		this.fetch(this.offset, this.size, this.query).then((data) => {
			if (token === this.token) this.render(data);
		});
	}

	render(data) {
		const head = this.columns.map((c) => [c.label, c.num]);
		const body = data.rows.map((r) => `<tr>${this.columns.map((c) => `<td class="${[c.num && "num", c.nowrap && "ppd-nowrap"].filter(Boolean).join(" ")}">${c.cell(r)}</td>`).join("")}</tr>`);
		const nothing = !body.length && this.query;
		const own = !body.length && !this.query && this.empty_state && this.empty_state();
		this.$root.find(".it-body").html(nothing
			? PpdUi.empty("No records match your search", "Check the spelling, or try fewer words.",
				`<a class="it-search-reset">${__("Clear search")}</a>`)
			: own || PpdUi.table(head, body));
		this.render_pager(data.total);
	}

	render_pager(total) {
		const pages = Math.max(1, Math.ceil(total / this.size));
		const page = Math.floor(this.offset / this.size) + 1;
		const from = total ? this.offset + 1 : 0;
		const to = Math.min(this.offset + this.size, total);
		const sizes = this.sizes.map((n) => `<option ${n === this.size ? "selected" : ""}>${n}</option>`).join("");
		this.$root.find(".kpi-pager").html(`
			<span></span>
			<span class="kpi-pager-ctl">
				<span class="text-muted">${from}-${to} ${__("of")} ${total}</span>
				<select class="kpi-size form-control input-xs">${sizes}</select>
				<button class="btn btn-xs btn-default kpi-prev" ${page <= 1 ? "disabled" : ""}>&lsaquo; ${__("Prev")}</button>
				<b>${__("Page")} ${page} ${__("of")} ${pages}</b>
				<button class="btn btn-xs btn-default kpi-next" ${page >= pages ? "disabled" : ""}>${__("Next")} &rsaquo;</button>
			</span>`);
	}

	set_size(size) {
		this.size = size;
		this.load(0);
	}
}
