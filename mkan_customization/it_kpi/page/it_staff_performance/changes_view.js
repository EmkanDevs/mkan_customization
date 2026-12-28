// Recent Changes: IT records created or updated in the last 24 hours to 30 days, newest first.
// The full list sits at the top of the Needs Attention tab and revolves slowly by itself. A moving ticker of the
// latest ones sits at the top of the Dashboard and above the list. Its own time window replaces the page's period.

const IT_CHANGE_WINDOWS = [
	[24, "24 hours"],
	[72, "3 days"],
	[168, "7 days"],
	[720, "30 days"],
];
// The record types the list can narrow to. "" shows every type. The server keeps the same list (changes.py).
// Each entry: doctype, label in the picker, and the word for one record in "No task changes".
const IT_CHANGE_TYPES = [
	["", "All records", ""],
	["Helpdesk Request", "Tickets", "ticket"],
	["Task", "Tasks", "task"],
	["Request New SIM", "SIM Requests", "SIM request"],
	["SIM Management", "SIMs", "SIM"],
	["IT Asset Management", "Assets", "asset"],
];
// The two change feeds of the page. Each has its own types and remembers its own choices in the browser, so the
// two tabs can stay open on two screens. The first type is the default.
const IT_MAIN_FEED = {
	title: "Recent Changes", types: IT_CHANGE_TYPES, window_key: "it_kpi_change_window", type_key: "it_kpi_change_type",
};
const IT_PROJECT_FEED = {
	title: "Project and Task Changes",
	types: [["Project,Task", "Projects and tasks", ""], ["Project", "Projects", "project"], ["Task", "Tasks", "task"]],
	window_key: "it_kpi_project_change_window",
	type_key: "it_kpi_project_change_type",
};
// The colour of what happened. Anything else, like "Ticket updated", is amber.
const IT_CHANGE_COLOURS = {
	"New ticket": "green", "New task": "green", "New project": "green", "New SIM request": "green", "New SIM added": "green",
	"New asset added": "green", "Ticket closed": "slate", "Task completed": "slate", "SIM request cancelled": "red",
	"Ticket status changed": "blue", "Task status changed": "blue", "Project status changed": "blue", "Progress updated": "blue",
	"SIM status changed": "blue", "Asset status changed": "blue",
};
// How many of the latest changes the Dashboard ticker shows, and its speed in pixels a second.
const IT_TICKER_ROWS = 15;
const IT_TICKER_SPEED = 60;
// The list shows this many rows and revolves through them at this many pixels a second, all the time. It waits
// only this long after the person scrolls it by hand or after new rows come in at the top.
const IT_FEED_ROWS = 25;
const IT_FEED_SPEED = 20;
const IT_FEED_HOLD_MS = 3000;
// A list with only a few rows moves one row at a time instead: how often, and how long the move takes.
const IT_FEED_STEP_MS = 3500;
const IT_FEED_STEP_MOVE_MS = 800;
const IT_FEED_PAUSE_KEY = "it_kpi_feed_paused";
// How long the border light and the pulsing dot show that a change came in. The rest of the time they are still.
const IT_FRESH_MS = 4500;

function it_mark_fresh($el) {
	ItPage.replay($el, "it-fresh");
	clearTimeout($el.data("it_fresh_timer"));
	$el.data("it_fresh_timer", setTimeout(() => $el.removeClass("it-fresh"), IT_FRESH_MS));
}

function it_change_window(feed = IT_MAIN_FEED) {
	let saved = null;
	try {
		saved = +localStorage.getItem(feed.window_key);
	} catch (e) {}
	return IT_CHANGE_WINDOWS.some(([h]) => h === saved) ? saved : 24;
}

function it_change_doctype(feed = IT_MAIN_FEED) {
	let saved = null;
	try {
		saved = localStorage.getItem(feed.type_key);
	} catch (e) {}
	return feed.types.some(([d]) => d === saved) ? saved : feed.types[0][0];
}

