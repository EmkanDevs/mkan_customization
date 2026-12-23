// Projects & Tasks tab: made to stay open on its own screen. The moving strip and the list of project and task
// changes are on top (changes_view.js), then the task numbers, the IT projects and the task list (tasks_view.js).

class ItProjectsView {
	constructor({ parent, call }) {
		this.$root = $(`<div><div class="it-ticker-slot"></div><div class="it-changes-slot"></div></div>`).appendTo(parent);
		this.ticker = new ItTicker({ parent: this.$root.find(".it-ticker-slot"), call, feed: IT_PROJECT_FEED });
		this.changes = new ItChangesView({
			parent: this.$root.find(".it-changes-slot"),
			call,
			feed: IT_PROJECT_FEED,
			on_window: () => this.ticker.load(),
		});
		this.tasks = new ItTasksView({ parent: this.$root, call });
	}

	reset(opts = {}) {
		this.ticker.load();
		this.changes.load();
		this.tasks.reset(opts);
	}

	// A live update keeps the person's place in every list.
	live() {
		this.ticker.load();
		this.changes.live();
		this.tasks.live();
	}
}
