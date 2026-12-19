"""All permissions are checked before a private invoice batch is rendered."""
import io
import json
import re
import zipfile
import frappe
from .api import selected

@frappe.whitelist(methods=["POST"])
def download(invoices):
    names = frappe.parse_json(invoices) if isinstance(invoices, str) else invoices
    if (not isinstance(names, list) or not 1 <= len(names) <= 25
            or not all(isinstance(n, str) and n.strip() and len(n) <= 140 for n in names)
            or len(set(names)) != len(names)):
        frappe.throw("Select 1 to 25 distinct invoices.")
    verified = [(name, selected(name)) for name in names]
    archive, index, size = io.BytesIO(), [], 0
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as package:
        for i, (name, layout) in enumerate(verified, start=1):
            data = frappe.get_print("Sales Invoice", name, print_format=layout, as_pdf=True)
            if not isinstance(data, bytes) or not data.startswith(b"%PDF-"):
                frappe.throw("Printing failed. No files released.")
            size += len(data)
            if size > 50000000:
                frappe.throw("Use a smaller batch.")
            safe = re.sub("[^a-zA-Z0-9_-]+", "-", name)[:90]
            filename = f"{i:02}-{safe}.pdf"
            package.writestr(filename, data)
            index.append(dict(invoice=name, layout=layout, file=filename))
        package.writestr("index.json", json.dumps(index, ensure_ascii=False, indent=2))
    response = frappe.local.response
    response.filename = "sales-invoices.zip"
    response.filecontent = archive.getvalue()
    response.type = "download"
    response.display_content_as = "attachment"
