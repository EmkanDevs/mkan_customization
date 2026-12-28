try {
	delete localStorage["_page:it-staff-performance"];
} catch (e) {}

// Parts are inlined by Frappe's include directive (no build step).
{% include "mkan_customization/it_kpi/page/it_staff_performance/filters.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/widgets.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/effects.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/dashboard_view.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/workload_view.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/performance_view.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/inventory_view.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/side_panel.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/changes_view.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/pending_view.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/tickets_view.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/tasks_view.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/projects_view.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/tv_mode.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/theme.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/todo_view.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/score_history.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/evaluations_view.js" %}
{% include "mkan_customization/it_kpi/page/it_staff_performance/evaluation_dialog.js" %}

// Reuse the warehouse dashboard styles (kpi-* classes) instead of copying 700 lines of CSS.
frappe.dom.set_style(`{% include "mkan_customization/warehouse_kpi/page/warehouse_staff_performance/warehouse_staff_performance.css" %}`, "it-kpi-style");

// Page styles are in styles.css. The warehouse stylesheet above is the base, this file adds to it.
frappe.dom.set_style(`{% include "mkan_customization/it_kpi/page/it_staff_performance/styles.css" %}`, "it-kpi-extra");

const IT_API = "mkan_customization.it_kpi.api.";
// Tickets, assets, SIMs and tasks live inside the Dashboard. Projects & Tasks is also a tab of its own, so it can stay
// open on a second screen. The open tab is in the address as ?tab=, so a screen comes back to it after a refresh.
const IT_TABS = [
	["dashboard", "Dashboard"],
	["performance", "Performance Report"],
	["attention", "Needs Attention & Changes"],
	["projects", "Projects & Tasks"],
	["evaluations", "Evaluations"],
];
// Record views inside the Dashboard. A click elsewhere on one of these opens the Dashboard.
const IT_DASHBOARD_DETAILS = ["tickets", "assets", "sims", "tasks"];
// Live updates (see setup_live). The server event name, and how long to gather changes before one reload.
const IT_LIVE_EVENT = "it_kpi_changed";
const IT_LIVE_WAIT_MS = 2000;
// While a live reload is drawing, the page does not dim or count cards up from zero.
const IT_LIVE_QUIET_MS = 4000;
// How long a changed card stays marked. The "what changed" banner stays until someone closes it.
const IT_LIVE_MARK_MS = 4000;

frappe.pages["it-staff-performance"].on_page_load = function (wrapper) {
	const theme = new ItTheme(wrapper); // before the first call, so a dark page does not open white
	frappe.xcall(IT_API + "get_page_context").then((context) => new ItPage(wrapper, context, theme));
};

class ItPage {
	constructor(wrapper, context, theme) {
		this.context = context;
		this.theme = theme;
		this.tab = ItPage.tab_in_address();
		this.loaded = {};
		this.pending = null; // a click on the Dashboard waiting for its tab to load
		this.view_as = this.initial_view();
		this.page = frappe.ui.make_app_page({
			parent: wrapper,
			title: __("IT Staff Performance Dashboard"),
			single_column: true,
		});
		this.build_layout();
		this.effects = new ItEffects(this.$body);
		this.filters = new ItFilters({
			parent: this.$body.find(".kpi-filters-slot"),
			on_change: () => this.refresh(),
		});
		this.panel = new ItSidePanel();
		this.build_views();
		this.build_tv();
		this.build_view_menu();
		this.page.set_primary_action(__("Export All to Excel"), () => this.export_excel(), "es-line-download");
		this.theme.add_button(this.page.icon_group.removeClass("hide"), "icon-btn");
		this.show_tab(this.tab, false);
		this.apply_view().then(() => this.refresh());
		this.setup_live();
		if (this.tab === IT_TV_TAB && ItTvMode.in_address()) this.tv.enter();
	}

	build_tv() {
		this.tv = new ItTvMode({
			$page: this.$body,
			summary: () => this.filters.summary(),
			reload: () => {
				if (!this.filters.is_valid()) return;
				this.quiet_until = performance.now() + IT_LIVE_QUIET_MS;
				this.views[IT_TV_TAB].live();
			},
			on_layout: () => this.views[IT_TV_TAB].changes.scroll.refresh(),
		});
		this.theme.add_button(this.tv.$bar, "btn-sm").insertBefore(this.tv.$bar.find(".it-tv-full"));
	}

