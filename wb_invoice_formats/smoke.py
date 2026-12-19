"""Read-only installation check. Never fetch or evaluate editable site HTML."""


def check():
    import frappe

    for doctype in ("Customer", "Sales Invoice"):
        link = frappe.get_meta(doctype).get_field("custom_wb_layout")
        if not link or link.fieldtype != "Link" or link.options != "Print Format":
            raise RuntimeError("Missing layout link on " + doctype)
    for title in ("Classic", "Compact", "Ledger"):
        layout = frappe.db.get_value(
            "Print Format", "WB Invoice " + title, ["doc_type", "disabled"], as_dict=True
        )
        if not layout or layout.doc_type != "Sales Invoice" or layout.disabled:
            raise RuntimeError("Inspect layout " + title)
    return {"links": 2, "layouts": 3, "saved_invoices": 0}
