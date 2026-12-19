"""Integration tests. Copied only into the empty, ephemeral CI site."""
from datetime import date
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile
import json

import frappe
from frappe.utils import add_days, today
from wb_invoice_formats import api, batch


def insert(dt, **values):
    return frappe.get_doc(dict(doctype=dt, **values)).insert()


def check_packaged_layouts():
    """Render only the three source-controlled files in this disposable test."""
    from frappe.utils.pdf import get_pdf
    from jinja2 import FileSystemLoader
    from jinja2.sandbox import SandboxedEnvironment
    from pypdf import PdfReader

    root = Path(api.__file__).resolve().parent / "layouts"
    templates = SandboxedEnvironment(loader=FileSystemLoader(str(root)), autoescape=True)
    templates.globals["_"] = frappe._
    pages = {}
    for title in ("Classic", "Compact", "Ledger"):
        doc = frappe.new_doc("Sales Invoice")
        doc.update({"customer_name": "A <B>", "company": "Synthetic", "currency": "CAD"})
        doc.append("items", {"item_name": "Demo item", "qty": 1, "amount": 20})
        if title == "Compact":
            for index in range(96):
                doc.append("items", {"item_name": f"Line {index + 2}", "qty": 1, "amount": 5})
        html = templates.get_template(title + ".html").render(doc=doc)
        if "Demo item" not in html or "A <B>" in html or "&lt;B&gt;" not in html:
            raise RuntimeError("Invalid rendering for " + title)
        pdf = get_pdf('<html><head><meta charset="utf-8"></head><body>' + html + '</body></html>')
        if not pdf.startswith(b"%PDF-"):
            raise RuntimeError("Missing PDF for " + title)
        pages[title] = len(PdfReader(BytesIO(pdf)).pages)
        if pages[title] < (2 if title == "Compact" else 1):
            raise RuntimeError("Check pagination for " + title)
    print("PASS packaged layout escaping and pagination", pages)


