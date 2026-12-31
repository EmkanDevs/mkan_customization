// Purchase Orders tab. The shape is in document_view.js.

const PPD_PO_LATE_HINT = "Submitted orders of the period whose Required By date has passed and that are not fully received. Draft, closed, on hold and completed orders are not counted. The Late Purchase Orders tile of Needs Attention counts every date, so its number is higher. A click lists them.";
const PPD_PO_AMOUNT_HINT = "The net amount of the order lines in the company currency, before tax. Draft orders are included: the Draft Amount card shows how much of it is not yet submitted.";

class PpdPurchaseOrders extends PpdDocumentView {
	constructor(args) {
		super(args);
		this.due = { from: "", to: "" }; // the Required By range of the list. Like the status, it outlives a change of the page filters.
		// A date box fires a change at every valid year while someone types, so wait for a pause.
		this.apply_due = frappe.utils.debounce(() => this.run_due(), 500);
		this.table.$root.find(".kpi-box-title").after(`<div class="pu-note text-muted ppd-list-note"></div>`);
		this.$root.on("change", ".ppd-due-input", (e) => this.set_due($(e.target).data("key"), e.target.value));
		this.$root.on("click", ".ppd-due-clear", () => this.clear_due(true));
	}

	spec() {
		return {
			title: "Purchase Orders",
			note: "Purchase Orders that are not cancelled, counted by their order date, drafts included. Quantities are in stock units. The MR Requester filter matches the person who raised the Material Request an order came from, so an order with no request is left out when a requester is chosen.",
			dashboard: "get_purchase_orders",
			rows: "get_purchase_order_rows",
			export: "export_purchase_orders",
			measures: [["docs", "Purchase Orders", "count"], ["qty", "Ordered Qty", "count"], ["amount", "Amount", "money"]],
			// The statuses of an order that is not cancelled, in the order it goes through them. "Completed" is the finished one.
			// "Overdue" is last: not a status but the late orders, whatever their status (see purchase_orders.py).
			statuses: ["Draft", "On Hold", "To Receive and Bill", "To Receive", "To Bill", "Completed", "Delivered", "Closed", "Overdue"],
		};
	}

	// Orders, ordered and received quantity, the amount, and the part of it still in draft.
	cards(c, previous, range) {
		const received = c.qty ? Math.round((c.received / c.qty) * 100) : 0;
		const draft = c.amount ? Math.round((c.draft_amount / c.amount) * 100) : 0;
		const no_rate = c.lines_without_rate ? __("{0} of {1} lines have no rate", [c.lines_without_rate, c.line_count]) : __("Net, before tax");
		const amount_foot = `<div class="pu-card-foot">${PpdUi.change(c.amount, previous.amount, `${__("Previous period")} (${range}): ${PpdUi.money(previous.amount, 0)}`)}${PpdUi.hint(PPD_PO_AMOUNT_HINT)}</div>`;
		return [
			PpdUi.stat("Purchase Orders", c.docs, __("In the period"), "teal", {}, "doc", this.foot(range, c.docs, previous.docs, previous.docs)),
			PpdUi.stat("Late Orders", c.late_orders, __("Past Required By, not received"), "red", { status: "Overdue" }, "alert", `<div class="pu-card-foot">${PpdUi.hint(PPD_PO_LATE_HINT)}</div>`),
			PpdUi.stat("Ordered Qty", PpdUi.number(c.qty), __("Stock units"), "blue", null, "box", this.foot(range, c.qty, previous.qty, PpdUi.number(previous.qty))),
			PpdUi.stat("Received Qty", PpdUi.number(c.received), `${received}% ${__("of ordered")}`, "green", null, "check"),
			PpdUi.stat("Amount", PpdUi.money(c.amount, 0), no_rate, "amber", null, "money", amount_foot),
			PpdUi.stat("Draft Amount", PpdUi.money(c.draft_amount, 0), `${draft}% ${__("of the amount")}`, "purple", null, "clock"),
		];
	}

	project_head() {
		return [["Project"], ["Orders", true], ["Ordered Qty", true], ["Received Qty", true], ["Amount", true]];
	}

	project_cells(r) {
		return [r.docs, PpdUi.number(r.qty), PpdUi.number(r.received), PpdUi.money(r.amount)];
	}

	// ---- the Required By range in the header of the list, beside the status box.
	// While it is set the list ignores the period: "due this week" must not miss an order placed last month.
	// The cards and charts still follow the period, so the note says so.

	filter_boxes() {
		return super.filter_boxes() + this.due_box();
	}

	due_box() {
		const input = (key, label) => `<input type="date" class="form-control ppd-due-input ${this.has_due() ? "ppd-filter-active" : ""}"
			data-key="${key}" value="${this.due[key]}" min="2000-01-01" max="2099-12-31" aria-label="${__(label)}">`;
		return `<span class="ppd-due"><span class="ppd-due-label">${__("Required By")}</span>${input("from", "Required By from")}
			<span class="ppd-due-label">${__("to")}</span>${input("to", "Required By to")}
			<a class="ppd-due-clear" title="${__("Clear Required By")}" ${this.has_due() ? "" : "hidden"}>&times;</a></span>`;
	}

	has_due() {
		return !!(this.due.from || this.due.to);
	}