class ItChangesView {
	// on_window is called after the person picks another time window or record type.
	constructor({ parent, call, on_window, feed = IT_MAIN_FEED }) {
		this.call = call; // (method, args) -> Promise
		this.feed = feed;
		this.on_window = on_window;
		this.hours = it_change_window(feed);
		this.doctype = it_change_doctype(feed);
		this.table = new ItPagedTable({
			parent,
			title: feed.title,
			columns: ItChangesView.columns(),
			searchable: true,
			fetch: (offset, limit, search) =>
				this.call("get_recent_changes", { hours: this.hours, doctype: this.doctype, limit, offset, search }),
			on_render: () => this.scroll && this.scroll.drawn(),
			empty: () => this.empty(),
		});
		this.table.size = IT_FEED_ROWS;
		this.table.$root.addClass("it-changes");
		this.table.$root.find(".it-title").append(` <span class="it-live-tag" title="${__("Updates by itself when a record changes")}">${__("Live")}</span>`);
		this.table.$root.on("click", ".it-change-window", (e) => this.set_window(+$(e.currentTarget).data("hours")));
		this.table.$root.on("click", ".it-feed-pause", () => this.toggle_pause());
		this.table.$root.on("change", ".it-change-type", (e) => this.set_doctype(e.target.value));
		this.table.$root.on("click", ".it-change-all", () => this.set_doctype(feed.types[0][0]));
		this.scroll = new ItAutoScroll(this.table.$root.find(".it-body")[0], it_feed_paused());
		this.render_windows();
	}

	static columns() {
		const e = ItUi.esc;
		return [
			// The coloured bar at the row's left edge has the colour of what happened.
			{ label: "When", cell: (r) =>
				`<span class="it-ev-bar it-ev-${IT_CHANGE_COLOURS[r.event] || "amber"}"></span>`
				+ comment_when(r.changed_at) }, // Frappe keeps "5 minutes ago" up to date
			{ label: "What Happened", cell: (r) => ItUi.pill(r.event, IT_CHANGE_COLOURS[r.event] || "amber") },
			{ label: "Document", cell: (r) =>
				`<a class="it-doc" data-doctype="${e(r.doctype)}" data-name="${e(r.name)}"><b>${e(r.name)}</b></a>` },
			{ label: "Title", cell: (r) => e(r.title || "-") },
			{ label: "What Changed", cell: (r) => (r.change ? `<span class="it-change-text">${e(r.change)}</span>` : "-") },
			{ label: "Status Now", cell: (r) => e(__(r.status || "-")) },
			{ label: "Changed By", cell: (r) => ItUi.people(r.by) },
		];
	}

	load() {
		this.table.clear_search();
		this.seen = null;
		this.table.load(0).then((data) => this.remember(data, true));
	}

	// A live update keeps the page and the search, and marks the rows that are new since the last load.
	live() {
		const before = this.seen;
		this.table.load(this.table.offset).then((data) => {
			let fresh = 0;
			if (before && data) {
				this.table.$root.find(".it-body tbody tr").each((i, tr) => {
					if (data.rows[i] && !before.has(ItChangesView.key(data.rows[i]))) {
						ItChangesView.mark(tr);
						fresh++;
					}
				});
			}
			// New rows come in at the top, so bring the top into view.
			if (fresh) {
				this.scroll.to_top();
				it_mark_fresh(this.table.$root);
			}
			this.remember(data);
		});
	}

	// `rise` makes the rows of a fresh list rise in one after another. A live update only moves the new rows.
	remember(data, rise = false) {
		if (!data) return;
		this.seen = new Set(data.rows.map(ItChangesView.key));
		if (rise) ItChangesView.rise(this.table.$root.find(".it-body tbody tr:not(.it-loop-copy)"));
	}

	static rise($rows) {
		if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
		$rows.each((i, tr) => $(tr).addClass("it-row-rise").css("--it-delay", `${Math.min(i, IT_RISE_MAX) * IT_RISE_STEP_MS}ms`));
		setTimeout(() => $rows.removeClass("it-row-rise"), 1500);
	}

	static key(row) {
		return `${row.doctype}|${row.name}|${row.changed_at}`;
	}

	static mark(tr) {
		$(tr).addClass("it-live-new");
		setTimeout(() => $(tr).removeClass("it-live-new"), IT_LIVE_MARK_MS);
	}

	set_window(hours) {
		if (hours === this.hours) return;
		this.hours = hours;
		try {
			localStorage.setItem(this.feed.window_key, hours);
		} catch (e) {}
		this.render_windows();
		this.seen = null;
		this.table.load(0).then((data) => this.remember(data, true));
		if (this.on_window) this.on_window();
	}

	// An empty list names the type and the window, and offers all types when one is picked.
	empty() {
		const window = __((IT_CHANGE_WINDOWS.find(([h]) => h === this.hours) || [])[1]);
		const type = this.feed.types.find(([d]) => d === this.doctype);
		if (type === this.feed.types[0]) return ItUi.empty(__("No changes in the last {0}", [window]), "Try a longer time window.", "");
		return ItUi.empty(__("No {0} changes in the last {1}", [__(type[2]), window]),
			"Try another record type or a longer time window.", `<a class="it-change-all">${__("Show all records")}</a>`);
	}

