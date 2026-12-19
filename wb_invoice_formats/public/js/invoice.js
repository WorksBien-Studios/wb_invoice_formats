frappe.ui.form.on('Sales Invoice', {
  setup(frm) {
    frm.set_query('custom_wb_layout', () => ({
      filters: { doc_type: 'Sales Invoice', disabled: 0 },
    }));
  },
  refresh(frm) {
    if (frm.is_new() || frm.is_dirty()) return;
    frm.add_custom_button(__('Preview selected format'), async () => {
      const { message: format } = await frappe.call({
        method: 'wb_invoice_formats.api.selected',
        args: { invoice: frm.doc.name },
      });
      if (format)
        window.open(
          '/printview?' +
            new URLSearchParams({ doctype: 'Sales Invoice', name: frm.doc.name, format }),
          '_blank',
          'noopener'
        );
    });
  },
});
