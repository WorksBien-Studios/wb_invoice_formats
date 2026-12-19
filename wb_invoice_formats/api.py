from pathlib import Path

import frappe
from .calculation import D, calculate, resolve_format

def install():
    from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
    create_custom_fields({
        dt: [dict(fieldname="custom_wb_layout", fieldtype="Link", options="Print Format",
                  label=label, insert_after=after, no_copy=1)]
        for dt, label, after in [("Customer", "Default invoice layout", "customer_group"),
                                  ("Sales Invoice", "Invoice layout override", "customer")]
    }, update=False)
    install_layouts()


def install_layouts():
    """Seed missing layouts. Existing layouts, including disabled ones, belong to the site."""
    for title in ("Classic", "Compact", "Ledger"):
        name = f"WB Invoice {title}"
        if frappe.db.exists("Print Format", name):
            continue
        html = (Path(__file__).parent / "layouts" / (title + ".html")).read_text(encoding="utf-8")
        frappe.get_doc(dict(
            doctype="Print Format", name=name, doc_type="Sales Invoice",
            print_format_for="DocType", print_format_type="Jinja", standard="No",
            custom_format=1, disabled=0, html=html
        )).insert()


def require_name(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 140:
        frappe.throw("Choose a saved document.")


def require_layout(layout):
    if layout != "Standard":
        fmt = frappe.get_doc("Print Format", layout)
        fmt.check_permission("read")
        if fmt.doc_type != "Sales Invoice" or fmt.disabled:
            frappe.throw("Choose an active sales invoice format.")
    return layout


@frappe.whitelist()
def selected(invoice):
    require_name(invoice)
    doc = frappe.get_doc("Sales Invoice", invoice)
    doc.check_permission("read")
    doc.check_permission("print")
    customer = frappe.get_doc("Customer", doc.customer)
    customer.check_permission("read")
    layout = resolve_format(doc.get("custom_wb_layout"), customer.get("custom_wb_layout"), "Standard")
    return require_layout(layout)

@frappe.whitelist(methods=["POST"])
def stage(order, mode="Remaining", amount="0"):
    # A competing request can invalidate an earlier MariaDB snapshot before
    # the row lock returns. Never replay a financial write on the user's behalf.
    try:
        return _stage(order, mode, amount)
    except getattr(frappe, "QueryDeadlockError", ()):
        frappe.throw("Concurrent order update. Reload the order and review linked drafts before continuing.")


def _stage(order, mode, amount):
    require_name(order)
    if not frappe.has_permission("Sales Invoice", "create"):
        frappe.throw("Invoice creation permission required.", frappe.PermissionError)
    # Serialize this app's requests for the same order in the normal Frappe transaction.
    frappe.db.get_value("Sales Order", order, "name", for_update=True)
    so = frappe.get_doc("Sales Order", order)
    so.check_permission("read")
    if (so.get("apply_discount_on") and so.get("additional_discount_percentage")):
        frappe.throw("Use an order without additional discounts.")
    if (so.docstatus != 1 or so.status in ("Closed", "On Hold", "Completed")
            or len(so.items) != 1 or so.taxes or so.discount_amount or so.rounding_adjustment
            or so.advance_paid or D(so.grand_total) <= 0):
        frappe.throw("Choose an open single-line service order without tax, advance or adjustments.")
    line = so.items[0]
    if (frappe.db.get_value("Item", line.item_code, "is_stock_item")
            or D(line.qty) != 1 or D(line.amount) != D(so.grand_total)
            or frappe.db.get_value("UOM", line.uom, "must_be_whole_number")):
        frappe.throw("Use a service line of one unit that permits fractional quantities.")
    rows = frappe.db.sql("""
        select si.name, si.is_return, si.docstatus, sii.amount, si.currency
        from `tabSales Invoice Item` sii join `tabSales Invoice` si on si.name=sii.parent
        where sii.sales_order=%s and si.docstatus in (0,1) for update
    """, (so.name,), as_dict=True)
    billed = D(0)
    for row in rows:
        if row.is_return or row.currency != so.currency or D(row.amount) < 0:
            frappe.throw("Reconcile returns or currency differences before billing.")
        if row.docstatus == 0:
            frappe.get_doc("Sales Invoice", row.name).check_permission("read")
            frappe.throw("A draft already exists for this order. Review " + row.name)
        billed += D(row.amount)
    try:
        due = calculate(so.grand_total, billed, mode, amount, so.precision("grand_total"))
    except (ArithmeticError, ValueError):
        frappe.throw("Check the amount and the unbilled balance.")
    try:
        from erpnext.selling.doctype.sales_order.mapper import make_sales_invoice
    except ImportError:
        from erpnext.selling.doctype.sales_order.sales_order import make_sales_invoice
    invoice = make_sales_invoice(so.name)
    if len(invoice.items) != 1 or invoice.taxes or invoice.is_return:
        frappe.throw("The mapped invoice has unsupported lines or adjustments.")
    item = invoice.items[0]
    if item.so_detail != line.name or item.sales_order != order:
        frappe.throw("The order link was not preserved.")
    item.qty = float(due / D(line.amount))
    if hasattr(item, "conversion_factor") and item.conversion_factor:
        item.stock_qty = item.qty * float(item.conversion_factor)
    invoice.set_missing_values()
    invoice.calculate_taxes_and_totals()
    if D(invoice.grand_total) != due or invoice.rounding_adjustment or invoice.taxes:
        frappe.throw("The requested installment cannot be represented exactly.")
    invoice.insert()
    if (D(invoice.grand_total) != due or invoice.docstatus != 0 or invoice.rounding_adjustment
            or invoice.taxes or len(invoice.items) != 1 or invoice.items[0].sales_order != order
            or invoice.items[0].so_detail != line.name or invoice.is_return):
        frappe.throw("Rounding or status changed. Rolling back.")
    invoice.check_permission("read")
    return invoice.name