	// Shows one record type only, or all. The choice is kept in the browser, like the time window.
	set_doctype(doctype) {
		if (doctype === this.doctype) return;
		this.doctype = doctype;
		try {
			localStorage.setItem(this.feed.type_key, doctype);
		} catch (e) {}
		this.render_windows();
		this.table.clear_search();
		this.seen = null;
		this.table.load(0).then((data) => this.remember(data, true));
		if (this.on_window) this.on_window();
	}

	toggle_pause() {
		const paused = !this.scroll.paused;
		this.scroll.set_paused(paused);
		try {
			localStorage.setItem(IT_FEED_PAUSE_KEY, paused ? "1" : "0");
		} catch (e) {}
		this.render_windows();
	}

	render_windows() {
		const buttons = IT_CHANGE_WINDOWS.map(([hours, label]) =>
			`<a class="it-change-window btn btn-xs ${hours === this.hours ? "btn-primary" : "btn-default"}" data-hours="${hours}">${__(label)}</a>`
		).join(" ");
		const paused = this.scroll.paused;
		const pause = `<a class="it-feed-pause btn btn-xs btn-default" title="${paused
			? __("Move the list by itself") : __("Stop the list from moving")}">${paused ? "&#9654; " + __("Play") : "&#10074;&#10074; " + __("Pause")}</a>`;
		const types = this.feed.types.map(([doctype, label]) =>
			`<option value="${doctype}" ${doctype === this.doctype ? "selected" : ""}>${__(label)}</option>`).join("");
		const type = `<select class="it-change-type form-control input-xs" title="${__("Show one type of record")}">${types}</select>`;
		this.table.set_actions(`<span class="it-change-windows">${type} ${pause} ${buttons}</span>`);
	}
}

