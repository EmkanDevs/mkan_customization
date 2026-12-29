// The supplier view of one Material Request, in a dialog: the orders per supplier, and what is still pending.
// It follows the filters of the page, so its figures agree with the row it was opened from.

const PPD_SUPPLIER_STATES = { pending: "Pending", none_pending: "No Pending", draft_only: "Draft Only" };

class PpdRequestSuppliers {
	constructor({ call }) {
		this.call = call; // (method, args) -> Promise. The page adds the filters.
	}

	open(request) {
		const dialog = new frappe.ui.Dialog({ title: __("Suppliers of {0}", [request]), size: "extra-large" });
		dialog.$body.addClass("ppd-supplier-dialog").html(`<div class="pu-note text-muted">${__("Loading...")}</div>`);
		dialog.show();
		// A refused request shows Frappe's own message, so only the empty dialog needs to go.
		this.call("get_request_suppliers", { request })
			.then((data) => dialog.$body.html(this.render(data)))
			.catch(() => dialog.hide());
	}

	render({ request, suppliers, pending_items, order_count }) {
		return `
			<div class="kpi-cards ppd-cards">${this.cards(request)}</div>
			<div class="kpi-box">
				<div class="kpi-box-title">${__("By Supplier")}</div>
				<div class="pu-note text-muted">${PpdUi.esc(this.note(suppliers, order_count))}</div>
				<div class="kpi-scroll">${this.supplier_table(suppliers)}</div>
			</div>
			${suppliers.length ? this.pending_box(pending_items) : ""}`;
	}

	cards(r) {
		const items = r.open_lines === 1 ? __("1 item") : __("{0} items", [r.open_lines]);
		return [
			PpdUi.stat("Requested Qty", PpdUi.number(r.qty), __("Stock units"), "blue", null, "box"),
			PpdUi.stat("Ordered Qty", PpdUi.number(r.ordered), __("Placed orders"), "purple", null, "check"),
			PpdUi.stat("Received Qty", PpdUi.number(r.received), __("Of the request"), "green", null, "check"),
			PpdUi.stat("Not Ordered Yet", PpdUi.number(r.not_ordered), r.open_lines ? items : __("Every item has an order"), "amber", null, "clock"),
		].join("");
	}

	note(suppliers, order_count) {
		if (!suppliers.length) return __("No order has been started for this request yet.");
		const owing = suppliers.filter((s) => s.state === "pending").length;
		const count = (n, one, many) => (n === 1 ? __(one) : __(many, [n]));
		const lead = `${count(suppliers.length, "1 supplier", "{0} suppliers")}, ${count(order_count, "1 order", "{0} orders")}. `;
		const owe = owing ? __("{0} of them still owe items.", [owing]) : __("No supplier owes anything.");
		return `${lead}${owe} ${__("Quantities are of the placed orders, in stock units. A draft order is not placed, and a closed order expects nothing more.")}`;
	}

	supplier_table(suppliers) {
		const head = [["Supplier"], ["Purchase Orders"], ["Ordered Qty", true], ["Received Qty", true], ["Pending Qty", true], ["Pending"]];
		const body = suppliers.map((s) => `<tr>
			<td>${this.supplier_link(s)}</td>
			<td>${PpdMaterialRequests.orders(s.orders, s.orders.length)}</td>
			<td class="num">${PpdUi.number(s.ordered)}</td>
			<td class="num">${PpdUi.number(s.received)}</td>
			<td class="num">${s.pending ? `<b>${PpdUi.number(s.pending)}</b>` : `<span class="text-muted">0</span>`}</td>
			<td>${PpdUi.pill(PPD_SUPPLIER_STATES[s.state])}</td></tr>`);
		return PpdUi.table(head, body);
	}

	supplier_link(s) {
		return `<a href="${frappe.utils.get_form_link("Supplier", s.supplier)}" target="_blank" rel="noopener"><b>${PpdUi.esc(s.supplier_name)}</b></a>`;
	}

	pending_box(items) {
		const head = [["Item"], ["Supplier"], ["Purchase Order"], ["Ordered Qty", true], ["Received Qty", true], ["Pending Qty", true], ["Required By"]];
		const body = items.map((r) => `<tr>
			<td>${PpdUi.esc(r.item_name || r.item_code)}<div class="text-muted pu-sub">${PpdUi.esc(r.item_code)}</div></td>
			<td>${PpdUi.esc(r.supplier_name)}</td>
			<td>${PpdDocumentView.open_link("Purchase Order", r.po)}</td>
			<td class="num">${PpdUi.number(r.ordered)}</td>
			<td class="num">${PpdUi.number(r.received)}</td>
			<td class="num"><b>${PpdUi.number(r.pending)}</b></td>
			<td class="ppd-nowrap">${PpdUi.date(r.due)}</td></tr>`);
		const none = `<div class="pu-note text-muted">${__("Nothing is pending from any supplier.")}</div>`;
		return `<div class="kpi-box">
			<div class="kpi-box-title">${__("Pending Items")}</div>
			<div class="kpi-scroll">${items.length ? PpdUi.table(head, body) : none}</div>
		</div>`;
	}
}
