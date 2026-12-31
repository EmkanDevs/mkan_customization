// Shared UI parts. Styles come from the warehouse kpi-*, IT it-* and Purchasing pu-* classes (see the main file).

class PpdUi {
	static currency = null; // set by the page from the server

	static esc(value) {
		return frappe.utils.escape_html(value == null ? "" : String(value));
	}

	static money(value, decimals = 2) {
		return format_currency(value || 0, PpdUi.currency, decimals);
	}

	static number(value) {
		return Number(value || 0).toLocaleString(undefined, { maximumFractionDigits: 2 });
	}

	static date(value) {
		return value ? moment(value).format("DD MMM YYYY") : "-";
	}

	// An empty box says what is missing and what to try. The reset link only shows while a filter is set.
	static empty(title = "No data for these filters", hint = "Try a wider period, or clear the filters.",
		action = `<a class="it-empty-reset">${__("Clear filters")}</a>`) {
		return `<div class="kpi-empty it-empty">
			<svg class="it-empty-icon" width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor"
				stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
				<path d="M22 12h-6l-2 3h-4l-2-3H2"></path>
				<path d="M5.45 5.11L2 12v6a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"></path>
			</svg>
			<div class="it-empty-title">${PpdUi.esc(__(title))}</div>
			<div class="it-empty-hint">${PpdUi.esc(__(hint))}</div>
			${action}
		</div>`;
	}

	// Grey boxes in the shape of cards, shown until the first data arrives.
	static skeleton(count) {
		return Array.from({ length: count }, () => `<div class="pu-skel"><i></i><i></i><i></i></div>`).join("");
	}

	// A summary card. `colour` is one of navy, blue, green, amber, purple, red, teal.
	// `sub` is shown as it is, so the caller translates it. `drill` is optional: where a click should go.
	static stat(title, value, sub, colour, drill, icon = "doc", extra = "") {
		return `
			<div class="kpi-stat kpi-${colour}" ${PpdUi.drill_attr(drill)}>
				<span class="it-card-icon">${PpdUi.icon(icon)}</span>
				<div class="kpi-stat-title">${PpdUi.esc(__(title))}</div>
				<div class="kpi-stat-value">${typeof value === "number" ? value.toLocaleString() : PpdUi.esc(value)}</div>
				<div class="kpi-stat-sub">${PpdUi.esc(sub)}</div>${extra}
			</div>`;
	}

	// A small arrow against the previous period. Nothing to compare with shows no arrow.
	static change(now, before, tip) {
		if (!before && !now) return "";
		if (!before) return `<span class="pu-change pu-new" title="${PpdUi.esc(tip)}">${__("New")}</span>`;
		const pct = Math.round(((now - before) / before) * 100);
		const dir = pct > 0 ? "up" : pct < 0 ? "down" : "flat";
		const mark = { up: "\u25B2", down: "\u25BC", flat: "=" }[dir];
		// A jump from almost nothing is not a useful percentage.
		const shown = Math.abs(pct) > 999 ? ">999" : Math.abs(pct);
		return `<span class="pu-change pu-${dir}" title="${PpdUi.esc(tip)}">${mark} ${shown}%</span>`;
	}

	// A small "?" that explains a number. Hover shows it, a tap shows it as an alert (see the page).
	static hint(text) {
		return text ? ` <span class="pu-hint" tabindex="0" title="${PpdUi.esc(__(text))}">?</span>` : "";
	}

	// Feather icons, drawn inline so nothing is downloaded.
	static icon(kind, size = 18) {
		const paths = {
			download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path><polyline points="7 10 12 15 17 10"></polyline><line x1="12" y1="15" x2="12" y2="3"></line>',
			doc: '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"></path><polyline points="14 2 14 8 20 8"></polyline><line x1="16" y1="13" x2="8" y2="13"></line><line x1="16" y1="17" x2="8" y2="17"></line>',
			check: '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline>',
			clock: '<circle cx="12" cy="12" r="10"></circle><polyline points="12 6 12 12 16 14"></polyline>',
			alert: '<circle cx="12" cy="12" r="10"></circle><line x1="12" y1="8" x2="12" y2="12"></line><line x1="12" y1="16" x2="12.01" y2="16"></line>',
			money: '<line x1="12" y1="1" x2="12" y2="23"></line><path d="M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"></path>',
			flag: '<path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"></path><line x1="4" y1="22" x2="4" y2="15"></line>',
			external: '<path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"></path><polyline points="15 3 21 3 21 9"></polyline><line x1="10" y1="14" x2="21" y2="3"></line>',
			box: '<path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"></path><polyline points="3.27 6.96 12 12.01 20.73 6.96"></polyline><line x1="12" y1="22.08" x2="12" y2="12"></line>',
		};
		return `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
			stroke-linecap="round" stroke-linejoin="round">${paths[kind]}</svg>`;
	}

