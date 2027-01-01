// Purchase Receipts tab. The shape is in document_view.js.

const PPD_PR_AMOUNT_HINT = "The net amount of the receipt lines in the company currency, before tax. Draft receipts are included.";
const PPD_PR_UNBILLED_HINT = "The part of submitted receipts that no Purchase Invoice covers yet. Draft receipts, returned goods and Closed receipts are not counted.";

class PpdPurchaseReceipts extends PpdDocumentView {
	spec() {
		return {
			title: "Purchase Receipts",
			note: "Purchase Receipts that are not cancelled, counted by their posting date, drafts included. Return receipts are left out. Quantities are the accepted quantity in stock units. The MR Requester filter matches the person who raised the Material Request a receipt line is linked to, so a receipt with no request is left out when a requester is chosen.",
			dashboard: "get_purchase_receipts",
			rows: "get_purchase_receipt_rows",
			export: "export_purchase_receipts",
			measures: [["docs", "Purchase Receipts", "count"], ["qty", "Received Qty", "count"], ["amount", "Amount", "money"]],
			// The statuses of a receipt that is not cancelled, in the order it goes through them. Return receipts are not listed
			// (see purchase_receipts.py), but a receipt that has a return against it shows as "Return Issued".
			statuses: ["Draft", "To Bill", "Partly Billed", "Completed", "Closed", "Return Issued"],
		};
	}

	// Receipts, received quantity, the amount, what is not yet invoiced, and the part still in draft.
	cards(c, previous, range) {
		const share = (part) => (c.amount ? Math.round((part / c.amount) * 100) : 0);
		const from_request = c.line_count - c.no_request;
		const no_rate = c.lines_without_rate ? __("{0} of {1} lines have no rate", [c.lines_without_rate, c.line_count]) : __("Net, before tax");
		const amount_foot = `<div class="pu-card-foot">${PpdUi.change(c.amount, previous.amount, `${__("Previous period")} (${range}): ${PpdUi.money(previous.amount, 0)}`)}${PpdUi.hint(PPD_PR_AMOUNT_HINT)}</div>`;
		const unbilled_foot = `<div class="pu-card-foot">${PpdUi.hint(PPD_PR_UNBILLED_HINT)}</div>`;
		return [
			PpdUi.stat("Purchase Receipts", c.docs, __("{0} of {1} lines come from a request", [from_request, c.line_count]), "teal", {}, "doc", this.foot(range, c.docs, previous.docs, previous.docs)),
			PpdUi.stat("Received Qty", PpdUi.number(c.qty), __("Stock units"), "blue", null, "box", this.foot(range, c.qty, previous.qty, PpdUi.number(previous.qty))),
			PpdUi.stat("Amount", PpdUi.money(c.amount, 0), no_rate, "amber", null, "money", amount_foot),
			PpdUi.stat("Not Yet Billed", PpdUi.money(c.unbilled, 0), `${share(c.unbilled)}% ${__("of the amount")}`, "red", null, "alert", unbilled_foot),
			PpdUi.stat("Draft Amount", PpdUi.money(c.draft_amount, 0), `${share(c.draft_amount)}% ${__("of the amount")}`, "purple", null, "clock"),
		];
	}

	project_head() {
		return [["Project"], ["Receipts", true], ["Received Qty", true], ["Amount", true], ["Not Yet Billed", true]];
	}

	project_cells(r) {
		return [r.docs, PpdUi.number(r.qty), PpdUi.money(r.amount), PpdUi.money(r.unbilled)];
	}

	columns() {
		const view = PpdDocumentView;
		const orders = (text) => (text ? text.split(", ").map((n) => view.open_link("Purchase Order", n)).join(", ") : `<span class="text-muted">-</span>`);
		return [
			{ label: "Purchase Receipt", nowrap: true, cell: (r) => view.open_link("Purchase Receipt", r.name) },
			{ label: "Date", nowrap: true, cell: (r) => PpdUi.date(r.posting_date) },
			{ label: "Supplier", cell: (r) => view.text(r.supplier_name || r.supplier) },
			{ label: "Requester", cell: (r) => PpdUi.person(r.requester) },
			{ label: "Project", cell: (r) => view.text(r.project_name) },
			{ label: "Status", cell: (r) => PpdUi.pill(r.status) },
			{ label: "Purchase Order", nowrap: true, cell: (r) => orders(r.purchase_orders) },
			{ label: "Received Qty", num: true, cell: (r) => PpdUi.number(r.qty) },
			{ label: "Amount", num: true, cell: (r) => PpdUi.money(r.amount) },
			{ label: "Not Yet Billed", num: true, cell: (r) => PpdUi.money(r.unbilled) },
		];
	}
}
