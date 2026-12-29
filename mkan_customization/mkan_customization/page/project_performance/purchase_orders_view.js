// Purchase Orders tab. The shape is in document_view.js.

const PPD_PO_AMOUNT_HINT = "The net amount of the order lines in the company currency, before tax. Draft orders are included: the Draft Amount card shows how much of it is not yet submitted.";

class PpdPurchaseOrders extends PpdDocumentView {
	spec() {
		return {
			title: "Purchase Orders",
			note: "Purchase Orders that are not cancelled, counted by their order date, drafts included. Quantities are in stock units. The MR Requester filter matches the person who raised the Material Request an order came from, so an order with no request is left out when a requester is chosen.",
			dashboard: "get_purchase_orders",
			rows: "get_purchase_order_rows",
			measures: [["docs", "Purchase Orders", "count"], ["qty", "Ordered Qty", "count"], ["amount", "Amount", "money"]],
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

	columns() {
		const view = PpdDocumentView;
		return [
			{ label: "Purchase Order", nowrap: true, cell: (r) => view.open_link("Purchase Order", r.name) },
			{ label: "Date", nowrap: true, cell: (r) => PpdUi.date(r.posting_date) },
			{ label: "Supplier", cell: (r) => view.text(r.supplier_name || r.supplier) },
			{ label: "Requester", cell: (r) => PpdUi.person(r.requester) },
			{ label: "Project", cell: (r) => view.text(r.project_name) },
			{ label: "Status", cell: (r) => PpdUi.pill(r.status) },
			{ label: "Ordered Qty", num: true, cell: (r) => PpdUi.number(r.qty) },
			{ label: "Received Qty", num: true, cell: (r) => PpdUi.number(r.received) },
			{ label: "Amount", num: true, cell: (r) => PpdUi.money(r.amount) },
			{ label: "Required By", nowrap: true, cell: (r) => PpdUi.date(r.required_by) },
		];
	}
}
