// Filter bar. No Apply button: any change refreshes after a debounce.

const PPD_DEBOUNCE_MS = 400;
const PPD_PERIODS = ["Today", "Yesterday", "This Week", "Last Week", "This Month", "Last Month", "This Quarter", "Last Quarter",
	"This Half Year", "This Year", "Last Year", "Custom Range"];
const PPD_REQUESTER_QUERY = "mkan_customization.mkan_customization.page.project_performance.api.get_requesters_query";
// Own queries, because a project manager often cannot read Item and the standard Link search would stay empty.
const PPD_ITEM_GROUP_QUERY = "mkan_customization.mkan_customization.page.project_performance.pickers.get_item_groups_query";
const PPD_ITEM_QUERY = "mkan_customization.mkan_customization.page.project_performance.pickers.get_items_query";

class PpdFilters {
	// access_note: a line shown under the bar when the user's projects are limited. It is empty otherwise.
	constructor({ parent, on_change, access_note = "" }) {
		this.on_change = frappe.utils.debounce(on_change, PPD_DEBOUNCE_MS);
		this.access_note = access_note;
		this.controls = {};
		this.$root = $(`
			<div class="kpi-filters">
				<div class="kpi-filter kpi-f-period"></div>
				<div class="kpi-filter kpi-f-from"></div>
				<div class="kpi-filter kpi-f-to"></div>
				<div class="kpi-filter kpi-f-project"></div>
				<div class="kpi-filter kpi-f-requester"></div>
				<div class="kpi-filter kpi-f-item_group"></div>
				<div class="kpi-filter kpi-f-item_code"></div>
				<div class="kpi-filter kpi-f-reset"><button class="btn btn-default btn-sm">${__("Reset")}</button></div>
			</div>
			<div class="kpi-filter-note"></div>
			<div class="it-chips"></div>
		`).appendTo(parent);
		parent.on("click", ".it-chip-x", (e) => this.clear_one($(e.currentTarget).data("key")));
		this.make_controls();
		this.$root.find(".kpi-f-reset button").on("click", () => this.reset());
		this.apply_defaults();
	}

	make_controls() {
		const add = (key, df) => {
			this.controls[key] = frappe.ui.form.make_control({
				parent: this.$root.find(`.kpi-f-${df.slot || key}`),
				// The placeholder names an empty box once the labels are hidden (the bar shrinks when it sticks).
				df: { ...df, fieldname: key, placeholder: df.fieldtype === "Link" ? df.label : undefined, change: () => this.changed(key) },
				render_input: true,
			});
		};
		add("period", { fieldtype: "Select", label: __("Period"), slot: "period", options: PPD_PERIODS });
		add("from_date", { fieldtype: "Date", label: __("From Date"), slot: "from" });
		add("to_date", { fieldtype: "Date", label: __("To Date"), slot: "to" });
		// Frappe already limits this list to the user's projects. The server checks the choice again.
		add("project", { fieldtype: "Link", options: "Project", label: __("Project") });
		add("requester", {
			fieldtype: "Link", options: "User", label: __("MR Requester"),
			get_query: () => ({ query: PPD_REQUESTER_QUERY }),
		});
		add("item_group", {
			// only_select: a filter box must not offer "Create a new Item Group" or the standard Advanced Search.
			fieldtype: "Link", options: "Item Group", label: __("Item Group"), only_select: true,
			get_query: () => ({ query: PPD_ITEM_GROUP_QUERY }),
		});
		// The list of items follows the picked group.
		add("item_code", {
			fieldtype: "Link", options: "Item", label: __("Item"), only_select: true,
			// No `filters` key without a group: Frappe would print "Filters applied for" under the list, even for an empty one.
			get_query: () => {
				const group = this.value("item_group");
				return group ? { query: PPD_ITEM_QUERY, filters: { item_group: group } } : { query: PPD_ITEM_QUERY };
			},
		});
	}

	// Back to this month, no dates, no project, no requester, no item.
	apply_defaults() {
		return this.set_silently({ period: "This Month", from_date: "", to_date: "", project: "", requester: "", item_group: "", item_code: "" })
			.then(() => this.sync_ui());
	}

	reset() {
		this.apply_defaults().then(() => this.on_change());
	}

	changed(key) {
		if (this.silent) return;
		// A new group makes the picked item stale, because the item list now follows the group.
		if (key === "item_group" && this.value("item_code")) this.controls.item_code.set_value("");
		this.sync_ui();
		if (this.is_valid()) this.on_change();
	}

	sync_ui() {
		this.$root.find(".kpi-f-from, .kpi-f-to").toggle(this.value("period") === "Custom Range");
		this.mark_active();
		this.show_note();
	}

	// A filter that is set gets a blue outline, so it is clear what narrows the page.
	mark_active() {
		const custom = this.value("period") === "Custom Range";
		const active = {
			period: this.value("period") !== "This Month",
			from: custom,
			to: custom,
			project: !!this.value("project"),
			requester: !!this.value("requester"),
			item_group: !!this.value("item_group"),
			item_code: !!this.value("item_code"),
		};
		Object.entries(active).forEach(([key, on]) => this.$root.find(`.kpi-f-${key}`).toggleClass("kpi-filter-active", on));
		this.$root.closest(".kpi-page").toggleClass("it-filtered", Object.values(active).some(Boolean));
		this.render_chips();
	}

