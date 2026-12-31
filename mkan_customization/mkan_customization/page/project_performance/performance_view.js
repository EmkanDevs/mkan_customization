// Performance Report tab: one row per MR Requester, and below it the Project Financial Summary, one row per project.
// A name narrows the whole page to that person. A number opens that person's requests in the Material Requests tab.

const PPD_PERFORMANCE_NOTE = "One row per person who raised a Purchase Material Request in the period (by request date, cancelled ones left out). Days are counted from the request date. An average uses only the requests that can be timed, and the small line under it says how many that is. The levels table shows how far each person's requests got, by the status of the whole request.";
const PPD_PERFORMANCE_HEAD = [
	["MR Requester"],
	["Requests", true, "Purchase requests of the period that are not cancelled, drafts included. Click a number to open them."],
	["Fully Received", true, "Submitted requests whose lines are all received. The small number is its share of the person's submitted requests. Click a number to open them."],
	["Avg Days to Deliver", true, "From the request date to the LAST receipt, for fully received requests. The small line says how many requests the average rests on."],
	["Avg Days to First Receipt", true, "From the request date to the FIRST receipt of the same requests."],
	["Avg Days to Order", true, "From the request date to the first submitted Purchase Order, for every submitted request that has an order. An order dated before the request is left out."],
	["Not Linked", true, "Fully received requests with no receipt linked to them, or whose receipt is dated before the request. They are left out of the averages."],
];

// [key, label, status to open, tip]. The order is how far a request gets; draft and stopped are on the side.
const PPD_LEVELS = [
	["pending", "Not Ordered", "Pending", "Submitted, nothing ordered yet."],
	["partly_ordered", "Partly Ordered", "Partially Ordered", "Part of it is ordered."],
	["ordered", "Ordered", "Ordered", "All of it is ordered."],
	["partly_received", "Partly Received", "Partially Received", "Part of it has arrived."],
	["received", "Fully Received", "Received", "All of it has arrived."],
	["draft", "Draft", "Draft", "Not submitted yet."],
	["stopped", "Stopped", "Stopped", "Put on hold on purpose."],
];

class PpdPerformance {
	// on_pick(user) narrows the page to one requester. on_open(user, status) shows their requests in the Material Requests tab.
	constructor({ parent, call, on_pick, on_open }) {
		this.call = call; // (method, args) -> Promise. The page adds the filters.
		this.on_pick = on_pick;
		this.on_open = on_open;
		this.data = null;
		this.$root = $(`
			<div>
				<div class="pu-note text-muted">${PpdUi.esc(__(PPD_PERFORMANCE_NOTE))}</div>
				<div class="kpi-cards ppd-cards"></div>
				<div class="kpi-box"><div class="kpi-box-title">${__("Requests by Level")}</div><div class="kpi-scroll ppd-levels"></div></div>
				<div class="kpi-box"><div class="kpi-box-title">${__("Average Days to Deliver, by MR Requester")}</div><div class="it-type-bars kpi-scroll ppd-days"></div></div>
				<div class="kpi-box"><div class="kpi-box-title">${__("MR Requester Performance")}</div><div class="kpi-scroll ppd-people"></div></div>
			</div>`).appendTo(parent);
		this.finance = new PpdFinancial({ parent: this.$root, call }); // after the requester boxes, it fills in by itself
		this.$root.on("click", ".ppd-pick", (e) => this.on_pick($(e.currentTarget).data("user")));
		this.$root.on("click", "[data-drill]", (e) => this.drill(PpdUi.read_drill(e.currentTarget)));
	}

	// Called when the tab opens and after every filter change.
	load() {
		const token = (this.token = (this.token || 0) + 1);
		if (!this.data) this.$root.find(".ppd-cards").html(PpdUi.skeleton(5));
		this.call("get_performance").then((data) => {
			if (token !== this.token) return;
			this.data = data;
			this.render(data);
		});
		this.finance.load();
	}

	render({ rows, total, team }) {
		this.$root.find(".ppd-cards").html(this.cards(rows, total).join(""));
		this.$root.find(".ppd-days").html(this.bars(rows));
		this.$root.find(".ppd-levels").html(this.levels_table(rows, total, team));
		this.$root.find(".ppd-people").html(this.table(rows, total, team));
	}

	drill({ user, pick, status }) {
		if (pick) this.on_pick(user);
		else this.on_open(user, status || null);
	}

	// ---- cards and bars

	cards(rows, t) {
		const share = t.submitted ? Math.round((t.received / t.submitted) * 100) : 0;
		return [
			PpdUi.stat("MR Requesters", rows.length, __("Raised a request in the period"), "navy", null, "doc"),
			PpdUi.stat("Material Requests", t.requests, __("{0} submitted", [t.submitted]), "teal", null, "doc"),
			PpdUi.stat("Fully Received", t.received, `${share}% ${__("of submitted")}`, "green", null, "check"),
			PpdUi.stat("Avg Days to Deliver", this.days(t.deliver_days), this.basis(t.deliver_n, "Request to last receipt"), "blue", null, "clock"),
			PpdUi.stat("Avg Days to Order", this.days(t.order_days), this.basis(t.order_n, "Request to first order"), "purple", null, "clock"),
		];
	}

