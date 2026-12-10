// My To-Do: the oldest documents a person has to deal with, each opening the document.
// The banner at the top of the page nudges when drafts have waited too long.

const AC_TODO_GROUPS = [
	["pending", "Old Drafts", "amber"],
	["cancelled", "Cancelled Documents", "red"],
	["no_project", "Without Project", "purple"],
];

class AcTodo {
	// personal() tells if the page shows one person. on_drill opens a whole list in Needs Attention.
	constructor({ parent, call, personal, on_drill }) {
		this.call = call; // (method, args) -> Promise
		this.personal = personal;
		this.$root = $(`<div class="kpi-box ac-todo" style="display:none"></div>`).appendTo(parent);
		this.$root.on("click", "[data-drill]", (e) => on_drill(AcUi.read_drill(e.currentTarget)));
	}

	load() {
		if (!this.personal()) return this.$root.hide();
		const token = (this.token = (this.token || 0) + 1);
		this.call("get_todo").then((data) => {
			if (token === this.token) this.render(data);
		});
	}

	render(data) {
		const total = AC_TODO_GROUPS.reduce((n, [key]) => n + data.groups[key].total, 0);
		const title = data.is_me ? __("My To-Do") : __("To-Do: {0}", [data.name || ""]);
		const body = total
			? `<div class="ac-todo-grid">${AC_TODO_GROUPS.map(([key, label, colour]) => this.group(data, key, label, colour)).join("")}</div>`
			: `<div class="text-muted ac-todo-clear">${__("Nothing to deal with. No drafts are waiting and no documents need fixing in this period.")}</div>`;
		this.$root.html(`<div class="kpi-box-title"><span>${AcUi.esc(title)}</span></div>${body}`).show();
	}

	group(data, key, label, colour) {
		const { total, rows } = data.groups[key];
		const hint = key === "pending" ? __("Not submitted for over {0} days. Oldest first.", [data.days]) : __("In the selected period. Oldest first.");
		const items = rows.map((r) => this.item(r, key)).join("") || `<div class="text-muted ac-todo-none">${__("None")}</div>`;
		const more = total > rows.length ? `<a class="it-drill ac-todo-more" ${AcUi.drill_attr({ tab: "attention", kind: key })}>${__("Show all {0}", [total])}</a>` : "";
		return `<div class="ac-todo-group">
			<div class="ac-todo-head"><b>${__(label)}</b><span class="kpi-pill kpi-pill-${colour === "amber" ? "amber" : "red"}">${total}</span></div>
			<div class="text-muted ac-todo-hint">${AcUi.esc(hint)}</div>${items}${more}</div>`;
	}

	item(r, key) {
		const e = AcUi.esc;
		const age = key === "pending" ? __("{0} days old", [r.age_days]) : __("posted {0} days ago", [r.age_days]);
		return `<div class="ac-todo-row">
			<a class="it-doc" data-doctype="${e(r.doctype)}" data-name="${e(r.name)}"><b>${e(r.name)}</b></a>
			<span class="text-muted">${e(__(r.doctype))}${r.title ? `, ${e(__(r.title))}` : ""}, ${age}</span></div>`;
	}
}

// A thin warning above the tabs. It shows only when something needs doing, and a person can close it.
class AcNudge {
	constructor({ parent, on_show }) {
		this.$root = $(`<div class="ac-nudge" style="display:none"></div>`).appendTo(parent);
		this.$root.on("click", ".ac-nudge-show", on_show);
		this.$root.on("click", ".ac-nudge-x", () => this.$root.hide());
	}

	// nudges is what get_nudges returned. null or nothing waiting hides the banner.
	show(nudges) {
		if (!nudges || !nudges.drafts) return this.$root.hide();
		const text = __("You have {0} drafts waiting more than {1} days. The oldest has waited {2} days.", [nudges.drafts, nudges.days, nudges.oldest_days]);
		this.$root.html(`<span>${AcUi.esc(text)} <a class="ac-nudge-show">${__("Show them")}</a></span>
			<a class="ac-nudge-x" title="${__("Close")}">&times;</a>`).show();
	}
}
