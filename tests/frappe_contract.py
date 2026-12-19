"""Local host contract tests. No Frappe services or database are opened."""
import sys, types, json
from pathlib import Path
from types import SimpleNamespace as Obj
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
class Stop(Exception): pass
def fail(message,*args): raise Stop(message)
def module(n):
    m=types.ModuleType(n)
    sys.modules[n]=m
    return m
def doc(**fields):
    d=Obj(**fields)
    d.check_permission=lambda mode: None
    d.get=lambda k:getattr(d,k,None)
    return d
frappe=module('frappe')
frappe.throw=fail
frappe.PermissionError=Stop
frappe.whitelist=lambda **kw:lambda f:f
frappe.has_permission=lambda *args:True
frappe.get_doc=lambda dt,name:docs[(dt,name)]
lock=[]
def read_db(dt,name,field,**kw):
    if dt=='Sales Order':lock.append(kw.get('for_update'))
    return 0
frappe.db=Obj(get_value=read_db,sql=lambda *args,**kw:rows)
scope='erpnext.selling.doctype.sales_order'
for i in range(1,5): module('.'.join(scope.split('.')[:i]))
mapper=module(scope+'.mapper')
drafts=[]
def make(so):
    obj=doc(items=[Obj(so_detail='line1',sales_order=so)],taxes=[],is_return=0,docstatus=0,name='D-1',rounding_adjustment=0)
    obj.set_missing_values=lambda:None
    def calc():obj.grand_total=round(obj.items[0].qty*1000,2)
    obj.calculate_taxes_and_totals=calc
    def store():
        drafts.append(obj)
        rows.append(Obj(name='D-1',docstatus=0,currency='CAD',amount=obj.grand_total,is_return=0))
        docs['Sales Invoice','D-1']=obj
    obj.insert=store
    return obj
mapper.make_sales_invoice=make
from wb_invoice_formats import api
line=doc(item_code='A',name='line1',qty=1,amount=1000,uom='Hour')
order=doc(name='Order',items=[line],docstatus=1,grand_total=1000,advance_paid=0,discount_amount=0,rounding_adjustment=0,taxes=[],currency='CAD',status='To Bill',precision=lambda k:2)
docs={('Sales Order','Order'):order,('Sales Invoice','Invoice'):doc(customer='A'),('Customer','A'):doc(custom_wb_layout='Blue'),('Print Format','Blue'):doc(disabled=0,doc_type='Sales Invoice')}
checks=[]
def run(k,p):
    assert p,k
    checks.append(k)
def rejected(k,f):
    try:f()
    except Stop:run(k,True)
    else:raise AssertionError(k)
run('customer default',api.selected('Invoice')=='Blue')
docs['Sales Invoice','Invoice'].custom_wb_layout='Standard'
run('override',api.selected('Invoice')=='Standard')
docs['Sales Invoice','Invoice'].custom_wb_layout=None
docs['Print Format','Blue'].disabled=1
rejected('disabled',lambda:api.selected('Invoice'))
docs['Sales Invoice','Invoice'].check_permission=lambda m:fail(m)
rejected('permissions',lambda:api.selected('Invoice'))
rows=[Obj(name='a',docstatus=1,currency='CAD',amount=400,is_return=0),Obj(name='b',docstatus=1,currency='CAD',amount=300,is_return=0)]
rejected('overbill',lambda:api.stage('Order','Amount','301'))
run('remaining',api.stage('Order')=='D-1' and drafts[0].grand_total==300 and drafts[0].docstatus==0)
rejected('repeat',lambda:api.stage('Order'))
run('no duplicate',len(drafts)==1 and all(lock))
rows=rows[:1]
run('reversed',api.stage('Order')=='D-1' and drafts[-1].grand_total==600)
order.taxes=[1]
rejected('tax',lambda:api.stage('Order'))
order.taxes=[]
line.qty=2
rejected('quantity',lambda:api.stage('Order'))
print('FRAPPE CONTRACT PASS',len(checks))
