// Dark mode for this page only. Frappe's own theme (user menu, Toggle Theme) stays as it is for the rest of the desk,
// and comes back when the person leaves the page. The choice is kept in the browser, so a second screen can stay dark.
// It uses Frappe's data-theme, so Frappe's parts and the page's own dark styles follow it.

const IT_THEME_KEY = "it_kpi_theme";
// Feather icons. The button shows what a click gives: a moon while light, a sun while dark.
const IT_THEME_ICONS = {
	light: '<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>',
	dark: '<circle cx="12" cy="12" r="5"></circle><path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42"></path>',
};

class ItTheme {
	constructor(wrapper) {
		this.$buttons = $();
		this.on_page = true;
		$(wrapper).on("show", () => this.enter()).on("hide", () => this.leave());
		new MutationObserver((changes) => this.on_theme_change(changes))
			.observe(document.documentElement, { attributeFilter: ["data-theme", "data-theme-mode"] });
		this.enter();
	}

	static saved() {
		let theme = null;
		try {
			theme = localStorage.getItem(IT_THEME_KEY);
		} catch (e) {}
		return ["dark", "light"].includes(theme) ? theme : null;
	}

	static save(theme) {
		try {
			if (theme) localStorage.setItem(IT_THEME_KEY, theme);
			else localStorage.removeItem(IT_THEME_KEY);
		} catch (e) {}
	}

	static current() {
		return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
	}

	enter() {
		this.on_page = true;
		this.choice = ItTheme.saved();
		if (this.choice) frappe.ui.set_theme(this.choice);
	}

	leave() {
		this.on_page = false;
		if (this.choice) frappe.ui.set_theme(); // no argument: the person's own Frappe theme
	}

	toggle() {
		this.choice = ItTheme.current() === "dark" ? "light" : "dark";
		ItTheme.save(this.choice);
		frappe.ui.set_theme(this.choice);
	}

	on_theme_change(changes) {
		if (this.on_page && this.choice) {
			// The person picked a theme in Frappe's own menu, so that one wins from now on.
			if (changes.some((c) => c.attributeName === "data-theme-mode")) {
				this.choice = null;
				ItTheme.save(null);
				frappe.ui.set_theme();
			} else if (ItTheme.current() !== this.choice) {
				frappe.ui.set_theme(this.choice); // the "Automatic" theme switched with the computer
			}
		}
		this.draw();
	}

	add_button($parent, css_class) {
		const $button = $(`<button class="btn btn-default it-theme-btn ${css_class}"></button>`).appendTo($parent);
		$button.on("click", () => this.toggle());
		this.$buttons = this.$buttons.add($button);
		this.draw();
		return $button;
	}

	draw() {
		const theme = ItTheme.current();
		const label = theme === "dark" ? __("Light mode") : __("Dark mode");
		this.$buttons.attr({ title: label, "aria-label": label }).html(`
			<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"
				stroke-linecap="round" stroke-linejoin="round">${IT_THEME_ICONS[theme]}</svg>`);
	}
}
