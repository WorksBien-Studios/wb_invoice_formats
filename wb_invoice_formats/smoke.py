"""Read-only check for bench execute on a fresh test site."""


def check():
    import frappe

    for doctype in ("Customer", "Sales Invoice"):
        link = frappe.get_meta(doctype).get_field("custom_wb_layout")
        if not link or link.fieldtype != "Link" or link.options != "Print Format":
            raise RuntimeError("Missing layout link on " + doctype)
    for title in ("Classic", "Compact", "Ledger"):
        layout = frappe.get_doc("Print Format", "WB Invoice " + title)
        if layout.doc_type != "Sales Invoice" or layout.disabled:
            raise RuntimeError("Inspect layout " + title)
        doc = frappe.new_doc("Sales Invoice")
        doc.update({"customer_name": "A <B>", "company": "Synthetic", "currency": "CAD"})
        doc.append("items", {"item_name": "Demo item", "qty": 1, "amount": 20})
        html = frappe.render_template(layout.html, {"doc": doc})
        if "Demo item" not in html or "A <B>" in html or "&lt;B&gt;" not in html:
            raise RuntimeError("Invalid rendering for " + title)
    return {"links": 2, "layouts": 3, "saved_invoices": 0}
