"""One-time cleanup: replace old supplier IDs left behind by earlier merges.

A merge does not update GL Entry.against or Journal Entry Account.against_account
(both are Text fields). The hook in doc_events/party_merge.py handles new merges.
This patch handles merges that happened before the hook existed.

It finds them from the comment Frappe adds to the surviving supplier on every
merge ("merged OLD into NEW"). If NEW was merged again later, the old ID is
replaced with the last supplier in the chain.

Safe to run again: once an ID is replaced, nothing matches it. An ID is skipped
if a Supplier with that name exists, because then it is not stale.
"""
import html
import re

import frappe

from mkan_customization.mkan_customization.doc_events.party_merge import replace_against_text

MERGE = re.compile(r"merged\s*<strong>(.+?)</strong>\s*into\s*<strong>(.+?)</strong>")


def execute():
	merged_into = find_merges()

	done = 0
	for old in merged_into:
		new = final_target(old, merged_into)
		if not new or frappe.db.exists("Supplier", old) or not frappe.db.exists("Supplier", new):
			print(f"Skipped {old} -> {new}")
			continue
		replace_against_text(old, new)
		done += 1
	print(f"Merged supplier IDs replaced: {done} of {len(merged_into)}")


def find_merges():
	"""Return {old_id: new_id}. Newest merge wins if an ID appears twice."""
	comments = frappe.get_all(
		"Comment",
		filters={"reference_doctype": "Supplier", "comment_type": "Edit", "content": ["like", "%merged%into%"]},
		fields=["content"],
		order_by="creation asc",
	)
	merged_into = {}
	for comment in comments:
		match = MERGE.search(comment.content)
		if match:
			merged_into[html.unescape(match.group(1))] = html.unescape(match.group(2))
	return merged_into


def final_target(old, merged_into):
	new = merged_into[old]
	seen = {old}
	while new in merged_into and new not in seen:
		seen.add(new)
		new = merged_into[new]
	return new
