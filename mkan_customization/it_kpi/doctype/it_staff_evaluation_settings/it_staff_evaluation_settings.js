frappe.ui.form.on("IT Staff Evaluation Settings", {
	setup(frm) {
		frm.set_query("weekly_email_recipients", () => ({ filters: { enabled: 1, user_type: "System User" } }));
	},

	// A settings record that existed before this field has no day, and the field's default does not reach it.
	send_weekly_email(frm) {
		if (frm.doc.send_weekly_email && !frm.doc.weekly_email_day) frm.set_value("weekly_email_day", "Sunday");
	},

	refresh(frm) {
		frm.add_custom_button(__("Preview Weekly Email"), () => {
			frappe.call({ method: "mkan_customization.it_kpi.weekly_email.preview", freeze: true }).then(({ message }) => {
				const dialog = new frappe.ui.Dialog({
					title: frappe.utils.escape_html(message.subject),
					size: "large",
					fields: [{ fieldtype: "HTML", fieldname: "body" }],
				});
				dialog.fields_dict.body.$wrapper.html(message.html);
				dialog.show();
			});
		});
	},
});