	// One chip per filter that is set. The cross removes just that filter.
	render_chips() {
		const { from_date, to_date } = this.range();
		const period = this.value("period");
		const chips = [];
		if (period === "Custom Range") chips.push(["period", `${__("Period")}: ${this.fmt(from_date)} - ${this.fmt(to_date)}`]);
		else if (period !== "This Month") chips.push(["period", `${__("Period")}: ${__(period)}`]);
		if (this.value("project")) chips.push(["project", `${__("Project")}: ${this.project_title()}`]);
		if (this.value("requester")) chips.push(["requester", `${__("MR Requester")}: ${this.requester_title()}`]);
		if (this.value("item_group")) chips.push(["item_group", `${__("Item Group")}: ${this.value("item_group")}`]);
		if (this.value("item_code")) chips.push(["item_code", `${__("Item")}: ${this.value("item_code")}`]);
		const html = chips.map(([key, label]) =>
			`<span class="it-chip">${frappe.utils.escape_html(label)}<a class="it-chip-x" data-key="${key}" title="${__("Remove")}">&times;</a></span>`
		).join("");
		this.$root.siblings(".it-chips").html(html);
	}

	// A name in the Performance Report picks the requester without leaving the tab. The caller refreshes the page.
	set_requester(user) {
		return this.set_silently({ requester: user }).then(() => this.sync_ui());
	}

	clear_one(key) {
		const cleared = { period: { period: "This Month", from_date: "", to_date: "" } }[key] || { [key]: "" };
		this.set_silently(cleared).then(() => {
			this.sync_ui();
			this.on_change();
		});
	}

	is_valid() {
		const { from_date, to_date } = this.range();
		return !!from_date && !!to_date && from_date <= to_date;
	}

	show_note() {
		const { from_date, to_date } = this.range();
		const parts = [];
		if (from_date > to_date) parts.push(__("From date must be on or before To date"));
		else if (this.value("period") !== "Custom Range") parts.push(`${this.fmt(from_date)} ${__("to")} ${this.fmt(to_date)}`);
		if (this.access_note) parts.push(this.access_note);
		this.$root.siblings(".kpi-filter-note").text(parts.join(" \u00B7 ")).toggleClass("text-danger", from_date > to_date);
	}

	range() {
		const today = frappe.datetime.get_today();
		const period = this.value("period");
		if (period === "Today") return { from_date: today, to_date: today };
		const past = this.past_range(period, today);
		if (past) return past;
		if (period === "This Week") {
			const monday = frappe.datetime.add_days(today, -((moment(today).day() + 6) % 7));
			return { from_date: monday, to_date: today };
		}
		if (period === "This Month") return { from_date: today.slice(0, 8) + "01", to_date: today };
		const start = this.period_start(period, today);
		if (start) return { from_date: start, to_date: today };
		// A cleared date falls back to this month, the same default the server uses.
		return {
			from_date: this.value("from_date") || today.slice(0, 8) + "01",
			to_date: this.value("to_date") || today,
		};
	}

	// Yesterday and the last full week, month, quarter or year.
	past_range(period, today) {
		const day = moment(today);
		const whole = (unit) => ({
			from_date: day.clone().subtract(1, unit).startOf(unit).format("YYYY-MM-DD"),
			to_date: day.clone().subtract(1, unit).endOf(unit).format("YYYY-MM-DD"),
		});
		if (period === "Yesterday") {
			const yesterday = frappe.datetime.add_days(today, -1);
			return { from_date: yesterday, to_date: yesterday };
		}
		if (period === "Last Week") return whole("isoWeek");
		if (period === "Last Month") return whole("month");
		if (period === "Last Quarter") return whole("quarter");
		if (period === "Last Year") return whole("year");
		return null;
	}

	// Quarter, half year and year all run from their first day up to today.
	period_start(period, today) {
		const day = moment(today);
		if (period === "This Quarter") return day.startOf("quarter").format("YYYY-MM-DD");
		if (period === "This Half Year") return day.month(day.month() < 6 ? 0 : 6).startOf("month").format("YYYY-MM-DD");
		if (period === "This Year") return day.startOf("year").format("YYYY-MM-DD");
		return null;
	}

	// The chip shows the project's name. The box already shows it, because Project has a title field.
	project_title() {
		const code = this.value("project");
		return (frappe.utils.get_link_title && frappe.utils.get_link_title("Project", code)) || this.controls.project.$input.val() || code;
	}

	// The chip shows the person's full name. The name is fetched once per user, then the chips are drawn again.
	requester_title() {
		const user = this.value("requester");
		this.names = this.names || {};
		if (!(user in this.names)) {
			this.names[user] = null;
			frappe.db.get_value("User", user, "full_name").then((r) => {
				this.names[user] = (r.message && r.message.full_name || "").trim() || user;
				this.render_chips();
			});
		}
		return this.names[user] || user;
	}

	get_values() {
		return {
			...this.range(),
			project: this.value("project") || null,
			requester: this.value("requester") || null,
			item_group: this.value("item_group") || null,
			item_code: this.value("item_code") || null,
		};
	}

	value(key) {
		return this.controls[key].get_value();
	}

	set_silently(values) {
		this.silent = true;
		const sets = Object.entries(values).map(([key, value]) => this.controls[key].set_value(value));
		return Promise.all(sets).finally(() => (this.silent = false));
	}

	fmt(date) {
		return moment(date).format("DD MMM YYYY");
	}
}
