try {
	delete localStorage["_page:project-performance"];
} catch (e) {}

// Parts are inlined by Frappe's include directive (no build step).
{% include "mkan_customization/mkan_customization/page/project_performance/widgets.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/filters.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/sticky.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/paged_table.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/excel_download.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/charts.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/document_view.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/request_suppliers_view.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/supplier_pending_view.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/material_requests_view.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/purchase_orders_view.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/purchase_receipts_view.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/spend_view.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/project_detail_view.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/financial_view.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/attention_view.js" %}
{% include "mkan_customization/mkan_customization/page/project_performance/performance_view.js" %}

// This page looks like the Purchasing page, so it reuses its styles instead of copying them. Those rules are tied
// to a page route, so each route name is swapped for this page's. The warehouse styles are the base of all of them.
const PPD_SWAP = (css, route) => css.replaceAll(`data-route="${route}"`, 'data-route="project-performance"');
frappe.dom.set_style(`{% include "mkan_customization/warehouse_kpi/page/warehouse_staff_performance/warehouse_staff_performance.css" %}`, "ppd-kpi-style");
frappe.dom.set_style(PPD_SWAP(`{% include "mkan_customization/it_kpi/page/it_staff_performance/styles.css" %}`, "it-staff-performance"), "ppd-kpi-it-style");
frappe.dom.set_style(PPD_SWAP(`{% include "mkan_customization/purchasing_kpi/page/purchasing_staff_performance/styles.css" %}`, "purchasing-staff-performance"), "ppd-kpi-extra");
frappe.dom.set_style(PPD_SWAP(`{% include "mkan_customization/purchasing_kpi/page/purchasing_staff_performance/polish.css" %}`, "purchasing-staff-performance"), "ppd-kpi-polish");
frappe.dom.set_style(`{% include "mkan_customization/mkan_customization/page/project_performance/project_performance.css" %}`, "ppd-style");

const PPD_API = "mkan_customization.mkan_customization.page.project_performance.api.";
const PPD_TABS = [
	["material_requests", "Material Requests"],
	["purchase_orders", "Purchase Orders"],
	["purchase_receipts", "Purchase Receipts"],
	["attention", "Needs Attention"],
	["performance", "Performance Report"],
];

frappe.pages["project-performance"].on_page_load = function (wrapper) {
	frappe.xcall(PPD_API + "get_page_context").then((context) => new PpdPage(wrapper, context));
};

class PpdPage {
	constructor(wrapper, context) {
		this.context = context;
		PpdUi.currency = context.currency;
		this.tab = PPD_TABS[0][0];
		this.loaded = {};
		this.page = frappe.ui.make_app_page({
			parent: wrapper,
			title: __("Project Performance Dashboard"),
			single_column: true,
		});
		this.build_layout();
		this.filters = new PpdFilters({
			parent: this.$body.find(".kpi-filters-slot"),
			access_note: this.access_note(),
			on_change: () => this.refresh(),
		});
		this.build_views();
		this.load_tab();
	}

	// Tell a limited user why they see fewer projects than the company has.
	access_note() {
		const count = this.context.project_count;
		if (!this.context.restricted) return "";
		return count === 1 ? __("1 project in your access") : __("{0} projects in your access", [count]);
	}

	// One view per tab.
	build_views() {
		// `quiet` leaves the page-wide busy state out, for a view that shows its own placeholders while it fills in.
		const call = (method, args, quiet = false) => {
			if (!quiet) this.busy(1);
			return frappe.xcall(PPD_API + method, { filters: this.filters.get_values(), ...args }).finally(() => quiet || this.busy(-1));
		};
		// The Excel file is built from the same page filters as the numbers on screen.
		const download = (method, args) => PpdDownload.post(PPD_API + method, { filters: this.filters.get_values(), ...args });
		const pane = (key) => this.$body.find(`.kpi-tab-${key}`);
		this.views = {
			material_requests: new PpdMaterialRequests({ parent: pane("material_requests"), call, download }),
			purchase_orders: new PpdPurchaseOrders({ parent: pane("purchase_orders"), call, download }),
			purchase_receipts: new PpdPurchaseReceipts({ parent: pane("purchase_receipts"), call, download }),
			attention: new PpdAttention({ parent: pane("attention"), call }),
			performance: new PpdPerformance({
				parent: pane("performance"),
				call,
				on_pick: (user) => this.pick_requester(user),
				on_open: (user, status) => this.open_requests(user, status),
			}),
		};
	}

