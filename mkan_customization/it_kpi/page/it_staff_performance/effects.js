// Motion for the summary cards, in one place, so the views only draw plain html. It replaces the older count-up
// from zero, which skipped live updates.
// - A card that shows for the first time on a tab rises in, a little after the one before it, and its number counts
//   up from 0.
// - A card drawn again with a new number, after a live update or a filter change, counts from the old number to the
//   new one. A card with the same number does not move.
// - A red Needs Attention card with a count above 0 has a soft ring around its icon.
// - A card tilts toward the mouse, with a soft light where the mouse is.
// It watches the page for new cards, so every tab gets the same effects. People who ask for less motion see the
// final numbers at once, and nothing tilts.

const IT_COUNT_MS = 800;
const IT_RISE_STEP_MS = 45; // delay between one card and the next as they rise in
const IT_RISE_MAX = 12; // cards after this many rise together
const IT_TILT_DEG = 6; // how far a card tilts at its edge

class ItEffects {
	constructor($root) {
		this.$root = $root;
		this.values = {}; // "tab|title#n" -> the number last shown
		this.still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
		new MutationObserver(() => this.schedule()).observe($root[0], { childList: true, subtree: true });
		if (!this.still) this.bind_tilt();
	}

	bind_tilt() {
		this.$root.on("mousemove", ".kpi-stat", (e) => {
			const card = e.currentTarget;
			const box = card.getBoundingClientRect();
			const x = (e.clientX - box.left) / box.width - 0.5;
			const y = (e.clientY - box.top) / box.height - 0.5;
			card.classList.add("it-tilt");
			card.style.transform = `perspective(700px) rotateX(${(-y * IT_TILT_DEG).toFixed(2)}deg) `
				+ `rotateY(${(x * IT_TILT_DEG).toFixed(2)}deg) translateY(-3px)`;
			card.style.setProperty("--it-mx", `${Math.round((x + 0.5) * 100)}%`);
			card.style.setProperty("--it-my", `${Math.round((y + 0.5) * 100)}%`);
		});
		this.$root.on("mouseleave", ".kpi-stat", (e) => {
			e.currentTarget.classList.remove("it-tilt");
			e.currentTarget.style.transform = "";
		});
	}

	// Many nodes change in one draw. Look at the cards once, after the draw.
	schedule() {
		if (this.pending) return;
		this.pending = true;
		requestAnimationFrame(() => {
			this.pending = false;
			this.scan();
		});
	}

	scan() {
		const seen = {};
		this.$root.find(".kpi-stat").each((_, card) => {
			const tab = ($(card).closest("[class^='kpi-tab-']").attr("class") || "").split(" ")[0];
			const title = $(card).find(".kpi-stat-title").text().trim();
			const key = `${tab}|${title}`;
			seen[key] = (seen[key] || 0) + 1;
			if (card.dataset.fx) return; // done already; its own count changes its text
			card.dataset.fx = "1";
			const full = `${key}#${seen[key]}`;
			const $value = $(card).find(".kpi-stat-value");
			const text = $value.text().trim();
			$value.attr("data-final", text);
			const before = this.values[full];
			this.values[full] = text;
			this.mark_alert(card, text);
			if (this.still) return;
			if (before === undefined) {
				$(card).addClass("it-rise").css("animation-delay", `${Math.min($(card).index(), IT_RISE_MAX) * IT_RISE_STEP_MS}ms`);
				setTimeout(() => $(card).removeClass("it-rise").css("animation-delay", ""), 1200);
				ItEffects.count($value[0], "0", text);
			} else if (before !== text) {
				ItEffects.count($value[0], before, text);
			}
		});
	}

	mark_alert(card, text) {
		const red = $(card).hasClass("kpi-red") && $(card).closest(".kpi-tab-attention").length > 0;
		const value = ItEffects.parse(text);
		$(card).toggleClass("it-alert", red && !!value && value.number > 0);
	}

	// "1,234", "40.5%" or "3.2 days" as {number, decimals, suffix}. Anything else (like "-") is null.
	static parse(text) {
		const match = /^(-?[\d,]*\.?\d+)(.*)$/.exec(text || "");
		if (!match) return null;
		const digits = match[1].replace(/,/g, "");
		return { number: parseFloat(digits), decimals: (digits.split(".")[1] || "").length, suffix: match[2] };
	}

	// Counts the element's number from `from` to `to`, keeping the final text exactly as drawn.
	static count(el, from, to) {
		const start = ItEffects.parse(from);
		const end = ItEffects.parse(to);
		if (!end || (start && start.number === end.number)) return;
		const begin = start ? start.number : 0;
		// Math.abs keeps a passing 0 from showing as "-0".
		const format = (n) => (Math.abs(n) < 1e-9 ? 0 : n).toLocaleString(undefined, {
			minimumFractionDigits: end.decimals, maximumFractionDigits: end.decimals,
		}) + end.suffix;
		const t0 = performance.now();
		const step = (now) => {
			if (el.dataset.final !== to) return; // a newer draw took over
			const p = Math.min(1, (now - t0) / IT_COUNT_MS);
			const eased = 1 - Math.pow(1 - p, 3);
			el.textContent = p < 1 ? format(begin + (end.number - begin) * eased) : to;
			if (p < 1) requestAnimationFrame(step);
		};
		el.textContent = format(begin);
		requestAnimationFrame(step);
	}
}