	// ---- people: a coloured circle with initials, then the name

	static avatar(name) {
		const words = String(name).replace(/\s+/g, " ").trim().split(" ");
		const initials = ((words[0] || "")[0] || "") + ((words.length > 1 ? words[words.length - 1][0] : "") || "");
		let hash = 0;
		for (const ch of String(name)) hash = (hash * 31 + ch.charCodeAt(0)) % 360;
		return `<span class="it-avatar" style="background:hsl(${hash}, 52%, 44%)">${PpdUi.esc(initials.toUpperCase())}</span>`;
	}

	static person(name) {
		return name ? `<span class="it-person">${PpdUi.avatar(name)}${PpdUi.esc(name)}</span>` : `<span class="text-muted">-</span>`;
	}

	// ---- drill: clickable things carry their target as JSON in data-drill

	static drill_attr(drill) {
		return drill ? `data-drill="${PpdUi.esc(JSON.stringify(drill))}"` : "";
	}

	static read_drill(element) {
		return JSON.parse($(element).attr("data-drill"));
	}

	// Outline the cards whose drill matches what the list below shows.
	static mark_active($scope, matches) {
		$scope.find(".kpi-stat[data-drill]").each((_, el) => {
			$(el).toggleClass("it-active", matches(PpdUi.read_drill(el)));
		});
	}

	// Horizontal bars. `rows` is [[label, count, colour?, drill?], ...]. A bar with a drill opens its records on click.
	static bars(rows) {
		const max = Math.max(1, ...rows.map((r) => r[1]));
		return rows.map(([label, count, colour, drill]) => `
			<div class="kpi-bar-row" ${PpdUi.drill_attr(drill)}>
				<span class="kpi-bar-label">${PpdUi.esc(__(label))}</span>
				<span class="kpi-bar-track"><span class="kpi-bar-fill ${colour ? `it-fill-${colour}` : ""}" style="width:${(count / max) * 100}%"></span></span>
				<b class="kpi-bar-count">${count}</b>
			</div>`).join("") || PpdUi.empty();
	}

	static table(head, body) {
		if (!body.length) return PpdUi.empty();
		const th = head.map(([label, num, hint]) => `<th class="${num ? "num" : ""}">${PpdUi.esc(__(label))}${PpdUi.hint(hint)}</th>`).join("");
		return `<table class="kpi-table"><thead><tr>${th}</tr></thead><tbody>${body.join("")}</tbody></table>`;
	}

	// A progress bar with no number, like the percent columns of the desk list. The value is in the tooltip.
	static progress(percent, label) {
		const value = Math.max(0, Math.min(100, Math.round(Number(percent) || 0)));
		return `<span class="ppd-progress" role="progressbar" aria-label="${this.esc(__(label))}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${value}" title="${this.esc(__(label))}: ${value}%"><span class="ppd-progress-fill" style="width:${value}%"></span></span>`;
	}

	// Green for done, amber for waiting, red for stopped or problem. Anything unknown stays neutral.
	static pill(status) {
		const done = /^(Submitted|Paid|Completed|Approved|Ordered|Received|Delivered|Issued|Invoiced|No Pending)$/;
		const waiting = /^(Draft|Pending|Partially|Partly|To |Initiated|Requested|On Hold)/;
		const stopped = /^(Cancelled|Rejected|Stopped|Closed|Failed|Expired)$/;
		const colour = done.test(status) ? "green" : waiting.test(status) ? "amber" : stopped.test(status) ? "red" : "slate";
		return `<span class="kpi-pill kpi-pill-${colour}">${PpdUi.esc(__(status || "-"))}</span>`;
	}

	// Any card added to the page counts up from zero. Skipped for people who ask for less motion, and for text such as amounts.
	static count_up(card) {
		const el = card.querySelector(".kpi-stat-value");
		if (!el || el.dataset.counted) return;
		el.dataset.counted = "1";
		const text = el.textContent.trim();
		const target = parseFloat(text.replace(/,/g, ""));
		if (!/^[\d,]+$/.test(text) || !isFinite(target) || target === 0 || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
		const started = performance.now();
		const step = (now) => {
			const t = Math.min(1, (now - started) / 650);
			el.textContent = Math.round(target * (1 - Math.pow(1 - t, 3))).toLocaleString();
			if (t < 1) requestAnimationFrame(step);
			else el.textContent = text;
		};
		requestAnimationFrame(step);
	}
}
