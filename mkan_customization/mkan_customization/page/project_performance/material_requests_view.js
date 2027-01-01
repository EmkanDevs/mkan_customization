// Material Requests tab. The shape is in document_view.js.

const PPD_AMOUNT_HINT = "Amount is the rate on the request lines times the quantity. A line with no rate counts as zero, so the amount can be lower than the real value.";

// The "Purpose" of a request is its type. The cards and charts count Purchase requests, and so does the list until the
// Purpose box in its header is changed. The box narrows the list and the Excel file, like the status box beside it.
const PPD_DEFAULT_PURPOSE = "Purchase";
const PPD_PURPOSES = [
	["Purchase", "Purpose: Purchase"], ["Material Issue", "Purpose: Material Issue"], ["Material Transfer", "Purpose: Material Transfer"], ["All", "All Purposes"],
];
// The statuses a request of each purpose goes through. The Status column shows the names ERPNext gives them.
const PPD_MR_STATUSES = {
	Purchase: ["Draft", "Pending", "Partially Ordered", "Ordered", "Partially Received", "Received", "Stopped"],
	"Material Issue": ["Draft", "Pending", "Partially Ordered", "Issued", "Received", "Stopped"],
	"Material Transfer": ["Draft", "Pending", "Partially Ordered", "Partially Received", "Transferred", "Received", "Stopped"],
	All: ["Draft", "Pending", "Partially Ordered", "Ordered", "Partially Received", "Received", "Issued", "Transferred", "Stopped"],
};

class PpdMaterialRequests extends PpdDocumentView {
	constructor(args) {
		super(args);
		this.purpose = PPD_DEFAULT_PURPOSE;
		this.table.$root.find(".kpi-box-title").after(`<div class="pu-note text-muted ppd-list-note"></div>`);
		this.$root.on("change", ".ppd-purpose-filter", (e) => this.set_purpose(e.target.value));
		this.suppliers = new PpdRequestSuppliers({ call: this.call });
		this.by_supplier = new PpdSupplierPending({ parent: this.$root, call: this.call });
		this.$root.on("click", ".ppd-open-suppliers", (e) => this.suppliers.open($(e.currentTarget).attr("data-request")));
	}

	spec() {
		return {
			title: "Material Requests",
			note: "Purchase Material Requests that are not cancelled, counted by their request date. Quantities are in stock units. A request with lines in two projects counts once in each project. The cards, charts and project table count Purchase requests. The list can also show Material Issue and Material Transfer requests: choose a Purpose above the list. The list shows the orders raised for each request, the share of it received, and whether those orders are invoiced. Click the suppliers of a request to see each supplier's orders, quantities and what is still pending.",
			dashboard: "get_material_requests",
			rows: "get_material_request_rows",
			export: "export_material_requests",
			measures: [["docs", "Material Requests", "count"], ["qty", "Requested Qty", "count"], ["amount", "Amount", "money"]],
			// The statuses a Purchase request goes through, in order. "Received" is the finished one.
			statuses: ["Draft", "Pending", "Partially Ordered", "Ordered", "Partially Received", "Received", "Stopped"],
		};
	}

	load() {
		super.load();
		this.by_supplier.load();
	}

	// ---- the Purpose box in the header of the list, beside the status box

	filter_boxes() {
		return this.purpose_box() + super.filter_boxes();
	}

	purpose_box() {
		const options = PPD_PURPOSES
			.map(([value, label]) => `<option value="${PpdUi.esc(value)}" ${value === this.purpose ? "selected" : ""}>${PpdUi.esc(__(label))}</option>`)
			.join("");
		const active = this.purpose === PPD_DEFAULT_PURPOSE ? "" : "ppd-filter-active";
		return `<select class="form-control ppd-purpose-filter ${active}" aria-label="${__("Purpose")}">${options}</select>`;
	}

	set_purpose(purpose) {
		this.purpose = purpose;
		delete this.state.status; // the statuses differ from one purpose to the next
		this.refresh_table();
	}

	// A number of the Performance Report counts Purchase requests, so a click from there must open that list.
	// The box is drawn again when the tab loads.
	reset_purpose() {
		this.purpose = PPD_DEFAULT_PURPOSE;
	}

	show_actions() {
		super.show_actions();
		// What the list holds is not what the cards count, so say so right above it.
		const note = this.purpose === PPD_DEFAULT_PURPOSE ? "" :
			__("The cards and charts above count Purchase requests only. Ordered Qty of a Material Issue or Material Transfer request is the quantity already issued or transferred, and it has no purchase orders, suppliers or invoices.");
		this.$root.find(".ppd-list-note").text(note).toggle(!!note);
	}

	// The numbers of the cards, charts and project table count Purchase requests, so a click on one lists those.
	apply(drill, scroll = false) {
		// A status picked for another purpose does not exist for Purchase requests.
		if (this.purpose !== PPD_DEFAULT_PURPOSE) delete this.state.status;
		this.reset_purpose();
		super.apply(drill, scroll);
	}

	// The first card means the Purchase list, so it is not lit while another purpose is listed.
	shows(drill) {
		return this.purpose === PPD_DEFAULT_PURPOSE && super.shows(drill);
	}

	extra_args() {
		return { purpose: this.purpose };
	}

	status_list() {
		return PPD_MR_STATUSES[this.purpose] || PPD_MR_STATUSES.All;
	}

