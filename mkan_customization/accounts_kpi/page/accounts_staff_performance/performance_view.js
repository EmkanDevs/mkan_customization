// Performance Report tab: one row per accountant.
// A name narrows the whole page to that person. A number opens the records behind it.

class AcPerformance {
	// on_drill({kind, user}) opens the records behind a number. {tab: "evaluations", user} opens that person's evaluations.
	constructor({ parent, fetch, sources, on_pick_user, on_drill }) {
		this.fetch = fetch; // () -> Promise<staff rows>
		this.on_pick_user = on_pick_user;
		this.on_drill = on_drill;
		this.sources = sources; // [{key, title}] from the page context
		this.$root = $(`
			<div class="kpi-box">
				<div class="kpi-box-title">${__("Accounts Staff Performance Report")}</div>
				<div class="kpi-scroll it-staff"></div>
			</div>`).appendTo(parent);
		this.$root.on("click", ".it-pick", (e) => this.on_pick_user($(e.currentTarget).data("user")));
		this.$root.on("click", "[data-drill]", (e) => this.on_drill(AcUi.read_drill(e.currentTarget)));
	}

	reset() {
		this.load();
	}

	load() {
		const token = (this.token = (this.token || 0) + 1);
		this.fetch().then((staff) => {
			if (token === this.token) this.render(staff);
		});
	}

	render(staff) {
		const head = [["Accountant"], ...this.sources.map((s) => [s.title, true]), ["Total Documents", true], ["Drafts", true], ["Evaluation Score"]];
		const body = staff.map((r) => this.row(r));
		if (body.length > 1) body.push(this.total_row(staff));
		this.$root.find(".it-staff").html(AcUi.table(head, body));
	}

	// A document type cell: the count opens its records, the amount sits under it.
	cell(user, source, data) {
		const link = AcUi.link(data.docs, { kind: source.key, user });
		return `<td class="num">${link}<div class="text-muted ac-sub">${AcUi.money(data.amount, 0)}</div></td>`;
	}

	row(r) {
		const cells = this.sources.map((s) => this.cell(r.user, s, r.types[s.key])).join("");
		return `<tr>
			<td><a class="it-pick kpi-strong it-person" data-user="${AcUi.esc(r.user)}">${AcUi.avatar(r.full_name)}${AcUi.esc(r.full_name)}</a></td>
			${cells}<td class="num"><b>${r.total_docs}</b></td><td class="num">${r.total_drafts || `<span class="text-muted">0</span>`}</td>
			<td><a class="it-drill" ${AcUi.drill_attr({ tab: "evaluations", user: r.user })}>${AcUi.score(r.eval_score)}</a></td>
		</tr>`;
	}

	total_row(staff) {
		const sum = (get) => staff.reduce((n, r) => n + get(r), 0);
		const cells = this.sources.map((s) => {
			const amount = sum((r) => r.types[s.key].amount);
			return `<td class="num">${sum((r) => r.types[s.key].docs)}<div class="ac-sub">${AcUi.money(amount, 0)}</div></td>`;
		}).join("");
		return `<tr class="kpi-total"><td>${__("Total")}</td>${cells}
			<td class="num">${sum((r) => r.total_docs)}</td><td class="num">${sum((r) => r.total_drafts)}</td><td></td></tr>`;
	}
}
