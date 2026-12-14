"""Thin wrapper around the CMS Exposed Accounts API.

Every call is written to the core "Integration Request" doctype. The API key is
never stored, headers are masked.
"""

from urllib.parse import quote

import frappe
import requests
from frappe.integrations.utils import create_request_log

SERVICE = "CMS Exposed Accounts"
MAX_LOG_CHARS = 100000


class CMSAPIError(Exception):
	def __init__(self, message, status_code=None, response_text=None, url=None):
		super().__init__(message)
		self.url = url
		self.status_code = status_code
		self.response_text = response_text


def get_settings():
	return frappe.get_single("CMS Integration Settings")


def _clip(text):
	text = text if isinstance(text, str) else frappe.as_json(text)
	return text if len(text) <= MAX_LOG_CHARS else text[:MAX_LOG_CHARS] + "\n...[truncated]"


def request(method, claim_id=None, json_body=None, purpose="", reference_docname=None, params=None):
	"""Call CMS. Returns (parsed_response, response). Raises CMSAPIError on failure."""
	settings = get_settings()
	if not settings.base_url:
		raise CMSAPIError("CMS Integration Settings: Base URL is not set")
	api_key = settings.get_password("api_key", raise_exception=False)
	if not api_key:
		raise CMSAPIError("CMS Integration Settings: API Key is not set")

	url = settings.base_url if not claim_id else settings.base_url.rstrip("/") + "/" + quote(str(claim_id), safe="")
	headers = {"x-api-key": api_key}
	if json_body is not None:
		headers["Content-Type"] = "application/json"
	masked = {**headers, "x-api-key": "********"}

	log = create_request_log(
		data=json_body if json_body is not None else {"method": method},
		service_name=SERVICE,
		request_headers=masked,
		reference_doctype="Expense Claim" if reference_docname else None,
		reference_docname=reference_docname,
		request_description=purpose,
		request_id=claim_id,
		url=f"{method} {url}" + (f" params={params}" if params else ""),
	)

	try:
		res = requests.request(
			method, url, json=json_body, params=params, headers=headers, timeout=settings.timeout or 30
		)
	except requests.RequestException as e:
		log.db_set({"status": "Failed", "error": _clip(str(e))})
		frappe.db.commit()
		raise CMSAPIError(f"CMS request failed: {e}", url=url) from e

	try:
		parsed = res.json()
	except ValueError:
		parsed = None

	ok = res.status_code < 400
	log.db_set(
		{
			"status": "Completed" if ok else "Failed",
			"output": _clip(res.text or ""),
			"error": None if ok else f"HTTP {res.status_code}",
		}
	)
	frappe.db.commit()

	if not ok:
		raise CMSAPIError(f"CMS returned HTTP {res.status_code}", res.status_code, res.text, url)
	return parsed, res
