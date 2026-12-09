// Evaluations tab: period summary on top, list on the left, detail on the right.

class AcEvaluations {
	constructor({ parent, call, can_evaluate, on_new, on_edit }) {
		this.call = call; // (method, args) -> Promise
		this.can_evaluate = can_evaluate;
		this.on_edit = on_edit;
		this.$root = $(`
			<div>
				<div class="kpi-grid-2">
					<div class="kpi-box"><div class="kpi-box-title">${__("Score by Accountant")}</div><div class="kpi-scroll it-eval-users"></div></div>
					<div class="kpi-box"><div class="kpi-box-title">${__("Average by Question")}</div><div class="kpi-scroll it-eval-questions"></div></div>
				</div>
				<div class="kpi-box"><div class="kpi-box-title">${__("Score History")}</div><div class="kpi-scroll it-eval-history"></div></div>
				<div class="kpi-eval">
					<div class="kpi-box kpi-eval-list">
						<div class="kpi-box-title">
							<span>${__("Evaluations")}</span>
							${can_evaluate ? `<button type="button" class="btn btn-primary btn-xs kpi-eval-new">+ ${__("New")}</button>` : ""}
						</div>
						<div class="kpi-eval-items"></div>
					</div>
					<div class="kpi-box kpi-eval-detail"></div>
				</div>
			</div>`).appendTo(parent);
		this.$root.find(".kpi-eval-new").on("click", on_new);
		this.$root.on("click", ".kpi-eval-item", (e) => this.select($(e.currentTarget).data("name")));
		this.$root.on("click", ".kpi-eval-edit", () => this.on_edit(this.current));
	}

	set_can_evaluate(value) {
		this.can_evaluate = value;
		this.$root.find(".kpi-eval-new").toggle(value);
	}

	reset() {
		this.load();
	}

	load(select_name) {
		const token = (this.token = (this.token || 0) + 1);
		this.call("get_evaluation_summary").then((data) => {
			if (token === this.token) this.render_summary(data);
		});
		this.call("get_evaluation_history").then((people) => {
			if (token === this.token) this.render_history(people);
		});
		this.call("get_evaluations").then((list) => {
			if (token !== this.token) return;
			this.render_list(list);
			const first = list.find((e) => e.name === (select_name || this.selected)) || list[0];
			if (first) this.select(first.name);
			else this.$root.find(".kpi-eval-detail").html(this.empty());
		});
	}

	render_summary({ users, questions }) {
		const e = AcUi.esc;
		const user_rows = users.map((u) => `
			<tr><td class="kpi-strong"><span class="it-person">${AcUi.avatar(u.full_name)}${e(u.full_name)}</span></td><td class="num">${u.evaluations}</td>
			<td>${AcUi.score(u.avg_score)}</td><td class="num">${u.avg_percent}%</td></tr>`);
		this.$root.find(".it-eval-users").html(
			AcUi.table([["Accountant"], ["Evaluations", true], ["Average Score"], ["Percent", true]], user_rows)
		);
		const question_rows = questions.map((q) => `
			<tr><td>${e(q.question)}</td><td class="num"><b>${q.avg_rating.toFixed(2)}/5</b></td></tr>`);
		this.$root.find(".it-eval-questions").html(AcUi.table([["Question"], ["Average", true]], question_rows));
	}

	// One row per person: a small line of their scores over time, the latest score and the change from the one before.
	render_history(people) {
		const rows = people.map((p) => {
			const last = p.points[p.points.length - 1];
			const before = p.points.length > 1 ? p.points[p.points.length - 2].score : null;
			const tip = p.points.map((pt) => `${this.period(pt)}: ${pt.score.toFixed(2)}/5`).join("\n");
			return `<tr><td class="kpi-strong"><span class="it-person">${AcUi.avatar(p.full_name)}${AcUi.esc(p.full_name)}</span></td>
				<td title="${AcUi.esc(tip)}">${this.sparkline(p.points)}</td><td class="num">${p.points.length}</td>
				<td>${AcUi.score(last.score)}</td><td class="num">${this.change(last.score, before)}</td></tr>`;
		});
		const head = [["Accountant"], ["Scores over time"], ["Evaluations", true], ["Latest"], ["Change", true]];
		this.$root.find(".it-eval-history").html(rows.length ? AcUi.table(head, rows) : AcUi.empty("No submitted evaluations yet", "Scores appear here once an evaluation is submitted.", ""));
	}