	set_due(key, value) {
		this.due[key] = /^\d{4}-\d{2}-\d{2}$/.test(value) ? value : "";
		this.apply_due();
	}

	// The header is not drawn again: the box being typed in would lose its cursor.
	run_due() {
		const wrong = this.due_is_wrong();
		this.$root.find(".ppd-due-input").toggleClass("ppd-filter-active", this.has_due()).toggleClass("ppd-invalid", wrong);
		this.$root.find(".ppd-due-clear").prop("hidden", !this.has_due());
		this.show_note();
		if (wrong) return; // the note says so, and the list stays as it is
		this.table.load(0);
		this.mark_cards();
	}

	due_is_wrong() {
		return !!(this.due.from && this.due.to && this.due.from > this.due.to);
	}

	clear_due(reload = false) {
		this.due = { from: "", to: "" };
		this.$root.find(".ppd-due-input").val("").removeClass("ppd-filter-active ppd-invalid");
		this.$root.find(".ppd-due-clear").prop("hidden", true);
		this.show_note();
		if (reload) {
			this.table.load(0);
			this.mark_cards();
		}
	}

	// A click on a card, a status bar or a project shows the documents of that number, and those numbers follow the period.
	apply(drill, scroll = false) {
		this.clear_due();
		super.apply(drill, scroll);
	}

	// No card matches a list that is cut by Required By.
	shows(drill) {
		return this.has_due() ? false : super.shows(drill);
	}

	show_actions() {
		super.show_actions();
		this.show_note();
	}

	show_note() {
		const text = this.has_due() ? this.due_note() : "";
		this.$root.find(".ppd-list-note").text(text).toggle(!!text);
	}

	due_note() {
		if (this.due_is_wrong()) return __("The Required By start date is after the end date.");
		const { from, to } = this.due;
		const range = from && to ? `${__("from")} ${PpdUi.date(from)} ${__("to")} ${PpdUi.date(to)}`
			: from ? `${__("from")} ${PpdUi.date(from)}` : `${__("until")} ${PpdUi.date(to)}`;
		return __("Orders due {0}, whatever their order date. The period above does not apply to this list. The cards and charts still follow it.", [range]);
	}

	extra_args() {
		return { due_from: this.due.from, due_to: this.due.to };
	}

	empty_state() {
		if (this.has_due()) {
			return PpdUi.empty("No orders due in these dates", "Try wider dates, or choose another status.",
				`<a class="ppd-due-clear">${__("Clear Required By")}</a>`);
		}
		if (this.state.status !== "Overdue") return super.empty_state();
		return PpdUi.empty("No late orders in this period", "No submitted order is past its Required By date with goods still to come.",
			`<a class="ppd-status-reset">${__("Show all statuses")}</a>`);
	}

	// The Required By date. A late order shows it in red, with a flag and the days it is late.
	required_by(r) {
		const date = PpdUi.date(r.required_by);
		if (r.late_days == null) return date;
		const days = __(r.late_days === 1 ? "{0} day late" : "{0} days late", [r.late_days]);
		const left = r.pending ? `, ${__("{0} still to receive", [PpdUi.number(r.pending)])}` : "";
		const tip = PpdUi.esc(`${__("Required by")} ${date}, ${days}${left}`);
		return `<span class="ppd-late" title="${tip}"><span class="ppd-late-date">${date}</span><span class="ppd-late-days">${PpdUi.icon("flag", 11)}${PpdUi.esc(days)}</span></span>`;
	}

	// The Payment Terms Template in brackets under the order number. Nothing when the order has none.
	payment_term(r) {
		if (!r.payment_terms_template) return "";
		const term = PpdUi.esc(r.payment_terms_template);
		return `<span class="ppd-term" title="${PpdUi.esc(__("Payment term"))}: ${term}">(${term})</span>`;
	}

	columns() {
		const view = PpdDocumentView;
		return [
			// Not nowrap: an amended order number may break before its "-2" (see PpdDocumentView.breakable).
			{ label: "Purchase Order", cell: (r) => view.open_link("Purchase Order", r.name) + this.payment_term(r) },
			{ label: "Date", nowrap: true, cell: (r) => PpdUi.date(r.posting_date) },
			{ label: "Supplier", cell: (r) => view.text(r.supplier_name || r.supplier) },
			{ label: "Requester", cell: (r) => PpdUi.person(r.requester) },
			{ label: "Project", cell: (r) => view.text(r.project_name) },
			{ label: "Status", cell: (r) => PpdUi.pill(r.status) },
			{ label: "% Billed", cell: (r) => PpdUi.progress(r.per_billed, "% Billed") },
			{ label: "% Received", cell: (r) => PpdUi.progress(r.per_received, "% Received") },
			{ label: "Ordered Qty", num: true, cell: (r) => PpdUi.number(r.qty) },
			{ label: "Received Qty", num: true, cell: (r) => PpdUi.number(r.received) },
			{ label: "Pending Qty", num: true, cell: (r) => (r.pending == null ? `<span class="text-muted">-</span>` : PpdUi.number(r.pending)) },
			{ label: "Amount", num: true, cell: (r) => PpdUi.money(r.amount) },
			{ label: "Required By", nowrap: true, cell: (r) => this.required_by(r) },
		];
	}
}
