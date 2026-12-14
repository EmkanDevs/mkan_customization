frappe.ui.form.on("CMS Integration Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Test Connection"), () => {
			frappe.call({
				method: "mkan_customization.cms_integration.sync.test_connection",
				type: "GET",
				freeze: true,
				callback: (r) => frappe.msgprint(r.message),
			});
		});
		frm.add_custom_button(__("Fetch Now"), () => {
			frappe.call({
				method: "mkan_customization.cms_integration.sync.fetch_now",
				freeze: true,
				freeze_message: __("Fetching claims from CMS..."),
				callback: (r) => {
					frappe.msgprint(r.message);
					frm.reload_doc();
				},
			});
		});
	},
});
