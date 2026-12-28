// TV mode for the Projects & Tasks tab, for a screen on the wall or a second monitor. It hides the menu, tabs and
// filters, makes the text larger and fits the strip, the task numbers and the moving list on one screen.
// ?tv=1 in the address keeps the layout after a refresh. A browser only goes full screen after a click, so then the
// bar shows a "Full screen" button.

const IT_TV_TAB = "projects";
// Records older than the list's time window, and a new day in the period, only show after a reload.
const IT_TV_RELOAD_MS = 10 * 60 * 1000;
const IT_TV_MIN_LIST = 240; // the list is never lower than this many pixels
const IT_TV_GAP = 14; // free space under the list

class ItTvMode {
	// summary() gives the text that says which records the numbers cover. reload() draws the tab again, quietly.
	// on_layout() is called when the list has a new height.
	constructor({ $page, summary, reload, on_layout }) {
		this.$page = $page;
		this.summary = summary;
		this.reload = reload;
		this.on_layout = on_layout;
		this.on = false;
		this.$bar = $(`
			<div class="it-tv-bar">
				<span class="it-tv-title">${__("Projects & Tasks")}</span>
				<span class="it-tv-state indicator-pill"></span>
				<span class="it-tv-note"></span>
				<span class="it-tv-date"></span>
				<span class="it-tv-clock"></span>
				<button class="btn btn-default btn-sm it-tv-full">${__("Full screen")}</button>
				<button class="btn btn-default btn-sm it-tv-exit">${__("Exit")}</button>
			</div>`).prependTo($page);
		this.$bar.on("click", ".it-tv-full", () => this.full_screen());
		this.$bar.on("click", ".it-tv-exit", () => this.exit());
		$page.on("click", ".it-tv-enter", () => {
			this.enter();
			this.full_screen();
		});
		this.bind();
	}

	bind() {
		// Escape leaves full screen by itself, so leaving full screen leaves TV mode too.
		document.addEventListener("fullscreenchange", () => {
			const full = !!document.fullscreenElement;
			$(document.body).toggleClass("it-tv-is-full", full);
			if (!full && this.on) this.exit();
		});
		// Without full screen, Escape first closes an open dialog or record. Capture, to look before they close.
		document.addEventListener("keydown", (e) => {
			const open = document.querySelector(".it-side-panel.open, .modal.show");
			if (e.key === "Escape" && this.on && !document.fullscreenElement && !open) this.exit();
		}, true);
		$(document).off("page-change.it_tv").on("page-change.it_tv", () => {
			if (this.on && !ItTvMode.on_route()) this.exit();
		});
		new ResizeObserver(() => this.fit()).observe(this.$page[0]);
		window.addEventListener("resize", () => this.fit());
	}

	static on_route() {
		return frappe.get_route_str() === "it-staff-performance";
	}

	static in_address() {
		return new URLSearchParams(window.location.search).get("tv") === "1";
	}

	static keep_in_address(on) {
		if (!ItTvMode.on_route()) return; // the address belongs to another page by now
		const url = new URL(window.location.href);
		if (on) url.searchParams.set("tv", "1");
		else url.searchParams.delete("tv");
		if (url.href !== window.location.href) window.history.replaceState(window.history.state, "", url);
	}

	enter() {
		if (this.on) return;
		this.on = true;
		$(document.body).addClass("it-tv");
		ItTvMode.keep_in_address(true);
		window.scrollTo(0, 0);
		this.tick();
		this.clock_timer = setInterval(() => this.tick(), 1000);
		this.reload_timer = setInterval(() => !document.hidden && this.reload(), IT_TV_RELOAD_MS);
		this.fit();
	}

	exit() {
		if (!this.on) return;
		this.on = false;
		clearInterval(this.clock_timer);
		clearInterval(this.reload_timer);
		$(document.body).removeClass("it-tv");
		ItTvMode.keep_in_address(false);
		this.height = null;
		if (document.fullscreenElement) document.exitFullscreen();
		this.on_layout();
	}

	// The whole document goes full screen, so records and dialogs still open on top.
	full_screen() {
		const ask = document.documentElement.requestFullscreen;
		const refused = () => frappe.show_alert({ message: __("The browser did not allow full screen. Press F11 instead."), indicator: "orange" });
		if (ask) ask.call(document.documentElement).catch(refused);
		else refused();
	}

	tick() {
		const now = moment(frappe.datetime.now_datetime());
		this.$bar.find(".it-tv-clock").text(now.format("HH:mm"));
		this.$bar.find(".it-tv-date").text(now.format("ddd, DD MMM YYYY"));
		this.$bar.find(".it-tv-note").text(this.summary());
	}

	show_state(text, colour) {
		this.$bar.find(".it-tv-state").text(text).removeClass("green gray").addClass(colour);
	}

	// The list takes the height that is left under the strip and the numbers.
	fit() {
		if (!this.on) return;
		const list = this.$page.find(`.kpi-tab-${IT_TV_TAB} .it-changes .it-body`)[0];
		if (!list || !list.offsetParent) return;
		const top = list.getBoundingClientRect().top + window.scrollY;
		const height = Math.max(IT_TV_MIN_LIST, Math.floor(window.innerHeight - top - IT_TV_GAP));
		if (height === this.height) return;
		this.height = height;
		document.body.style.setProperty("--it-tv-list", `${height}px`);
		this.on_layout();
	}
}