def check():
    assert frappe.local.site == "test.localhost"
    assert not frappe.db.count("Company"), "Requires a fresh site"
    check_packaged_layouts()
    from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

    yr = date.today().year
    company = "Harbour Workshop"
    opts = dict(language="English", country="Canada", currency="CAD", timezone="America/Toronto",
                time_zone="America/Toronto", company_name=company, company_abbr="HWK",
                chart_of_accounts="Standard", fy_start_date=f"{yr}-01-01", fy_end_date=f"{yr}-12-31",
                setup_demo=0, enable_telemetry=0, email="Administrator",
                full_name="Administrator", domain="Services")
    status = setup_complete(opts)
    assert frappe.db.exists("Company", company), str(status)
    # Exercise a real browser on version 16. Check the PDF producer below.
    chromium = frappe.__version__.split(".")[0] == "16"
    generator = "chrome" if chromium else "wkhtmltopdf"
    if frappe.get_meta("Print Settings").has_field("pdf_generator"):
        frappe.db.set_single_value("Print Settings", "pdf_generator", generator)
    for fmt_name in ["WB Invoice Classic", "WB Invoice Compact", "WB Invoice Ledger"]:
        if frappe.get_meta("Print Format").has_field("pdf_generator"):
            frappe.db.set_value("Print Format", fmt_name, "pdf_generator", generator)
    frappe.clear_cache()
    uom = "Service hour"
    insert("UOM", uom_name=uom, must_be_whole_number=0)
    item = insert("Item", item_code="SVC-04", item_name="Air handler maintenance",
                  item_group="All Item Groups", stock_uom=uom, is_stock_item=0)
    group = insert("Customer Group", customer_group_name="Workshop accounts",
                   parent_customer_group="All Customer Groups", is_group=0)
    region = insert("Territory", territory_name="Harbour",
                    parent_territory="All Territories", is_group=0)
    customers = []
    for name, layout in [("Cedar Studio", "Classic"), ("Stone Lane", None)]:
        cust = insert("Customer", customer_name=name, customer_type="Company",
                      customer_group=group.name, territory=region.name,
                      custom_wb_layout="WB Invoice "+layout if layout else None)
        customers.append(cust.name)

    def sale(dt, who, rate=1000, override=None):
        return insert(dt, company=company, customer=customers[who], currency="CAD",
                      transaction_date=today(), posting_date=today(), due_date=add_days(today(), 30),
                      delivery_date=add_days(today(), 5), selling_price_list="Standard Selling",
                      custom_wb_layout=override, ignore_pricing_rule=1,
                      items=[dict(item_code=item.name, qty=1, rate=rate, uom=uom,
                                  delivery_date=add_days(today(), 5))])

    names = [sale("Sales Invoice", 0, 240).name,
             sale("Sales Invoice", 0, 380, "WB Invoice Compact").name,
             sale("Sales Invoice", 1, 425).name]
    layouts = ["WB Invoice Classic", "WB Invoice Compact", "Standard"]
    assert [api.selected(n) for n in names] == layouts
    Path("/tmp/wb-report/fixture.json").write_text(json.dumps(names))
    print("PASS customer, override and Standard on three saved invoices")
    if chromium:
        # Frappe merges headers/footers using pypdf, which replaces /Producer.
        # Record the raw browser output and the exact bytes after its real merge.
        from unittest.mock import patch
        from pypdf import PdfReader
        from frappe.utils.pdf_generator.pdf_merge import PDFTransformer

        rendered = []
        transform = PDFTransformer.transform_pdf

        def check_render(instance, *args, **kwargs):
            raw = instance.body_pdf
            body = PdfReader(BytesIO(raw)) if isinstance(raw, bytes) else raw
            producer = (body.metadata or {}).get("/Producer", "")
            assert "Skia/PDF" in producer, "Unexpected page producer " + producer
            merged = transform(instance, *args, **kwargs)
            rendered.append(merged)
            print("PASS native Chromium body before merge", producer)
            return merged

        with patch.object(PDFTransformer, "transform_pdf", check_render):
            batch.download(names)
        assert len(rendered) == len(names), "Expected one Chromium render per invoice"
    else:
        batch.download(names)
    data = frappe.local.response.pop("filecontent")
    with ZipFile(BytesIO(data)) as archive:
        assert archive.testzip() is None and len(archive.namelist()) == 4
        index = json.loads(archive.read("index.json"))
        assert [row["invoice"] for row in index] == names
        assert [row["layout"] for row in index] == layouts
        for position, row in enumerate(index):
            from pypdf import PdfReader
            payload = archive.read(row["file"])
            assert payload.startswith(b"%PDF-")
            reader = PdfReader(BytesIO(payload))
            if chromium:
                producer = (reader.metadata or {}).get("/Producer", "")
                assert payload == rendered[position], "Archive differs from browser pipeline"
                print("PASS exact rendered invoice in archive", row["layout"], producer)
            pdf_text = "".join(page.extract_text() for page in reader.pages)
            compact = "".join(pdf_text.split())
            assert "GetPDF" not in compact, "Interactive print toolbar in PDF"
            assert row["invoice"] in compact, "Missing invoice number"
            assert all(other["invoice"] not in compact for other in index if other != row)
    print("PASS no print toolbar or cross-invoice text in PDFs")
    Path("/tmp/wb-report/invoices.zip").write_bytes(data)
    print("PASS mixed-recipient PDF batch and index")
    clerk = insert("User", email="billing@example.com", first_name="Billing",
                   send_welcome_email=0, user_type="System User",
                   roles=[dict(role="Accounts User")])
    # Verify the restrictive default before granting only the specific layouts on this fixture.
    frappe.set_user(clerk.name)
    try:
        assert api.selected(names[2]) == "Standard"
        try:
            assert api.selected(names[0]) == layouts[0]
        except frappe.PermissionError:
            print("PASS unshared layout blocked for restricted billing role")
    finally:
        frappe.set_user("Administrator")
    import frappe.share as sharing
    for fmt_name in layouts[:2]:
        sharing.add("Print Format", fmt_name, user=clerk.name, read=1, notify=0)
    insert("User Permission", user=clerk.name, allow="Customer", for_value=customers[0],
           apply_to_all_doctypes=1)
    frappe.clear_cache(user=clerk.name)
    frappe.set_user(clerk.name)
    try:
        assert api.selected(names[0]) == layouts[0]
        try:
            batch.download(names)
        except frappe.PermissionError:
            assert not frappe.local.response.get("filecontent")
        else:
            raise AssertionError("Restricted invoice was released")
    finally:
        frappe.set_user("Administrator")
    print("PASS restricted user can select authorized invoice, denied batch returns no file")
    order = sale("Sales Order", 0).submit()

    def draft(mode, value, total):
        doc = frappe.get_doc("Sales Invoice", api.stage(order.name, mode, str(value)))
        assert doc.docstatus == 0 and Decimal(str(doc.grand_total)) == Decimal(total)
        assert doc.items[0].sales_order == order.name
        return doc

    first = draft("Percent", 40, 400)
    try:
        api.stage(order.name, "Remaining")
    except frappe.ValidationError as exc:
        assert "draft already exists" in str(exc)
    else:
        raise AssertionError("Duplicate draft created")
    first.submit()
    second = draft("Amount", 300, 300)
    second.submit()
    final = draft("Remaining", 0, 300)
    final.delete()
    second.cancel()
    revised = draft("Remaining", 0, 600)
    revised.delete()
    print("PASS 40 percent, duplicate refusal, amount, 300 balance and 600 after cancellation")
    race_order = sale("Sales Order", 1).submit()
    frappe.db.set_default("wb_ci_race", race_order.name)
    fmt = frappe.get_doc("Print Format", "WB Invoice Ledger")
    fmt.html += "\n<!-- wb-ci-preserve -->"
    fmt.save()
    frappe.db.commit()
    return {"orders": 2, "batch_size": 3, "restored_balance": 600}


def race():
    assert frappe.local.site == "test.localhost"
    name = frappe.db.get_default("wb_ci_race")
    assert name
    try:
        api.stage(name, "Amount", "200")
        frappe.db.commit()
        print("DRAFT_CREATED")
    except frappe.ValidationError as exc:
        frappe.db.rollback()
        if "Concurrent order update" in str(exc):
            # Confirm the competing transaction really created the linked draft.
            assert frappe.db.count("Sales Invoice Item", {"sales_order": name, "docstatus": 0}) == 1
            print("PASS concurrent write conflict explained and reconciled")
        else:
            assert "draft already exists" in str(exc)
        print("DUPLICATE_STOPPED")


def verify():
    assert frappe.local.site == "test.localhost"
    name = frappe.db.get_default("wb_ci_race")
    assert name
    assert frappe.db.count("Sales Invoice Item", {"sales_order": name, "docstatus": 0}) == 1
    assert "wb-ci-preserve" in frappe.get_doc("Print Format", "WB Invoice Ledger").html
    print("PASS one draft after two processes, customized layout survived migration")