	// The server publishes IT_LIVE_EVENT through the websocket when a ticket, task, SIM or asset changes
	// (it_kpi/live.py). The event has no data: the page loads its numbers again through the API, so each person
	// still sees only what their role allows. Changes that arrive while the page is hidden reload it when it shows.
	setup_live() {
		frappe.realtime.on(IT_LIVE_EVENT, () => this.on_live_change());
		const socket = frappe.realtime.socket;
		if (socket) {
			// Events sent while the connection was down are lost, so reload once it is back.
			socket.on("disconnect", () => {
				this.missed = true;
				this.show_live_state();
			});
			socket.on("connect", () => {
				this.show_live_state();
				if (this.missed) this.on_live_change();
				this.missed = false;
			});
		}
		document.addEventListener("visibilitychange", () => {
			if (!document.hidden && this.stale) this.on_live_change();
		});
		frappe.pages["it-staff-performance"].on_page_show = () => {
			if (this.stale) this.on_live_change();
		};
		this.show_live_state();
	}

	on_live_change() {
		if (document.hidden || frappe.get_route_str() !== "it-staff-performance") {
			this.stale = true;
			return;
		}
		this.stale = false;
		// Gather a burst of changes into one reload.
		if (this.live_timer) return;
		this.live_timer = setTimeout(() => {
			this.live_timer = null;
			this.reload_live();
		}, IT_LIVE_WAIT_MS);
	}

	// Reload the open tab in place. The other tabs load fresh when opened.
	reload_live() {
		if (!this.filters.is_valid()) return;
		this.quiet_until = performance.now() + IT_LIVE_QUIET_MS;
		this.live_before = this.read_cards();
		this.loaded = { [this.tab]: true };
		const view = this.views[this.tab];
		view.live ? view.live() : view.load();
		this.load_nudge();
		this.updated_at = frappe.datetime.now_time();
		this.show_live_state();
	}

	show_live_state() {
		const socket = frappe.realtime.socket;
		const online = !!socket && socket.connected;
		const live = this.updated_at ? __("Live, updated {0}", [this.updated_at]) : __("Live");
		const state = online ? [live, "green"] : [__("Offline"), "gray"];
		this.page.set_indicator(...state);
		this.tv.show_state(...state);
	}

	quiet() {
		return performance.now() < (this.quiet_until || 0);
	}

	// The cards in the open tab, as {key: value}. A title can repeat in a tab, so the key counts repeats.
	read_cards() {
		const cards = {};
		const seen = {};
		this.$body.find(`.kpi-tab-${this.tab} .kpi-stat:visible`).each((_, el) => {
			const title = $(el).find(".kpi-stat-title").text().trim();
			seen[title] = (seen[title] || 0) + 1;
			// While a number counts up its text is part way, so take the final value the card was drawn with.
			const $value = $(el).find(".kpi-stat-value");
			cards[`${title}#${seen[title]}`] = { el, title, value: $value.attr("data-final") || $value.text().trim() };
		});
		return cards;
	}