	// Requests, requested, ordered and received quantity, and the amount. The arrows compare with the days just before.
	cards(c, previous, range) {
		const share = (part) => (c.qty ? Math.round((part / c.qty) * 100) : 0);
		const no_rate = c.lines_without_rate
			? __("{0} of {1} lines have no rate", [c.lines_without_rate, c.line_count])
			: __("Rate times quantity");
		const amount_foot = `<div class="pu-card-foot">${PpdUi.change(c.amount, previous.amount, `${__("Previous period")} (${range}): ${PpdUi.money(previous.amount, 0)}`)}${PpdUi.hint(PPD_AMOUNT_HINT)}</div>`;
		return [
			PpdUi.stat("Material Requests", c.docs, __("In the period"), "teal", {}, "doc", this.foot(range, c.docs, previous.docs, previous.docs)),
			PpdUi.stat("Requested Qty", PpdUi.number(c.qty), __("Stock units"), "blue", null, "box", this.foot(range, c.qty, previous.qty, PpdUi.number(previous.qty))),
			PpdUi.stat("Ordered Qty", PpdUi.number(c.ordered), `${share(c.ordered)}% ${__("of requested")}`, "purple", null, "check"),
			PpdUi.stat("Received Qty", PpdUi.number(c.received), `${share(c.received)}% ${__("of requested")}`, "green", null, "check"),
			PpdUi.stat("Amount", PpdUi.money(c.amount, 0), no_rate, "amber", null, "money", amount_foot),
		];
	}

	project_head() {
		return [["Project"], ["Requests", true], ["Requested Qty", true], ["Ordered Qty", true], ["Received Qty", true], ["Amount", true]];
	}

	project_cells(r) {
		return [r.docs, PpdUi.number(r.qty), PpdUi.number(r.ordered), PpdUi.number(r.received), PpdUi.money(r.amount)];
	}

	columns() {
		const view = PpdDocumentView;
		// Only a Purchase request is bought, so only it has orders, suppliers and invoices. The others show a dash.
		const bought = (cell) => (r) => (r.material_request_type === "Purchase" ? cell(r) : view.text(""));
		return [
			{ label: "Material Request", nowrap: true, cell: (r) => view.open_link("Material Request", r.name) },
			{ label: "Date", nowrap: true, cell: (r) => PpdUi.date(r.posting_date) },
			{ label: "Purpose", nowrap: true, cell: (r) => view.text(__(r.material_request_type)) },
			{ label: "Requester", cell: (r) => PpdUi.person(r.requester) },
			// One line: with the order and invoice columns the list scrolls sideways, and a wrapped name made rows three lines tall.
			{ label: "Project", nowrap: true, cell: (r) => view.text(r.project_name) },
			{ label: "Status", cell: (r) => PpdUi.pill(r.status) },
			{ label: "Requested Qty", num: true, cell: (r) => PpdUi.number(r.qty) },
			{ label: "Ordered Qty", num: true, cell: (r) => PpdUi.number(r.ordered) },
			{ label: "Received Qty", num: true, cell: (r) => PpdUi.number(r.received) },
			{ label: "% Received", num: true, cell: bought((r) => `${r.received_pct}%`) },
			{ label: "Purchase Orders", nowrap: true, cell: bought((r) => PpdMaterialRequests.orders(r.orders)) },
			{ label: "Suppliers", nowrap: true, cell: bought((r) => PpdMaterialRequests.suppliers(r)) },
			{ label: "Invoiced", nowrap: true, cell: bought((r) => PpdMaterialRequests.invoiced(r.invoiced)) },
			{ label: "Amount", num: true, cell: (r) => PpdUi.money(r.amount) },
			{ label: "Required By", nowrap: true, cell: (r) => PpdUi.date(r.required_by) },
		];
	}

	// The first `shown` orders as links, the rest counted (the full list is in the tooltip). A draft order says so.
	static orders(list, shown = 2) {
		if (!list.length) return `<span class="text-muted">${__("No PO")}</span>`;
		const link = (o) => PpdDocumentView.open_link("Purchase Order", o.name) + (o.draft ? ` <span class="text-muted">${__("Draft")}</span>` : "");
		const rest = list.slice(shown).map((o) => o.name).join(", ");
		const more = rest ? ` <span class="text-muted" title="${PpdUi.esc(rest)}">+${list.length - shown}</span>` : "";
		return list.slice(0, shown).map(link).join(", ") + more;
	}

	// How many suppliers hold orders for the request. A click opens them, and a tag says when one still owes something.
	static suppliers({ name, suppliers }) {
		if (!suppliers.count) return `<span class="text-muted">-</span>`;
		const label = suppliers.count === 1 ? __("1 supplier") : __("{0} suppliers", [suppliers.count]);
		const tag = suppliers.pending ? ` ${PpdUi.pill("Pending")}` : "";
		return `<a class="ppd-open-suppliers" data-request="${PpdUi.esc(name)}" title="${__("Orders, quantities and pending items by supplier")}">${label}</a>${tag}`;
	}

	// A request whose orders are all drafts has nothing to invoice yet, so it shows a dash.
	static invoiced({ state, percent }) {
		if (state === "no_order") return `<span class="text-muted">-</span>`;
		const label = { not_invoiced: "Not Invoiced", partly: "Partly Invoiced", fully: "Invoiced" }[state];
		return PpdUi.pill(label) + (state === "partly" ? ` <span class="text-muted">${percent}%</span>` : "");
	}
}
