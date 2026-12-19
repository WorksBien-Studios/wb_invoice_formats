// Preserve ERPNext's native list setup. No untrusted text goes into markup.
(() => {
  const list = frappe.listview_settings['Sales Invoice'] || {};
  const original = list.onload;
  list.onload = function (view) {
    if (original) original.call(this, view);
    function selected() {
      const names = view.get_checked_items().map((x) => x.name);
      if (!names.length || names.length > 25) frappe.throw(__('Choose 1 to 25 invoices.'));
      return names;
    }
    view.page.add_menu_item(__('Review selected invoice formats'), async () => {
      const links = [];
      for (const name of selected()) {
        const { message: format } = await frappe.call({
          method: 'wb_invoice_formats.api.selected',
          args: { invoice: name },
        });
        const a = document.createElement('a');
        a.target = '_blank';
        a.rel = 'noopener';
        a.textContent = name + ' · ' + format;
        a.href = '/printview?' + new URLSearchParams({ doctype: 'Sales Invoice', name, format });
        links.push(a.outerHTML);
      }
      frappe.msgprint({ title: __('Review individually'), message: links.join('<br>') });
    });
    let pending = false;
    view.page.add_menu_item(__('Download invoice PDFs'), async () => {
      if (pending) return;
      const invoices = JSON.stringify(selected());
      pending = true;
      try {
        const r = await fetch('/api/method/wb_invoice_formats.batch.download', {
          method: 'POST',
          headers: { 'X-Frappe-CSRF-Token': frappe.csrf_token },
          credentials: 'same-origin',
          redirect: 'error',
          body: new URLSearchParams({ invoices }),
        });
        if (!r.ok) throw Error();
        const file = await r.blob();
        if ((await file.slice(0, 2).text()) !== 'PK') throw Error();
        const a = document.createElement('a');
        a.href = URL.createObjectURL(file);
        a.download = 'sales-invoices.zip';
        document.body.append(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 15000);
      } catch {
        frappe.msgprint(
          __(
            'No batch was downloaded. Check print permissions and formats, then try a smaller selection.'
          )
        );
      } finally {
        pending = false;
      }
    });
  };
  frappe.listview_settings['Sales Invoice'] = list;
})();
