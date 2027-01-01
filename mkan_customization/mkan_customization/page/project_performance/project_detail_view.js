// The budget detail of one project, in a dialog opened from the Project Financial Summary block.
// Project to date, like the block. A project manager gets no contract value, income or ledger lines: the server leaves them out.

const PPD_DOCUMENT_LABELS = [
	["material_requests", "Material Requests"], ["purchase_orders", "Purchase Orders"],
	["purchase_receipts", "Purchase Receipts"], ["purchase_invoices", "Purchase Invoices"],
];
const PPD_PLAN_LABELS = [["planned", "Planned"], ["unplanned", "Unplanned"], ["unclassified", "Unclassified"]];

class PpdProjectDetail {
	constructor({ call }) {
		this.call = call; // (method, args) -> Promise. The page adds the filters, which this call ignores.
	}

	open(project) {
		const dialog = new frappe.ui.Dialog({ title: __("Project Budget"), size: "extra-large" });
		dialog.$body.addClass("ppd-project-dialog").html(`<div class="pu-note text-muted">${__("Loading...")}</div>`);
		dialog.show();
		// Frappe keeps a closed dialog in the page, so each project opened would leave one behind.
		dialog.$wrapper.on("hidden.bs.modal", () => dialog.$wrapper.remove());
		// A refused project shows Frappe's own message, so only the empty dialog needs to go.
		this.call("get_project_detail", { project })
			.then((data) => {
				dialog.set_title(data.project.project_name);
				dialog.$body.html(this.render(data));
				dialog.$body.on("click", ".ppd-list-tab", (e) => this.pick(dialog.$body, data, $(e.currentTarget)));
			})
			.catch(() => dialog.hide());
	}

	render(d) {
		return `
			${this.full_button(d)}
			<div class="kpi-cards pu-summary pu-spend-cards ppd-cards">${this.cards(d).join("")}</div>
			${this.plan_box(d.plan)}
			${this.documents_box(d)}
			${this.lists_box(d)}
			${this.footer(d)}`;
	}

	cards(d) {
		const b = d.budget;
		const [colour, label] = PPD_FLAGS[b.flag] || PPD_FLAGS.ok;
		const used = b.usage_percent == null ? "-" : `${b.usage_percent}%`;
		const left = b.left == null ? "-" : this.signed(b.left);
		const cards = [
			PpdUi.stat("Approved Budget", b.approved ? PpdUi.money(b.approved, 0) : "-", b.approved ? __("Project to date") : __("No budget set"), "blue", null, "money"),
			PpdUi.stat("Actual Expense", PpdUi.money(b.expense, 0), __("Project to date"), "purple", null, "box"),
			PpdUi.stat("Left", left, b.left != null && b.left < 0 ? __("Over budget") : __("Budget less expense"), b.left != null && b.left < 0 ? "red" : "green", null, "check"),
			PpdUi.stat("Budget Used", used, __(label), colour === "slate" ? "navy" : colour === "red" ? "red" : colour === "amber" ? "amber" : "green", null, "clock"),
		];
		if (d.finance) cards.push(...this.finance_cards(d.finance));
		return cards;
	}

	// Finance users only: the server sends none of this to a project manager.
	finance_cards(f) {
		const contracts = __("{0} contract(s), {1} sales order(s)", [f.contract_count, f.sales_order_count]);
		return [
			PpdUi.stat("Contract Value", PpdUi.money(f.contract_value, 0), contracts, "teal", null, "doc"),
			PpdUi.stat("Income Booked", PpdUi.money(f.income, 0), __("Project to date"), "green", null, "money"),
			PpdUi.stat(f.profit_loss < 0 ? "Loss" : "Profit", this.signed(f.profit_loss), __("Income less expense"), f.profit_loss < 0 ? "red" : "green", null, "check"),
		];
	}

	// The sign goes in front of the whole amount, or the Arabic currency sign pulls it to the wrong side.
	signed(value) {
		return `${value < 0 ? "-" : ""}${PpdUi.money(Math.abs(value), 0)}`;
	}

	plan_box(plan) {
		const share = (v) => (plan.total_expense ? `${Math.round((v / plan.total_expense) * 100)}%` : "-");
		const body = PPD_PLAN_LABELS.map(([key, label]) => `<tr><td>${__(label)}</td><td class="num">${this.signed(plan[key])}</td><td class="num">${share(plan[key])}</td></tr>`);
		body.push(`<tr class="kpi-total"><td>${__("Total Expense")}</td><td class="num">${this.signed(plan.total_expense)}</td><td class="num">${plan.total_expense ? "100%" : "-"}</td></tr>`);
		return `<div class="kpi-box">
			<div class="kpi-box-title">${__("Expense by Plan")}</div>
			<div class="pu-note text-muted">${__("Expense split by whether its purchase invoice line is tied to a planned budget row, an unplanned row, or neither.")}</div>
			<div class="kpi-scroll">${PpdUi.table([["Spend"], ["Amount", true], ["Share", true]], body)}</div>
		</div>`;
	}

