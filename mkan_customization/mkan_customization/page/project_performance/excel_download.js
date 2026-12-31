// Downloads a file the server builds. A plain form post would leave the page when the server refuses
// (nothing to export, list too long), so this posts with fetch and shows the reason in a dialog.

class PpdDownload {
	// `args` are sent as they are, except objects, which go as JSON. Resolves when the file is saved or the reason is shown.
	static async post(method, args) {
		const body = new URLSearchParams();
		Object.entries(args).forEach(([key, value]) => {
			if (value !== undefined && value !== null && value !== "") body.append(key, typeof value === "string" ? value : JSON.stringify(value));
		});
		try {
			const res = await fetch(`/api/method/${method}`, {
				method: "POST",
				headers: { "X-Frappe-CSRF-Token": frappe.csrf_token, Accept: "application/json" },
				body,
			});
			if (!res.ok) return await PpdDownload.explain(res);
			PpdDownload.save(await res.blob(), PpdDownload.file_name(res));
		} catch (e) {
			PpdDownload.show(__("The file could not be downloaded. Check your connection and try again."));
		}
	}

	// Frappe sends the reason of a refusal as a list of JSON texts in `_server_messages`.
	static async explain(res) {
		let reasons = [];
		try {
			const data = await res.json();
			reasons = JSON.parse(data._server_messages || "[]").map((m) => JSON.parse(m).message);
		} catch (e) {}
		PpdDownload.show(reasons.length ? reasons.join("<br>") : __("The file could not be downloaded."));
	}

	static show(message) {
		frappe.msgprint({ title: __("Excel download"), message, indicator: "orange" });
	}

	static file_name(res) {
		const found = /filename="?([^";]+)"?/.exec(res.headers.get("Content-Disposition") || "");
		return found ? found[1] : "download.xlsx";
	}

	static save(blob, name) {
		const url = URL.createObjectURL(blob);
		const link = Object.assign(document.createElement("a"), { href: url, download: name });
		document.body.appendChild(link);
		link.click();
		link.remove();
		setTimeout(() => URL.revokeObjectURL(url), 1000);
	}
}
