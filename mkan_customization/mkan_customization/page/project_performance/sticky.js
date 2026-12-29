// Keeps the tabs and filters under the navbar while the page scrolls.
// Frappe slides the page title away on the way down and brings it back on the way up, so the offset is
// measured again while you scroll.

class PpdSticky {
	constructor($body) {
		this.$sticky = $body.find(".it-sticky");
		this.sentinel = $body.find(".it-sentinel")[0];
		this.full_height = 0;
		this.keep_going_until = 0;
		this.running = false;
		this.place();
		// One handler for all KPI pages, so leaving a page never leaves its handler behind.
		if (window.__ac_sticky_handler) {
			window.removeEventListener("scroll", window.__ac_sticky_handler, true);
			window.removeEventListener("resize", window.__ac_sticky_handler);
		}
		window.__ac_sticky_handler = () => this.schedule();
		// Capture phase, so scrolling inside the page container is caught as well as window scrolling.
		window.addEventListener("scroll", window.__ac_sticky_handler, true);
		window.addEventListener("resize", window.__ac_sticky_handler);
	}

	// Frappe's title slides with a short animation after the scroll stops, so keep measuring for a moment.
	schedule() {
		this.keep_going_until = performance.now() + 1500;
		if (this.running) return;
		this.running = true;
		requestAnimationFrame(() => this.loop());
	}

	loop() {
		this.place();
		if (performance.now() < this.keep_going_until) requestAnimationFrame(() => this.loop());
		else this.running = false;
	}

	place() {
		const $sticky = this.$sticky;
		if (!$sticky.is(":visible")) return; // another page is showing
		const navbar = document.querySelector(".navbar");
		const head = document.querySelector(".page-head");
		const floor = navbar ? navbar.getBoundingClientRect().bottom : 48;
		const top = Math.round(Math.max(floor, head ? head.getBoundingClientRect().bottom : 0));
		// Decide "stuck" from the scroll position alone, using the title's full height. The title slides in and
		// out while you scroll, so its live position would flip the bar between stuck and not stuck.
		const rest = Math.round(floor + (head ? head.offsetHeight : 0));
		const stuck = this.sentinel.getBoundingClientRect().top < rest;
		$sticky.css("top", `${top}px`).toggleClass("it-stuck", stuck);
		// The stuck bar is shorter. Keep the page the same height, or a short page shrinks, the browser
		// moves the scroll position, the bar un-sticks and grows again, and it flickers.
		if (!stuck) this.full_height = $sticky.outerHeight();
		$sticky.css("margin-bottom", stuck ? `${Math.max(0, this.full_height - $sticky.outerHeight())}px` : "");
	}
}