	// Slowest first. A click on a bar narrows the page to that person.
	bars(rows) {
		const timed = rows.filter((r) => r.deliver_days != null).sort((a, b) => b.deliver_days - a.deliver_days);
		if (!timed.length) {
			return PpdUi.empty("No request is fully received yet", "Delivery days need requests that are fully received. Try a wider period.", "");
		}
		return PpdUi.bars(timed.map((r) => [r.requester, r.deliver_days, "teal", { user: r.user, pick: true }]));
	}

	// ---- how far the requests got

	levels_table(rows, total, team) {
		const other = [...rows, total].some((r) => r.levels.other);
		const body = rows.map((r) => this.level_row(r, other));
		if (team) body.push(this.level_summary("All MR requesters", team, other, "pu-team-row", "Same period and project, every MR requester."));
		else if (rows.length > 1) body.push(this.level_summary("Total", total, other, "kpi-total"));
		return PpdUi.table(this.level_head(other), body);
	}

	level_head(other) {
		const open = " Click a number to open them.";
		return [
			["MR Requester"],
			["Requests", true, "Purchase requests of the period that are not cancelled, drafts included." + open],
			["Processed", true, "Requests that reached an order: partly ordered, ordered, partly received and fully received. The small number is its share of the submitted requests."],
			...PPD_LEVELS.map(([, label, , tip]) => [label, true, `${tip} The status of the whole request.${open}`]),
			...(other ? [["Other", true, "A status that none of the columns covers."]] : []),
		];
	}

	level_row(r, other) {
		const name = `<a class="it-pick ppd-pick kpi-strong it-person" data-user="${PpdUi.esc(r.user)}">${PpdUi.avatar(r.requester)}${PpdUi.esc(r.requester)}</a>`;
		return `<tr><td>${name}</td>${this.level_cells(r, r.user, other)}</tr>`;
	}

	level_summary(label, numbers, other, css, tip = "") {
		return `<tr class="${css}" title="${PpdUi.esc(__(tip))}"><td>${__(label)}</td>${this.level_cells(numbers, null, other)}</tr>`;
	}

	level_cells(r, user, other) {
		const share = r.submitted ? Math.round((r.processed / r.submitted) * 100) : 0;
		const processed = r.processed ? `${r.processed}<div class="text-muted pu-sub">${share}%</div>` : `<span class="text-muted">0</span>`;
		const cells = PPD_LEVELS.map(([key, , status]) => `<td class="num">${this.open(r.levels[key], user, status)}</td>`);
		const rest = other ? [`<td class="num">${r.levels.other || `<span class="text-muted">0</span>`}</td>`] : [];
		return `<td class="num">${this.open(r.requests, user)}</td><td class="num">${processed}</td>${cells.join("")}${rest.join("")}`;
	}

	// A number that opens that person's requests (with a status when given). A total or team row opens nothing.
	open(count, user, status) {
		return user && count ? `<a class="it-drill" ${PpdUi.drill_attr({ user, status })}>${count}</a>` : count || `<span class="text-muted">0</span>`;
	}

	// ---- the table

	table(rows, total, team) {
		const body = rows.map((r) => this.row(r));
		if (team) body.push(this.summary("All MR requesters", team, "pu-team-row", "Same period and project, every MR requester."));
		else if (rows.length > 1) body.push(this.summary("Total", total, "kpi-total"));
		return PpdUi.table(PPD_PERFORMANCE_HEAD, body);
	}

	row(r) {
		const name = `<a class="it-pick ppd-pick kpi-strong it-person" data-user="${PpdUi.esc(r.user)}">${PpdUi.avatar(r.requester)}${PpdUi.esc(r.requester)}</a>`;
		return `<tr><td>${name}</td>${this.cells(r, r.user)}</tr>`;
	}

	// A total or team row has no person, so its numbers do not open anything.
	summary(label, numbers, css, tip = "") {
		return `<tr class="${css}" title="${PpdUi.esc(__(tip))}"><td>${__(label)}</td>${this.cells(numbers, null)}</tr>`;
	}

	cells(r, user) {
		const open = (count, status) => this.open(count, user, status);
		const share = r.submitted ? Math.round((r.received / r.submitted) * 100) : 0;
		return `
			<td class="num">${open(r.requests)}</td>
			<td class="num">${open(r.received, "Received")}${r.received ? `<div class="text-muted pu-sub">${share}%</div>` : ""}</td>
			<td class="num">${this.days_cell(r.deliver_days, r.deliver_n)}</td>
			<td class="num">${this.days_cell(r.first_days)}</td>
			<td class="num">${this.days_cell(r.order_days, r.order_n)}</td>
			<td class="num">${r.not_linked ? `<span class="ppd-age ppd-age-amber">${r.not_linked}</span>` : `<span class="text-muted">0</span>`}</td>`;
	}

	// The average, and under it how many requests it rests on.
	days_cell(days, count) {
		if (days == null) return `<span class="text-muted">-</span>`;
		return `${PpdUi.number(days)}${count ? `<div class="text-muted pu-sub">${this.requests_label(count)}</div>` : ""}`;
	}

	days(value) {
		return value == null ? "-" : PpdUi.number(value);
	}

	basis(count, what) {
		return count ? `${__(what)}, ${this.requests_label(count)}` : __("Nothing to time yet");
	}

	requests_label(count) {
		return count === 1 ? __("1 request") : __("{0} requests", [count]);
	}
}