	// While the page waits for data, old content dims and empty boxes shimmer. A short delay avoids a flash on fast loads.
	busy(change) {
		this.inflight = Math.max(0, (this.inflight || 0) + change);
		clearTimeout(this.busy_timer);
		if (this.inflight) this.busy_timer = setTimeout(() => this.$body.addClass("it-busy"), 150);
		else this.$body.removeClass("it-busy");
	}

	// Any card added to the page counts up from zero.
	setup_count_up() {
		const cards = (node) => (node.nodeType !== 1 ? [] : node.matches(".kpi-stat") ? [node] : [...node.querySelectorAll(".kpi-stat")]);
		new MutationObserver((mutations) =>
			mutations.forEach((m) => m.addedNodes.forEach((node) => cards(node).forEach((card) => PpdUi.count_up(card))))
		).observe(this.$body[0], { childList: true, subtree: true });
	}

	build_layout() {
		const tabs = PPD_TABS.map(([key, label], i) => `<a class="kpi-tab ${i ? "" : "active"}" data-tab="${key}">${__(label)}</a>`).join("");
		const panes = PPD_TABS.map(([key], i) => `<div class="kpi-tab-${key}" ${i ? 'style="display:none"' : ""}></div>`).join("");
		this.$body = $(`
			<div class="kpi-page">
				<div class="it-sentinel"></div>
				<div class="it-sticky">
					<div class="kpi-tabs">${tabs}</div>
					<div class="kpi-filters-slot"></div>
				</div>
				${panes}
			</div>
		`).appendTo(this.page.main);
		this.sticky = new PpdSticky(this.$body);
		this.setup_count_up();
		this.$body.on("click", ".it-empty-reset", () => this.filters.reset());
		// A tooltip needs a mouse, so a tap on a "?" shows its text as an alert.
		this.$body.on("click", ".pu-hint", (e) => frappe.show_alert({ message: $(e.currentTarget).attr("title"), indicator: "blue" }, 8));
		this.$body.on("click", ".kpi-tab", (e) => this.show_tab($(e.currentTarget).data("tab")));
	}

	show_tab(key) {
		const $active = this.$body.find(".kpi-tab").removeClass("active").filter(`[data-tab=${key}]`).addClass("active");
		// On a phone the tab row scrolls sideways, so bring the open tab into view
		$active[0]?.scrollIntoView({ inline: "nearest", block: "nearest" });
		PPD_TABS.forEach(([k]) => this.$body.find(`.kpi-tab-${k}`).toggle(k === key));
		this.tab = key;
		this.load_tab();
	}

	// A tab loads when first opened, and again after any filter change.
	load_tab() {
		if (this.loaded[this.tab]) return;
		this.loaded[this.tab] = true;
		this.views[this.tab].load();
	}

	refresh() {
		if (!this.filters.is_valid()) return;
		this.loaded = {};
		this.load_tab();
	}

	// A name in the Performance Report narrows every tab to that person.
	pick_requester(user) {
		this.filters.set_requester(user).then(() => this.refresh());
	}

	// A number in the Performance Report opens that person's requests, newest first, in the Material Requests tab.
	open_requests(user, status) {
		this.filters.set_requester(user).then(() => {
			this.loaded = {};
			this.views.material_requests.reset_purpose();
			this.show_tab("material_requests");
			this.views.material_requests.apply(status ? { status } : {}, true);
		});
	}
}