	// Called when a live reload has drawn. Compares the cards with the copy taken before it and says what moved.
	show_live_changes() {
		const before = this.live_before;
		this.live_before = null;
		const after = this.read_cards();
		const changed = Object.keys(after).filter((key) => before[key] && before[key].value !== after[key].value);
		// The card glows, and its number flips over to the new value.
		changed.forEach((key) => {
			$(after[key].el).addClass("it-live-changed it-live-flip");
			setTimeout(() => $(after[key].el).removeClass("it-live-changed it-live-flip"), IT_LIVE_MARK_MS);
		});
		// The same card can show in two sections of a tab. Both are marked, but the banner names the change once.
		const parts = [...new Set(changed.map((key) =>
			`${ItUi.esc(after[key].title)} <b>${ItUi.esc(before[key].value)} &rarr; ${ItUi.esc(after[key].value)}</b>`))];
		// Rows the Recent Changes list just marked as new (changes_view.js), as "New ticket TICK-0001".
		this.$body.find(`.kpi-tab-${this.tab} tr.it-live-new`).each((_, tr) => {
			parts.push(`${ItUi.esc($(tr).find(".kpi-pill").text().trim())} <b>${ItUi.esc($(tr).find(".it-doc").text().trim())}</b>`);
		});
		const text = parts.length
			? __("Updated {0}: {1}", [this.updated_at, parts.join(", ")])
			: __("Updated {0}. A record changed, the numbers shown are the same.", [this.updated_at]);
		// A newer update replaces the text. The full history is in Recent Changes.
		this.$live_banner.html(`<span>${text}</span><a class="it-live-x" title="${__("Close")}">&times;</a>`).stop(true, true).fadeIn(150);
		ItPage.replay(this.$live_banner, "it-pop"); // drops in with a small bounce
	}

	// Starts a CSS animation again, even when the class is already there.
	static replay($el, cls) {
		$el.removeClass(cls);
		if ($el[0]) void $el[0].offsetWidth;
		$el.addClass(cls);
	}

	// The banner is for a person looking at their own records. It ignores the filters, so it does not flicker with them.
	load_nudge() {
		if (!this.filters.locked) return this.nudge.show(null);
		frappe.xcall(IT_API + "get_nudges", { view_as: this.view_as }).then((nudges) => this.nudge.show(nudges));
	}

	// While the page waits for data, old content dims and empty boxes shimmer. A short delay avoids a flash on fast loads.
	busy(change) {
		this.inflight = Math.max(0, (this.inflight || 0) + change);
		clearTimeout(this.busy_timer);
		if (this.inflight && !this.quiet()) {
			this.busy_timer = setTimeout(() => this.$body.addClass("it-busy"), 150);
		} else {
			this.$body.removeClass("it-busy");
		}
		// A live reload is done when no call is open for a moment. The wait also lets the last reply draw.
		clearTimeout(this.live_done_timer);
		if (!this.inflight && this.live_before) {
			this.live_done_timer = setTimeout(() => !this.inflight && this.live_before && this.show_live_changes(), 300);
		}
	}

	values() {
		return { ...this.filters.get_values(), view_as: this.view_as };
	}

	// Everyone who can open the page can switch. The server narrows to the user's own records for "IT User".
	initial_view() {
		let saved = null;
		try {
			saved = localStorage.getItem("it_kpi_view_as");
		} catch (e) {}
		return ["IT Manager", "IT User"].includes(saved) ? saved : this.context.default_view;
	}

	build_view_menu() {
		const group = __("View as {0}", [__(this.view_as)]);
		this.page.clear_inner_toolbar();
		["IT Manager", "IT User"].forEach((mode) => {
			this.page.add_inner_button(__("View as {0}", [__(mode)]), () => this.set_view(mode), group);
		});
	}

	set_view(mode) {
		if (mode === this.view_as) return;
		this.view_as = mode;
		try {
			localStorage.setItem("it_kpi_view_as", mode);
		} catch (e) {}
		this.build_view_menu();
		this.apply_view().then(() => this.refresh());
	}

	apply_view() {
		const own = this.view_as === "IT User";
		this.views.evaluations.set_can_evaluate(this.context.can_evaluate && !own);
		return this.filters.set_user_locked(own).then(() => this.load_nudge());
	}

	// Open the records behind a number: pick the user, switch tab, then load it with the choice.
	open_drill({ tab, user, ...opts }) {
		const inside_dashboard = IT_DASHBOARD_DETAILS.includes(tab);
		this.pending = inside_dashboard ? { tab: "dashboard", opts: { detail: tab, ...opts } } : { tab, opts };
		this.show_tab(this.pending.tab, false);
		if (user && user !== this.filters.value("it_user")) this.filters.pick_user(user);
		else this.refresh();
	}

