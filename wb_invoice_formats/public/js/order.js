frappe.ui.form.on('Sales Order', {
  refresh(frm) {
    if (frm.doc.docstatus !== 1 || frm.is_dirty()) return;
    frm.add_custom_button(__('Stage service invoice'), () =>
      frappe.prompt(
        [
          {
            fieldname: 'mode',
            fieldtype: 'Select',
            options: 'Remaining\nPercent\nAmount',
            reqd: 1,
            label: __('Method'),
          },
          {
            fieldname: 'amount',
            fieldtype: 'Float',
            label: __('Amount or percent'),
            depends_on: "eval:doc.mode!='Remaining'",
          },
        ],
        async (values) => {
          const r = await frappe.call({
            method: 'wb_invoice_formats.api.stage',
            args: { order: frm.doc.name, ...values },
            freeze: true,
          });
          if (r.message) frappe.set_route('Form', 'Sales Invoice', r.message);
        },
        __('Draft only'),
        __('Create draft')
      )
    );
  },
});
