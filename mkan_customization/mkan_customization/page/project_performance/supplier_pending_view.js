// "Pending by Supplier" on the Material Requests tab: one row per supplier, across every request of the period.
// It follows the filters at the top of the page. A click on a chart or a project narrows only the request list.

const PPD_SUPPLIER_NOTE = "What each supplier has still to deliver for the Purchase requests of this period. A closed order expects no more delivery. A draft order is counted but has no quantity yet. Quantities are in stock units.";

class PpdSupplierPending {
	constructor({ parent, call }) {
		this.table = new PpdPagedTable({
			parent,
			title: "Pending by Supplier",
			columns: PpdSupplierPending.columns(),
			fetch: (offset, limit, search) => call("get_supplier_pending_rows", { limit, offset, search }),
		});
		this.table.$root.find(".kpi-box-title").after(`<div class="pu-note text-muted ppd-supplier-note">${PpdUi.esc(__(PPD_SUPPLIER_NOTE))}</div>`);
	}

	load() {
		this.table.clear_search();
		this.table.load(0);
	}

	static columns() {
		return [
			{ label: "Supplier", cell: (r) => PpdDocumentView.text(r.supplier_name) },
			{ label: "Requests", num: true, cell: (r) => r.requests },
			{ label: "Purchase Orders", num: true, cell: (r) => `<span title="${PpdUi.esc(r.orders.map((o) => o.name).join(", "))}">${r.order_count}</span>` },
			{ label: "Ordered Qty", num: true, cell: (r) => PpdUi.number(r.ordered) },
			{ label: "Received Qty", num: true, cell: (r) => PpdUi.number(r.received) },
			{ label: "Pending Qty", num: true, cell: (r) => `<b>${PpdUi.number(r.pending)}</b>` },
			{ label: "Earliest Pending Due", nowrap: true, cell: (r) => PpdSupplierPending.due(r.due) },
		];
	}

	// Red once the date has passed, like Required By on the Purchase Orders list.
	static due(date) {
		if (!date) return `<span class="text-muted">-</span>`;
		const text = PpdUi.date(date);
		return date < frappe.datetime.get_today() ? `<span class="ppd-late"><span class="ppd-late-date">${text}</span></span>` : text;
	}
}
