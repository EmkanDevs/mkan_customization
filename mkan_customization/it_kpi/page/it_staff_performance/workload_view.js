// Workload by Person, on top of the Performance Report tab: what each person has open right now, busiest first.
// It uses the rows of the report below it. A click on a number or a name is handled there (performance_view.js).

// key, label, colour. An overdue task is also an open task, so the bar shows it once, in red.
// Tasks are teal here, not purple as on the cards: colour-blind people cannot tell purple from the blue beside it.
const IT_WORKLOAD_PARTS = [["tickets", "Open tickets", "blue"], ["tasks", "Open tasks", "teal"], ["overdue", "Overdue tasks", "red"]];

class ItWorkload {
	constructor({ parent }) {
		const legend = IT_WORKLOAD_PARTS.map(([, label, colour]) => `<span><i class="it-fill-${colour}"></i>${__(label)}</span>`).join("");
		this.$root = $(`
			<div class="kpi-box it-workload" style="display:none">
				<div class="kpi-box-title"><span>${__("Workload by Person")}${ItUi.hint(
					"Tickets and tasks assigned to each person and open now. The period does not change it. Work shared by two people counts for both.")}</span>
					<span class="it-workload-legend">${legend}</span></div>
				<div class="it-workload-rows"></div>
				<div class="it-workload-free text-muted"></div>
			</div>`).appendTo(parent);
	}

	// One person has nobody to compare with, so the box only shows for a team.
	render(staff) {
		this.$root.toggle(staff.length > 1);
		if (staff.length <= 1) return;
		const total = (r) => r.tickets_open + r.tasks_open;
		const busy = staff.filter(total).sort((a, b) => total(b) - total(a) || b.tasks_overdue - a.tasks_overdue);
		const free = staff.filter((r) => !total(r));
		const max = Math.max(1, ...busy.map(total));
		this.$root.find(".it-workload-rows").html(busy.map((r) => this.row(r, max)).join("")
			|| ItUi.empty("No open work", "Nobody has an open ticket or task for these filters.", ""));
		this.$root.find(".it-workload-free")
			.text(free.length ? __("No open work: {0} people", [free.length]) : "")
			.attr("title", free.map((r) => r.full_name).join(", "));
	}

	row(r, max) {
		const parts = { tickets: r.tickets_open, tasks: r.tasks_open - r.tasks_overdue, overdue: r.tasks_overdue };
		const bar = IT_WORKLOAD_PARTS.filter(([key]) => parts[key])
			.map(([key, , colour]) => `<i class="it-fill-${colour}" style="width:${(parts[key] / max) * 100}%"></i>`).join("");
		const link = (count, one, many, tab, scope) =>
			`<span>${ItUi.link(count, { tab, scope, user: r.user })} ${__(count === 1 ? one : many)}</span>`;
		return `<div class="it-workload-row">
			<a class="it-pick it-person" data-user="${ItUi.esc(r.user)}">${ItUi.avatar(r.full_name)}${ItUi.esc(r.full_name)}</a>
			<span class="it-workload-bar">${bar}</span>
			<span class="it-workload-counts">${link(r.tickets_open, "ticket", "tickets", "tickets", "open")}${link(r.tasks_open, "task", "tasks", "tasks", "open")}${link(r.tasks_overdue, "overdue", "overdue", "tasks", "overdue")}</span>
		</div>`;
	}
}