	// The server builds the workbook in a background job, because a big one can outlast a web request.
	// The job tells this browser when the file is ready. The bell notification keeps a link to it.
	export_excel() {
		if (!this.filters.is_valid()) return frappe.msgprint(__("Select a valid date range first."));
		this.listen_for_export();
		const feed = this.tab === "projects" ? IT_PROJECT_FEED : IT_MAIN_FEED;
		frappe
			// The Recent Changes sheet uses the time window and record type of the list on the open tab.
			.call({ method: `${IT_API}export_excel`, args: { filters: JSON.stringify({ ...this.values(), change_hours: it_change_window(feed), change_doctype: it_change_doctype(feed) }) } })
			.then((r) => {
				const queued = r.message && r.message.queued;
				frappe.show_alert({
					message: queued
						? __("Preparing your Excel file. It will download when ready.")
						: __("Your Excel file is still being prepared."),
					indicator: "blue",
				});
			});
	}

	listen_for_export() {
		if (this.export_listening) return;
		this.export_listening = true;
		frappe.realtime.on("kpi_export_ready", (data) => {
			if (data.page !== "it") return;
			const link = document.createElement("a");
			link.href = data.file_url;
			link.download = data.file_name;
			document.body.appendChild(link);
			link.click();
			link.remove();
			frappe.show_alert({ message: __("Your Excel file is ready."), indicator: "green" });
		});
		frappe.realtime.on("kpi_export_failed", (data) => {
			if (data.page !== "it") return;
			frappe.msgprint(__("The Excel file could not be built. Please try again, or narrow the filters."));
		});
	}

	build_views() {
		const call = (method, args) => {
			this.busy(1);
			return frappe.xcall(IT_API + method, { filters: this.values(), ...args }).finally(() => this.busy(-1));
		};
		const pane = (key) => this.$body.find(`.kpi-tab-${key}`).empty();
		this.views = {
			dashboard: new ItDashboard({
				parent: pane("dashboard"), fetch: () => call("get_dashboard"), call,
				on_pick_company: (name) => this.filters.pick_company(name),
				personal: () => !!this.filters.value("it_user"),
				fetch_team: () => call("get_team_average"),
				on_drill: (drill) => this.open_drill(drill),
			}),
			performance: new ItPerformance({
				parent: pane("performance"),
				fetch: () => call("get_staff"),
				fetch_team: () => (this.filters.value("it_user") ? call("get_team_average") : Promise.resolve(null)),
				on_pick_user: (user) => this.filters.pick_user(user),
				on_drill: (drill) => this.open_drill(drill),
			}),
			attention: new ItAttentionView({ parent: pane("attention"), call }),
			projects: new ItProjectsView({ parent: pane("projects"), call }),
			evaluations: new ItEvaluations({
				parent: pane("evaluations"),
				call,
				can_evaluate: this.context.can_evaluate,
				on_new: () => this.open_evaluation_dialog(null),
				on_edit: (doc) => this.open_evaluation_dialog(doc),
			}),
		};
	}

	open_evaluation_dialog(doc) {
		frappe.xcall(IT_API + "get_evaluation_form").then((form) => {
			new ItEvaluationDialog({ form, doc, on_saved: (name) => this.views.evaluations.load(name) });
		});
	}

	build_layout() {
		const tabs = IT_TABS.map(([key, label], i) =>
			`<a class="kpi-tab ${i ? "" : "active"}" data-tab="${key}">${__(label)}</a>`
		).join("");
		const panes = IT_TABS.map(([key], i) => `<div class="kpi-tab-${key}" ${i ? 'style="display:none"' : ""}></div>`).join("");
		this.$body = $(`
			<div class="kpi-page">
				<div class="it-live-banner" style="display:none"></div>
				<div class="it-nudge-slot"></div>
				<div class="it-sentinel"></div>
				<div class="it-sticky">
					<div class="kpi-tabs">${tabs}</div>
					<div class="kpi-filters-slot"></div>
				</div>
				${panes}
			</div>
		`).appendTo(this.page.main);
		this.nudge = new ItNudge({
			parent: this.$body.find(".it-nudge-slot"),
			on_show: () => this.open_drill({ tab: "attention", kind: "pending" }),
		});
		this.$live_banner = this.$body.find(".it-live-banner");
		this.$live_banner.on("click", ".it-live-x", () => this.$live_banner.stop(true, true).hide());
		this.setup_sticky();
		// A tooltip needs a mouse, so a tap on a "?" shows its text as an alert.
		this.$body.on("click", ".it-hint", (e) => frappe.show_alert({ message: $(e.currentTarget).attr("title"), indicator: "blue" }, 8));
		this.$body.on("click", ".it-empty-reset", () => this.filters.reset());
		this.$body.on("click", ".it-doc", (e) => {
			const $a = $(e.currentTarget);
			this.panel.open_document($a.data("doctype"), $a.data("name"));
		});
		this.$body.on("click", ".kpi-tab", (e) => {
			this.pending = null;
			this.show_tab($(e.currentTarget).data("tab"));
		});
	}