	// Scores run 0 to 5 up the height. One evaluation shows as a single dot.
	sparkline(points) {
		const w = 140, h = 30, pad = 4;
		const x = (i) => (points.length === 1 ? w / 2 : pad + (i * (w - 2 * pad)) / (points.length - 1));
		const y = (score) => h - pad - (score / 5) * (h - 2 * pad);
		const path = points.map((pt, i) => `${x(i).toFixed(1)},${y(pt.score).toFixed(1)}`).join(" ");
		const dots = points.map((pt, i) => `<circle cx="${x(i).toFixed(1)}" cy="${y(pt.score).toFixed(1)}" r="2.5"></circle>`).join("");
		return `<svg class="ac-spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><polyline points="${path}" fill="none"></polyline>${dots}</svg>`;
	}

	change(now, before) {
		if (before == null) return `<span class="text-muted">-</span>`;
		const diff = Math.round((now - before) * 100) / 100;
		if (!diff) return `<span class="ac-change ac-flat">=</span>`;
		return `<span class="ac-change ac-${diff > 0 ? "up" : "down"}">${diff > 0 ? "\u25B2 +" : "\u25BC "}${diff.toFixed(2)}</span>`;
	}

	render_list(list) {
		const e = AcUi.esc;
		const html = list.map((ev) => `
			<div class="kpi-eval-item" data-name="${e(ev.name)}">
				<b class="it-person">${AcUi.avatar(ev.accountant_name || ev.accountant)}${e(ev.accountant_name || ev.accountant)}</b>
				<div class="text-muted">${this.period(ev)}</div>
				<div>${this.pill(ev.docstatus)} ${ev.docstatus === 1 ? `<b class="kpi-eval-score">${ev.overall_score.toFixed(2)}/5</b>` : ""}</div>
			</div>`);
		this.$root.find(".kpi-eval-items").html(html.join("") || this.empty());
	}

	select(name) {
		this.selected = name;
		this.$root.find(".kpi-eval-item").removeClass("active").filter(`[data-name="${CSS.escape(name)}"]`).addClass("active");
		frappe.xcall(AC_API + "get_evaluation", { name }).then((doc) => {
			if (doc.name !== this.selected) return;
			this.current = doc;
			this.render_detail(doc);
		});
	}

	render_detail(d) {
		const e = AcUi.esc;
		const score = d.complete ? `${d.overall_score.toFixed(2)}/5` : __("Incomplete");
		const card = (label, value) => `<div class="kpi-eval-card"><div class="kpi-eval-label">${__(label)}</div><b>${e(value)}</b></div>`;
		const rows = d.ratings.map((r, i) => `
			<div class="kpi-eval-q"><span>${i + 1}. ${e(r.question)}</span>
				<span class="kpi-dots">${this.dots(r.rating)}</span></div>`);
		this.$root.find(".kpi-eval-detail").html(`
			<div class="kpi-eval-head"><div><b class="kpi-eval-title it-person">${AcUi.avatar(d.accountant_name)}${e(d.accountant_name)}, ${e(d.name)}</b>
				<div class="text-muted">${__("Evaluated by")} ${e(d.evaluated_by || "")}</div></div>${this.pill(d.docstatus)}</div>
			<div class="kpi-eval-body">
				<div class="kpi-eval-cards">${card("Period", this.period(d))}${card("Overall Score", score)}${card("Status", d.docstatus ? "Submitted" : "Draft")}</div>
				${rows.join("")}
				<div class="kpi-eval-q kpi-eval-remarks"><div><b>${__("Manager Remarks")}</b>
					<div class="text-muted">${e(d.remarks || (d.docstatus ? __("No remarks.") : __("Draft evaluation in progress.")))}</div></div></div>
				${d.can_edit && this.can_evaluate ? `<div class="kpi-eval-actions"><button class="btn btn-primary kpi-eval-edit">${__("Edit and Submit")}</button></div>` : ""}
			</div>`);
	}

	// Filled up to the chosen rating.
	dots(rating) {
		return [1, 2, 3, 4, 5].map((n) => `<span class="kpi-dot ${n <= rating ? "on" : ""}">${n}</span>`).join("");
	}

	pill(docstatus) {
		return docstatus === 1
			? `<span class="kpi-pill kpi-pill-green">${__("Submitted")}</span>`
			: `<span class="kpi-pill kpi-pill-amber">${__("Draft")}</span>`;
	}

	period(ev) {
		const f = (d) => moment(d).format("DD MMM YYYY");
		return `${f(ev.from_date)} ${__("to")} ${f(ev.to_date)}`;
	}

	empty() {
		return AcUi.empty("No evaluations for these filters", "Try This Quarter or This Year to see earlier evaluations.");
	}
}