	documents_box(d) {
		const docs = PPD_DOCUMENT_LABELS.map(([key, label]) => `<tr><td>${__(label)}</td><td class="num">${d.documents[key].submitted}</td><td class="num">${d.documents[key].draft}</td></tr>`);
		const c = d.commitment;
		const money = (label, value, hint) => `<tr><td>${__(label)}${PpdUi.hint(hint)}</td><td class="num">${PpdUi.money(value, 0)}</td></tr>`;
		const commitments = [
			money("Open Orders, Not Yet Invoiced", c.open_po_amount, "Value of placed purchase orders that is not invoiced yet."),
			money("Received, Not Yet Invoiced", c.received_unbilled_amount, "Value received on open orders that has no invoice yet."),
			money("Invoiced Above Order Value", c.overbilled_amount, "Invoices that exceed the value of their order."),
		];
		return `<div class="kpi-grid-2">
			<div class="kpi-box"><div class="kpi-box-title">${__("Purchase Documents")}</div>
				<div class="kpi-scroll">${PpdUi.table([["Document"], ["Submitted", true], ["Draft", true]], docs)}</div></div>
			<div class="kpi-box"><div class="kpi-box-title">${__("Commitments")}</div>
				<div class="kpi-scroll">${PpdUi.table([["Item"], ["Amount", true]], commitments)}</div></div>
		</div>`;
	}

	// The list behind each purchase card of the standard Project Financial Summary page, one tab per card.
	// Material Requests first: they carry the quantity, the other three a value.
	lists_box(d) {
		const tabs = PPD_DOCUMENT_LABELS.map(([key, label], i) => {
			const count = d.documents[key].submitted + d.documents[key].draft;
			return `<a class="kpi-tab ppd-list-tab ${i ? "" : "active"}" data-list="${key}">${__(label)} <span class="text-muted">${count}</span></a>`;
		});
		return `<div class="kpi-box">
			<div class="kpi-box-title">${__("Documents of this Project")}</div>
			<div class="kpi-tabs ppd-list-tabs">${tabs.join("")}</div>
			<div class="kpi-scroll ppd-requests ppd-list-body">${this.list_table(PPD_DOCUMENT_LABELS[0][0], d.lists.material_requests)}</div>
		</div>`;
	}

	pick($body, data, $tab) {
		const key = $tab.data("list");
		$body.find(".ppd-list-tab").removeClass("active");
		$tab.addClass("active");
		$body.find(".ppd-list-body").html(this.list_table(key, data.lists[key]));
	}

	// The measure sits next to the name, so a phone shows it without a sideways scroll; status and date follow.
	list_table(key, list) {
		const label = PPD_DOCUMENT_LABELS.find(([k]) => k === key)[1];
		const isRequest = key === "material_requests";
		const link = (name) => `<a href="${frappe.utils.get_form_link(label.replace(/s$/, ""), name)}" target="_blank" rel="noopener"><b>${PpdUi.esc(name)}</b></a>`;
		// The currency goes in the heading, not in every row: the row is too wide for a phone with the sign.
		const fixed = (v) => Number(v || 0).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
		const measure = (m) => (isRequest ? `<td class="num">${PpdUi.number(m.qty)}</td><td class="num">${m.item_count}</td>` : `<td class="num">${fixed(m.amount)}</td>`);
		const rows = list.documents.map((m) => `<tr><td class="ppd-nowrap">${link(m.name)}</td>${measure(m)}
			<td>${PpdUi.pill(m.docstatus === 0 ? "Draft" : m.status)}</td><td class="ppd-nowrap">${PpdUi.date(m.date)}</td></tr>`);
		if (rows.length) {
			rows.push(`<tr class="kpi-total"><td>${__("Total")}</td>${measure(list)}<td></td><td></td></tr>`);
		}
		const unit = "Added as entered, in each line's own unit, so units can mix. Same as the Project Financial Summary page.";
		const share = "This project's share of the document, as on the Project Financial Summary page.";
		const head = [[label.replace(/s$/, "")], ...(isRequest ? [["Quantity", true, unit], ["Items", true]] : [[`Value (${PpdUi.currency})`, true, share]]), ["Status"], ["Date"]];
		// The shared empty state offers "Clear filters", which means nothing in a dialog.
		return rows.length ? PpdUi.table(head, rows) : `<div class="pu-note text-muted">${__("No {0} for this project.", [label])}</div>`;
	}

	full_href(d) {
		return `/app/project-financial-summary?project=${encodeURIComponent(d.project.name)}`;
	}

	// The client did not see the link as a grey line at the bottom (Meet-21112), so it is a solid button at the top of the dialog.
	// The line at the bottom stays, in the same blue. Only users who may open the page get either.
	full_button(d) {
		if (!d.full_summary) return "";
		return `<div class="ppd-full-bar"><a class="ppd-full-link" href="${this.full_href(d)}" target="_blank" rel="noopener">${__("Open the full Project Financial Summary")} ${PpdUi.icon("external", 14)}</a></div>`;
	}

	footer(d) {
		const full = d.full_summary
			? `<a class="ppd-full-text" href="${this.full_href(d)}" target="_blank" rel="noopener">${__("Open the full Project Financial Summary")} &#8599;</a>`
			: "";
		const limit = d.level === "manager" ? __("Contract value, income and ledger lines are shown to finance users only.") : "";
		const fresh = d.cache_minutes ? __("Figures can be up to {0} minutes old.", [d.cache_minutes]) : "";
		return `<div class="pu-note text-muted">${[fresh, limit, full].filter(Boolean).join(" ")}</div>`;
	}
}
