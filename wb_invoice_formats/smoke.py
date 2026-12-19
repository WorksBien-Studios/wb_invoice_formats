"""Read-only check for bench execute on a fresh test site."""


def check():
    from io import BytesIO

    import frappe
    from frappe.utils.pdf import get_pdf
    from pypdf import PdfReader

    pages = {}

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
        if title == "Compact":
            for index in range(96):
                doc.append("items", {"item_name": f"Line {index + 2}", "qty": 1, "amount": 5})
        html = frappe.render_template(layout.html, {"doc": doc})
        if "Demo item" not in html or "A <B>" in html or "&lt;B&gt;" not in html:
            raise RuntimeError("Invalid rendering for " + title)
        pdf = get_pdf('<html><head><meta charset="utf-8"></head><body>' + html + '</body></html>')
        if not pdf.startswith(b"%PDF-"):
            raise RuntimeError("Missing PDF for " + title)
        pages[title] = len(PdfReader(BytesIO(pdf)).pages)
        if pages[title] < (2 if title == "Compact" else 1):
            raise RuntimeError("Check pagination for " + title)
    return {"links": 2, "layouts": 3, "saved_invoices": 0, "pdf_pages": pages}
