"""Exercise escaping, repeated line items and status labels in the built wheel."""
from pathlib import Path
from zipfile import ZipFile

from jinja2 import StrictUndefined
from jinja2.sandbox import SandboxedEnvironment


class Row(dict):
    def get_formatted(self, name, parent=None):
        return self[name]


env = SandboxedEnvironment(undefined=StrictUndefined)
env.globals["_"] = lambda label: label
with ZipFile(next(Path("dist").glob("*.whl"))) as package:
    layouts = [n for n in package.namelist() if n.endswith(".html")]
    assert len(layouts) == 3
    assert len([n for n in package.namelist() if n.endswith(".js")]) == 4
    assert "wb_invoice_formats/modules.txt" in package.namelist()
    assert "wb_invoice_formats/patches.txt" in package.namelist()
    assert "wb_invoice_formats/hooks.py" in package.namelist()
    for path in layouts:
        template = env.from_string(package.read(path).decode())
        for state, label in enumerate(("Draft", "Invoice", "Cancelled")):
            doc = Row(name="INV-1", customer_name="<b>customer</b>", company="A & B", currency="CAD",
                      items=[Row(item_name="<i>item</i>", qty=2, amount=100),
                             Row(item_name="Second", qty=1, amount=30)], docstatus=state,
                      posting_date="2026-01-01", due_date="2026-01-15", net_total=130,
                      total_taxes_and_charges=7, grand_total=137)
            html = template.render(doc=doc)
            assert label in html and html.count("<tr>") == 3
            assert "Second" in html and "137" in html and "CAD" in html
            assert "&lt;b&gt;customer" in html and "&lt;i&gt;item" in html and "A &amp; B" in html
            assert "<b>customer" not in html and "<i>item" not in html
            assert ("Draft" in html) == (state == 0)
            assert ("Cancelled" in html) == (state == 2)
print("WHEEL AND RENDER PASS")