	// The tabs and filters stay under whatever is above them while you scroll. Frappe slides the page title away on
	// the way down and brings it back on the way up, so the offset is measured again while you scroll.
	// Once stuck, the bar shrinks (see styles.css).
	setup_sticky() {
		const $sticky = this.$body.find(".it-sticky");
		const sentinel = this.$body.find(".it-sentinel")[0];
		const place = () => {
			if (!$sticky.is(":visible")) return; // another page is showing
			const navbar = document.querySelector(".navbar");
			const head = document.querySelector(".page-head");
			const floor = navbar ? navbar.getBoundingClientRect().bottom : 48;
			const top = Math.round(Math.max(floor, head ? head.getBoundingClientRect().bottom : 0));
			$sticky.css("top", `${top}px`).toggleClass("it-stuck", sentinel.getBoundingClientRect().top < top);
		};
		// Frappe's title slides with a short animation after the scroll stops, so keep measuring for a moment.
		let keep_going_until = 0;
		let running = false;
		const loop = () => {
			place();
			if (performance.now() < keep_going_until) requestAnimationFrame(loop);
			else running = false;
		};
		const schedule = () => {
			keep_going_until = performance.now() + 1500;
			if (!running) {
				running = true;
				requestAnimationFrame(loop);
			}
		};
		place();
		// Capture phase, so scrolling inside the page container is caught as well as window scrolling.
		if (window.__it_sticky_handler) {
			window.removeEventListener("scroll", window.__it_sticky_handler, true);
			window.removeEventListener("resize", window.__it_sticky_handler);
		}
		window.__it_sticky_handler = schedule;
		window.addEventListener("scroll", schedule, true);
		window.addEventListener("resize", schedule);
	}

	show_tab(key, load = true) {
		this.$body.find(".kpi-tab").removeClass("active").filter(`[data-tab=${key}]`).addClass("active");
		IT_TABS.forEach(([k]) => this.$body.find(`.kpi-tab-${k}`).toggle(k === key));
		ItPage.replay(this.$body.find(`.kpi-tab-${key}`), "it-tab-in"); // the tab slides in
		this.tab = key;
		if (key !== IT_TV_TAB) this.tv.exit();
		ItPage.keep_tab_in_address(key);
		if (load) this.load_tab();
	}

	static tab_in_address() {
		const key = new URLSearchParams(window.location.search).get("tab");
		return IT_TABS.some(([k]) => k === key) ? key : IT_TABS[0][0];
	}

	// Changes the address only, so Frappe does not load the page again.
	static keep_tab_in_address(key) {
		const url = new URL(window.location.href);
		if (key === IT_TABS[0][0]) url.searchParams.delete("tab");
		else url.searchParams.set("tab", key);
		if (url.href !== window.location.href) window.history.replaceState(window.history.state, "", url);
	}

	// A tab loads when first opened, and again after any filter change.
	load_tab() {
		if (this.loaded[this.tab]) return;
		this.loaded[this.tab] = true;
		const wanted = this.pending && this.pending.tab === this.tab;
		const drill = wanted ? this.pending.opts : {};
		if (wanted) this.pending = null;
		const view = this.views[this.tab];
		view.reset ? view.reset(drill) : view.load();
	}

	refresh() {
		if (!this.filters.is_valid()) return;
		this.loaded = {};
		this.load_tab();
	}
}
