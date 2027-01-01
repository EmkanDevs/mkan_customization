// The spend block of the Needs Attention tab: four amounts of the period, the months, and who got the orders.

const PPD_SPEND_NOTE = "What was ordered and received in the period, from submitted documents, net before tax in the company currency. Drafts are counted apart. A line with no rate counts as zero.";
const PPD_SPEND_HINTS = {
	ordered: "The net amount of submitted Purchase Orders dated in the period.",
	received: "The net amount of submitted Purchase Receipts posted in the period. Return receipts are left out.",
	unbilled: "The part of those receipts that no Purchase Invoice covers yet. Returned goods and Closed receipts are not counted.",
	drafts: "Purchase Orders and Purchase Receipts of the period that are still drafts.",
};
const PPD_MONTH_COLOURS = ["#2563eb", "#0d9488"];

class PpdSpend {
	constructor({ parent, call }) {
		this.call = call;
		this.$root = $(`
			<div class="kpi-box">
				<div class="kpi-box-title">${__("Spend and Amounts")}</div>
				<div class="pu-note text-muted">${PpdUi.esc(__(PPD_SPEND_NOTE))}</div>
				<div class="kpi-cards ppd-spend-cards"></div>
				<div class="pu-compare-note text-muted"></div>
				<div class="kpi-grid-2">
					<div class="kpi-box"><div class="kpi-box-title">${__("By Month")}</div><div class="ppd-months"></div></div>
					<div class="kpi-box"><div class="kpi-box-title">${__("Top Suppliers")}</div><div class="kpi-scroll ppd-suppliers"></div></div>
				</div>
			</div>`).appendTo(parent);
	}

	load() {
		const token = (this.token = (this.token || 0) + 1);
		this.$root.find(".ppd-spend-cards").html(PpdUi.skeleton(4));
		this.call("get_spend").then((data) => {
			if (token !== this.token) return;
			const range = `${PpdUi.date(data.previous.from_date)} ${__("to")} ${PpdUi.date(data.previous.to_date)}`;
			this.$root.find(".pu-compare-note").text(__("Arrows compare with the same number of days just before: {0}.", [range]));
			this.$root.find(".ppd-spend-cards").html(this.cards(data, range).join(""));
			this.months(data.months);
			this.$root.find(".ppd-suppliers").html(this.suppliers(data.suppliers));
		});
	}

	cards({ cards: c, previous: p }, range) {
		const foot = (key) => `<div class="pu-card-foot">${PpdUi.change(c[key], p[key], `${__("Previous period")} (${range}): ${PpdUi.money(p[key], 0)}`)}${PpdUi.hint(PPD_SPEND_HINTS[key])}</div>`;
		const share = c.received ? `${Math.round((c.unbilled / c.received) * 100)}% ${__("of the received value")}` : __("Nothing received");
		return [
			PpdUi.stat("Ordered Spend", PpdUi.money(c.ordered, 0), __("Submitted orders"), "blue", null, "money", foot("ordered")),
			PpdUi.stat("Received Value", PpdUi.money(c.received, 0), __("Submitted receipts"), "teal", null, "box", foot("received")),
			PpdUi.stat("Not Yet Billed", PpdUi.money(c.unbilled, 0), share, "red", null, "alert", foot("unbilled")),
			PpdUi.stat("Draft Value", PpdUi.money(c.drafts, 0), __("Orders and receipts in draft"), "purple", null, "clock", foot("drafts")),
		];
	}

	// Two columns a month: ordered and received.
	months(months) {
		const el = this.$root.find(".ppd-months").empty()[0];
		if (this.chart) {
			try { this.chart.destroy(); } catch (e) {}
			this.chart = null;
		}
		if (!months.some((m) => m.ordered || m.received)) {
			el.innerHTML = PpdUi.empty();
			return;
		}
		// Big amounts would not fit beside the axis, so the axis counts in thousands or millions. The tooltip shows the full amount.
		const top = Math.max(...months.map((m) => Math.max(m.ordered, m.received)));
		const [unit, suffix] = top >= 1e6 ? [1e6, " (M)"] : top >= 1e3 ? [1e3, " (K)"] : [1, ""];
		const scaled = (key) => months.map((m) => Math.round((m[key] / unit) * 100) / 100);
		const host = el.appendChild(document.createElement("div"));
		this.chart = PpdTrend.guard(new frappe.Chart(host, {
			type: "bar",
			height: 260,
			colors: PPD_MONTH_COLOURS,
			axisOptions: { xIsSeries: true, xAxisMode: "tick", yAxisMode: "span" },
			barOptions: { spaceRatio: 0.4 },
			tooltipOptions: { formatTooltipY: (value) => PpdUi.money(value * unit, 0) },
			data: {
				labels: months.map((m) => moment(`${m.month}-01`).format("MMM YY")),
				datasets: [
					{ name: `${__("Ordered")}${suffix}`, values: scaled("ordered") },
					{ name: `${__("Received")}${suffix}`, values: scaled("received") },
				],
			},
		}));
	}

	// The biggest suppliers by ordered spend, then everyone else in one row.
	suppliers(rows) {
		const bar = (share) => `<span class="kpi-bar-track ppd-share"><span class="kpi-bar-fill" style="width:${Math.min(100, share)}%"></span></span> ${share}%`;
		const body = rows.map((r) => `<tr>
			<td>${r.label ? PpdUi.esc(r.label) : `<span class="text-muted">${__("All other suppliers")}</span>`}</td>
			<td class="num">${PpdUi.money(r.amount, 0)}</td>
			<td class="ppd-nowrap">${bar(r.share)}</td></tr>`);
		return PpdUi.table([["Supplier"], ["Ordered", true], ["Share"]], body);
	}
}