// A person who asked the browser for less motion starts paused. Their own choice on the page wins after that.
function it_feed_paused() {
	let saved = null;
	try {
		saved = localStorage.getItem(IT_FEED_PAUSE_KEY);
	} catch (e) {}
	if (saved !== null) return saved === "1";
	return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

// Makes the list move by itself. It stops only while the mouse is on the box (so a row can be clicked), and waits a
// moment after the person scrolls by hand or after new rows come in. There are two ways of moving:
// - a long list revolves: the rows move up without stopping, and a copy of the rows under them closes the circle;
// - a short list steps: the top row leaves and comes back in at the bottom. A copy would be on screen together with
//   the row itself here, so the same record would show twice.
class ItAutoScroll {
	constructor(el, paused) {
		this.el = el;
		this.paused = paused;
		this.loop = 0; // height of one copy of the rows; 0 while the list does not revolve
		this.steps = false; // true while the list moves one row at a time
		this.until = 0;
		$(el).on("mouseenter", () => (this.hovered = true)).on("mouseleave", () => (this.hovered = false));
		$(el).on("wheel touchstart mousedown keydown", () => this.hold());
		requestAnimationFrame((t) => this.tick(t));
	}

	set_paused(paused) {
		this.paused = paused;
		this.refresh();
	}

	hold() {
		this.until = performance.now() + IT_FEED_HOLD_MS;
	}

	// New rows came in at the top. Show them, and stay there a while so people see them.
	to_top() {
		this.el.scrollTo({ top: 0, behavior: "smooth" });
		this.hold();
	}

	// The rows were drawn again, newest first.
	drawn() {
		this.rows = $(this.el).find("tbody > tr").get();
		this.refresh();
	}

	// Measures the rows and picks the way of moving. Rows that stepped to the bottom go back to their place.
	refresh() {
		const $body = $(this.el).find("tbody");
		const rows = this.rows || [];
		this.moving = null;
		$body.children("tr.it-loop-copy").remove();
		rows.forEach((tr) => {
			tr.getAnimations().forEach((a) => a.cancel());
			$body.append(tr);
		});
		this.el.style.maxHeight = "";
		this.loop = 0;
		this.steps = false;
		if (!this.paused && rows.length > 1) this.start($body, rows);
		$(this.el).toggleClass("it-revolving", this.loop > 0);
		this.pos = this.el.scrollTop;
		this.focus = null;
		this.spotlight();
	}

	start($body, rows) {
		const last = rows[rows.length - 1];
		const head = rows[0].offsetTop; // the table header sits above the rows inside the box
		const height = last.offsetTop + last.offsetHeight - head;
		const box = parseFloat(getComputedStyle(this.el).maxHeight) || 0;
		if (height <= 0) return;
		// While the circle turns, a row and its copy are both in view unless the rows are taller than the box by a row.
		const tallest = Math.max(...rows.map((tr) => tr.offsetHeight));
		if (box && height < box - head + tallest) {
			this.steps = true;
			this.el.style.maxHeight = "none";
			this.next_step = performance.now() + IT_FEED_STEP_MS;
			return;
		}
		$(rows).clone().addClass("it-loop-copy").removeClass("it-live-new it-row-rise").attr("aria-hidden", "true").appendTo($body);
		this.loop = $body.children("tr.it-loop-copy")[0].offsetTop - head;
	}

	// The top row fades out while the others move up over it, then it comes in at the bottom.
	step() {
		const rows = $(this.el).find("tbody > tr").get();
		const [first, ...others] = rows;
		const timing = { duration: IT_FEED_STEP_MOVE_MS, easing: "ease-in-out", fill: "forwards" };
		const up = `translateY(-${first.offsetHeight}px)`;
		const moves = [first.animate([{ opacity: 1 }, { opacity: 0, offset: 0.5 }, { opacity: 0 }], timing)];
		others.forEach((tr) => moves.push(tr.animate([{ transform: "none" }, { transform: up }], timing)));
		const moving = (this.moving = {});
		Promise.all(moves.map((m) => m.finished)).then(() => {
			if (this.moving !== moving) return; // the rows were drawn again meanwhile
			moves.forEach((m) => m.cancel());
			first.parentNode.appendChild(first);
			first.animate([{ opacity: 0, transform: "translateY(12px)" }, { opacity: 1, transform: "none" }],
				{ duration: IT_FEED_STEP_MOVE_MS / 2, easing: "ease-out" });
			this.moving = null;
		}, () => {}); // refresh() cancelled the move and put the rows back
	}

	// While the list turns it looks like a drum: each row gets --it-d, its distance from the middle of the box
	// (-1 at the top edge, 0 in the middle, 1 at the bottom edge), and --it-a, the same without the sign. The CSS
	// tips, shrinks and fades a row by those, and lights up the row in the middle, like the front of a wheel.
	spotlight() {
		const el = this.el;
		let found = null;
		const shaped = new Set();
		if (this.loop) {
			const head = el.querySelector("thead");
			const top = el.scrollTop + (head ? head.offsetHeight : 0);
			const bottom = el.scrollTop + el.clientHeight;
			const middle = (top + bottom) / 2;
			const half = Math.max(1, (bottom - top) / 2);
			for (const tr of el.querySelectorAll("tbody > tr")) {
				const centre = tr.offsetTop + tr.offsetHeight / 2;
				if (centre < top - tr.offsetHeight || centre > bottom + tr.offsetHeight) continue;
				const d = Math.max(-1.2, Math.min(1.2, (centre - middle) / half));
				tr.style.setProperty("--it-d", d.toFixed(3));
				tr.style.setProperty("--it-a", Math.abs(d).toFixed(3));
				shaped.add(tr);
				if (!found && tr.offsetTop <= middle && tr.offsetTop + tr.offsetHeight > middle) found = tr;
			}
		}
		// Rows that left the box go back to flat.
		(this.shaped || []).forEach((tr) => {
			if (!shaped.has(tr)) {
				tr.style.removeProperty("--it-d");
				tr.style.removeProperty("--it-a");
			}
		});
		this.shaped = shaped;
		if (found === this.focus) return;
		$(el).find("tr.it-focus").removeClass("it-focus");
		if (found) found.classList.add("it-focus");
		this.focus = found;
	}

	tick(now) {
		const step = this.last ? Math.min(now - this.last, 100) / 1000 : 0;
		this.last = now;
		requestAnimationFrame((t) => this.tick(t));
		const el = this.el;
		// A list drawn while its tab was hidden measured 0 high, so measure again when it shows.
		const shown = !!el.offsetParent;
		if (shown && !this.shown) this.refresh();
		this.shown = shown;
		if (this.steps) {
			if (this.hovered || !shown || document.hidden || now < this.until) this.next_step = Math.max(this.next_step, now + IT_FEED_HOLD_MS / 3);
			else if (!this.moving && now >= this.next_step) {
				this.next_step = now + IT_FEED_STEP_MS;
				this.step();
			}
			return;
		}
		// Nothing to do when paused, hidden (another tab), under the mouse, waiting, or with fewer than 2 rows.
		if (!this.loop || this.hovered || !el.offsetParent || now < this.until) {
			this.pos = el.scrollTop;
			return;
		}
		// scrollTop keeps whole pixels in some browsers, so count the slow movement separately.
		this.pos += IT_FEED_SPEED * step;
		if (this.pos >= this.loop) this.pos -= this.loop;
		el.scrollTop = this.pos;
		this.spotlight();
	}
}

// A strip that scrolls the latest changes past, like a news ticker, on the Dashboard and above the full list.
// It stops while the mouse is on it, and a click on a record opens it. "See all" opens the full list, when given.
// A change that arrives while the page is open starts the strip again from the left, marked "New".
class ItTicker {
	// `feed` names the change feed whose time window the strip follows. With `follow_type` it also shows only the
	// record type picked in that feed's list, for a strip that sits above the list.
	constructor({ parent, call, on_see_all, feed = IT_MAIN_FEED, follow_type = feed !== IT_MAIN_FEED }) {
		this.call = call;
		this.feed = feed;
		this.follow_type = follow_type;
		this.$root = $(`
			<div class="it-ticker">
				<span class="it-ticker-label">${__("Latest")}</span>
				<div class="it-ticker-window"><div class="it-ticker-track"></div></div>
				${on_see_all ? `<a class="it-ticker-all">${__("See all")}</a>` : ""}
			</div>`).appendTo(parent);
		if (on_see_all) this.$root.on("click", ".it-ticker-all", () => on_see_all());
		// Another width can change whether the items fit, and a strip in a hidden tab has no width yet.
		new ResizeObserver(() => this.fit()).observe(this.$root.find(".it-ticker-window")[0]);
	}

	load() {
		const hours = it_change_window(this.feed);
		const doctype = this.follow_type ? it_change_doctype(this.feed) : "";
		const token = (this.token = (this.token || 0) + 1);
		this.call("get_recent_changes", { hours, doctype, limit: IT_TICKER_ROWS, offset: 0 }).then((data) => {
			if (token !== this.token) return;
			// Only a reload with the same window and type marks rows as new. Anything else marks nothing.
			const before = this.hours === hours && this.doctype === doctype ? this.seen : null;
			this.hours = hours;
			this.doctype = doctype;
			this.seen = new Set(data.rows.map(ItChangesView.key));
			this.render(data.rows, hours, before);
		});
	}

	render(rows, hours, before) {
		const label = (IT_CHANGE_WINDOWS.find(([h]) => h === hours) || [])[1];
		const $track = this.$root.find(".it-ticker-track");
		if (!rows.length) {
			this.items = "";
			$track.removeClass("it-moving it-single").html(`<span class="it-ticker-item text-muted">${__("No changes in the last {0}", [__(label)])}</span>`);
			return;
		}
		const e = ItUi.esc;
		const items = rows.map((r) => {
			const fresh = before && !before.has(ItChangesView.key(r));
			return `
			<span class="it-ticker-item ${fresh ? "it-ticker-new" : ""}">
				${fresh ? `<span class="it-ticker-badge">${__("New")}</span>` : ""}
				${ItUi.pill(r.event, IT_CHANGE_COLOURS[r.event] || "amber")}
				<a class="it-doc" data-doctype="${e(r.doctype)}" data-name="${e(r.name)}"><b>${e(r.name)}</b></a>
				${r.title ? `<span>${e(r.title)}</span>` : ""}
				<span class="text-muted">${e(r.by || "")}, ${comment_when(r.changed_at)}</span>
			</span>`;
		}).join("");
		this.items = `<span class="it-ticker-copy">${items}</span>`;
		if (items.includes("it-ticker-new")) it_mark_fresh(this.$root);
		this.width = null;
		this.fit();
	}

	// Many items: two copies side by side, moved left by one copy's width, loop without a jump. Few items would show
	// next to their copy, so the same record would be there twice. Those cross the strip once, then come in again.
	fit() {
		const $window = this.$root.find(".it-ticker-window");
		const room = $window[0].clientWidth;
		if (!this.items || !room || room === this.width) return;
		this.width = room;
		const $track = $window.find(".it-ticker-track").removeClass("it-moving it-single").html(this.items);
		const width = $track[0].scrollWidth;
		const widest = Math.max(...$track.find(".it-ticker-item").get().map((el) => el.offsetWidth));
		const single = width < room + widest;
		if (!single) $track.append($(this.items).attr("aria-hidden", "true"));
		const distance = single ? width + room : width;
		const seconds = Math.max(single ? 0 : 20, distance / IT_TICKER_SPEED);
		void $track[0].offsetWidth;
		// Start with the newest change at the left edge. A single pass begins at the right edge, so skip that part once.
		$track.css({
			"--it-from": `${room}px`,
			"animation-duration": `${seconds}s`,
			"animation-delay": single ? `-${(room / distance) * seconds}s` : "0s",
		}).addClass(single ? "it-moving it-single" : "it-moving");
	}
}
