// A trend chart with a picker for what it shows, its shape and its grouping. The choice is remembered.
// Used by every tab, so each tab only says which measures it has.

const PPD_CHART_TYPES = [["line", "Line"], ["area", "Area"], ["bar", "Bars"], ["table", "Table"]];
const PPD_CHART_GROUPS = [["day", "By day"], ["week", "By week"], ["month", "By month"]];
const PPD_CHART_COLOUR = "#2563eb";
const PPD_CHART_RETRY_MS = 100; // how long a redraw waits for the entry animation of its chart (the library runs it for 250 ms)

class PpdTrend {
	// measures: [[key, label, kind]] where kind is "money" or "count". The trend data holds `dates` and one list per key.
	constructor({ parent, title, measures }) {
		this.measures = measures;
		this.chart = { type: this.saved("type", "line"), group: this.saved("group", "day"), measure: measures[0][0] };
		this.$root = $(`
			<div class="kpi-box it-chart-box">
				<div class="kpi-box-title"><span>${__(title)}</span><span class="it-chart-controls">${this.controls()}</span></div>
				<div class="it-trend"></div>
			</div>`).appendTo(parent);
		["type", "group", "measure"].forEach((key) =>
			this.$root.on("change", `.it-chart-${key}`, (e) => this.set_chart(key, e.target.value)));
	}

	render(trend) {
		this.trend = trend;
		this.draw();
	}

	controls() {
		const options = (items, current) => items.map(([key, label]) =>
			`<option value="${key}" ${key === current ? "selected" : ""}>${__(label)}</option>`).join("");
		const c = this.chart;
		return `<select class="it-chart-measure form-control input-xs">${options(this.measures, c.measure)}</select>
			<select class="it-chart-type form-control input-xs">${options(PPD_CHART_TYPES, c.type)}</select>
			<select class="it-chart-group form-control input-xs">${options(PPD_CHART_GROUPS, c.group)}</select>`;
	}

	saved(key, fallback) {
		try {
			return localStorage.getItem(`ppd_chart_${key}`) || fallback;
		} catch (e) {
			return fallback;
		}
	}

	set_chart(key, value) {
		this.chart[key] = value;
		if (key !== "measure") {
			try {
				localStorage.setItem(`ppd_chart_${key}`, value);
			} catch (e) {}
		}
		this.draw();
	}

	draw() {
		// Drop the old chart first, or its resize watcher fires on a removed element.
		if (this.chart_obj) {
			try { this.chart_obj.destroy(); } catch (e) {}
			this.chart_obj = null;
		}
		const el = this.$root.find(".it-trend").empty()[0];
		const { measure, type, group } = this.chart;
		const values = this.trend && this.trend[measure];
		if (!values || !values.some(Boolean)) {
			el.innerHTML = PpdUi.empty();
			return;
		}
		const grouped = this.group(this.trend.dates, values);
		if (type === "table") return this.draw_table(el, grouped);
		// Each chart gets its own element, so a chart that is still finishing cannot touch the next one.
		const host = el.appendChild(document.createElement("div"));
		this.chart_obj = PpdTrend.guard(this.draw_axis_chart(host, grouped, type, group));
	}

	// The chart library keeps redrawing on window resize, even for a chart that was replaced a moment ago,
	// and then fails on its removed element. A replaced chart must simply stop drawing.
	// It also fails when a resize lands in the entry animation of a live chart: the library has swapped its svg for an
	// animated copy and cannot find the svg to remove. That redraw waits until the svg is back.
	static guard(chart) {
		const draw = chart.draw.bind(chart);
		const destroy = chart.destroy.bind(chart);
		chart.draw = (...args) => {
			if (chart.dead || !chart.parent.isConnected) return;
			return PpdTrend.animating(chart) ? PpdTrend.redraw_later(chart, args) : draw(...args);
		};
		chart.destroy = () => {
			chart.dead = true;
			clearTimeout(chart.redraw_timer);
			destroy();
		};
		return chart;
	}

	static animating(chart) {
		return !!chart.svg && chart.svg.parentNode !== chart.container;
	}

	// One pending redraw at most: the last resize wins.
	static redraw_later(chart, args) {
		clearTimeout(chart.redraw_timer);
		chart.redraw_timer = setTimeout(() => chart.draw(...args), PPD_CHART_RETRY_MS);
	}

	// Sum the daily values into weeks (Monday start) or months.
	group(dates, values) {
		const mode = this.chart.group;
		if (mode === "day") return { labels: dates.map((d) => moment(d).format("DD/MM")), values };
		const key = (d) => (mode === "week" ? moment(d).startOf("isoWeek") : moment(d).startOf("month")).format("YYYY-MM-DD");
		const keys = [...new Set(dates.map(key))];
		const label = (k) => (mode === "week" ? `${__("Wk")} ${moment(k).format("DD/MM")}` : moment(k).format("MMM YY"));
		const totals = Object.fromEntries(keys.map((k) => [k, 0]));
		dates.forEach((d, i) => (totals[key(d)] += values[i]));
		return { labels: keys.map(label), values: keys.map((k) => Math.round(totals[k] * 100) / 100) };
	}

	// Line, area and bars share one setup. Dots only show while the points stay readable.
	draw_axis_chart(el, { labels, values }, type) {
		const name = this.label();
		return new frappe.Chart(el, {
			type: type === "bar" ? "bar" : "line",
			height: 260,
			colors: [PPD_CHART_COLOUR],
			axisOptions: { xIsSeries: true, xAxisMode: "tick", yAxisMode: "span" },
			lineOptions: { regionFill: type === "area" ? 1 : 0, hideDots: labels.length > 31 ? 1 : 0, dotSize: 4 },
			barOptions: { spaceRatio: 0.4 },
			data: { labels, datasets: [{ name, values }] },
		});
	}

	draw_table(el, { labels, values }) {
		const money = this.kind() === "money";
		const show = (v) => (money ? PpdUi.money(v) : PpdUi.number(v));
		const rows = labels.map((label, i) =>
			`<tr><td>${PpdUi.esc(label)}</td><td class="num">${values[i] ? show(values[i]) : `<span class="text-muted">0</span>`}</td></tr>`);
		rows.push(`<tr class="kpi-total"><td>${__("Total")}</td><td class="num">${show(values.reduce((a, b) => a + b, 0))}</td></tr>`);
		el.innerHTML = `<div class="kpi-scroll" style="max-height:340px;overflow:auto">${PpdUi.table([["Period"], [this.label(), true]], rows)}</div>`;
	}

	label() {
		return __(this.measures.find(([key]) => key === this.chart.measure)[1]);
	}

	kind() {
		return this.measures.find(([key]) => key === this.chart.measure)[2];
	}
}
