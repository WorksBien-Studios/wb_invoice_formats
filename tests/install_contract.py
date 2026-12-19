"""Exercise the install and migration hooks without a running site."""
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def fake(path):
    module = ModuleType(path)
    sys.modules[path] = module
    return module


frappe = fake("frappe")
frappe.whitelist = lambda **kwargs: lambda fn: fn
fields = []
cf = fake("frappe.custom.doctype.custom_field.custom_field")
cf.create_custom_fields = lambda args, update: fields.append((args, update))
layouts = {}
frappe.db = SimpleNamespace(exists=lambda dt, key: key in layouts)


def build(data):
    def insert():
        assert data["name"] not in layouts
        layouts[data["name"]] = data
    return SimpleNamespace(insert=insert)


frappe.get_doc = build
frappe.throw = lambda msg: (_ for _ in ()).throw(ValueError(msg))
from wb_invoice_formats import api, calculation

api.install()
assert set(fields[0][0]) == {"Customer", "Sales Invoice"}
assert fields[0][1] is False
assert all(v[0]["options"] == "Print Format" for v in fields[0][0].values())
assert set(layouts) == {"WB Invoice " + n for n in ("Classic", "Compact", "Ledger")}
assert len({fmt["html"] for fmt in layouts.values()}) == 3
assert all(fmt["doc_type"] == "Sales Invoice" and fmt["standard"] == "No" for fmt in layouts.values())
layouts["WB Invoice Ledger"].update(html="custom edit", disabled=1)
del layouts["WB Invoice Compact"]
api.install()
assert len(layouts) == 3
assert layouts["WB Invoice Ledger"]["disabled"] == 1
assert layouts["WB Invoice Ledger"]["html"] == "custom edit"
assert calculation.calculate("10.05", 0, "Percent", 50) == calculation.D("5.03")
assert calculation.calculate(500, 375, "Percent", 25) == 125
assert calculation.calculate(1234, 3, "Remaining", 0, 0) == 1231
for bad in ("", {}, ["Invoice"], "x" * 141):
    try:
        api.selected(bad)
    except ValueError:
        continue
    raise AssertionError("Invalid identifier")
print("INSTALL AND INPUT PASS")

class Conflict(Exception):
    pass


calls = []
frappe.QueryDeadlockError = Conflict
def conflict(*args):
    calls.append(args)
    raise Conflict()


api._stage = conflict
try:
    api.stage("SO-fixture")
except ValueError as exc:
    assert "review linked drafts" in str(exc)
else:
    raise AssertionError("Conflict lost")
assert len(calls) == 1
print("CONCURRENT WRITE GUARD PASS")
