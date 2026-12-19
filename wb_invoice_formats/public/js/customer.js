frappe.ui.form.on('Customer', {
  setup(frm) {
    frm.set_query('custom_wb_layout', () => ({
      filters: { doc_type: 'Sales Invoice', disabled: 0 },
    }));
  },
});
