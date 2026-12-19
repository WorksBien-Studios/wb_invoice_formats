import runpy, sys, json, io, zipfile
from pathlib import Path
from types import SimpleNamespace as Obj
g=runpy.run_path('tests/frappe_contract.py')
from wb_invoice_formats import batch
d,doc,F,Stop=g['docs'],g['doc'],g['frappe'],g['Stop']
F.parse_json=json.loads
F.local=Obj(response=Obj())
r=[]
def test(name,condition):
    assert condition,name
    r.append(name)
def reject(name,items):
    F.local.response=Obj()
    try:batch.download(items)
    except Stop:return test(name,not hasattr(F.local.response,'filecontent'))
    raise AssertionError(name)
d['Print Format','Blue'].disabled=0
d['Sales Invoice','A/0001']=doc(customer='A')
d['Customer','B']=doc(custom_wb_layout=None)
d['Sales Invoice','B/0001']=doc(customer='B')
d['Sales Invoice','C/0001']=doc(customer='B',custom_wb_layout='Blue')
refs=['A/0001','B/0001','C/0001']
calls=[]
def render(dt,n,print_format,as_pdf):
    assert dt=='Sales Invoice' and as_pdf
    calls.append((n,print_format))
    return ('%PDF-fixture '+n+' '+print_format).encode()
F.get_print=render
batch.download(json.dumps(refs))
test('customer, standard, override',calls==list(zip(refs,['Blue','Standard','Blue'])))
with zipfile.ZipFile(io.BytesIO(F.local.response.filecontent)) as zipf:
    meta=json.loads(zipf.read('index.json'))
    test('one file per selected invoice',len(meta)==3 and len(zipf.namelist())==4)
    for i,row in enumerate(meta):
        data=zipf.read(row['file']).decode()
        test('isolated '+refs[i],refs[i] in data and all(n not in data for n in refs if n!=refs[i]) and '/' not in row['file'])
reject('empty',[]);reject('repeated',refs*2);reject('batch cap',[str(i) for i in range(26)])
calls.clear()
d['Sales Invoice','C/0001'].check_permission=lambda kind: F.throw('denied')
reject('last denied',refs);test('no render before permission preflight',not calls)
F.get_print=lambda *a,**kw:b'not a document'
reject('invalid PDF response',refs[:1])
print('BATCH PASS',len(r))
