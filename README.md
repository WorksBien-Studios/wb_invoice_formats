# Invoice Formats for ERPNext

Choose the invoice layout your customer expects. Preview it on a saved invoice or download separate PDFs for up to 25 invoices. Each ZIP includes an index connecting every invoice to its layout and file. The app also creates a single draft installment on eligible service orders.

**Status** • Version 0.3.1 for evaluation on a disposable ERPNext site. Targets MariaDB with matching Frappe and ERPNext major versions 15 or 16. Review the output under your own accounting, tax and document rules before production use.

## Install on a test bench

Back up the site first. From the bench directory, replace test.localhost with the test site name.

```sh
bench get-app https://github.com/WorksBien-Studios/wb_invoice_formats.git
bench --site test.localhost install-app wb_invoice_formats
bench --site test.localhost migrate
bench build --app wb_invoice_formats
bench --site test.localhost clear-cache
```

1. In Customer, set **Default invoice layout** to WB Invoice Classic, Compact or Ledger. Edit the layouts in Print Format. Existing formats with those names are preserved. A missing layout is re-created on migration. Disable a layout to retire it.
2. In Sales Invoice, save an optional **Invoice layout override**, then use **Preview selected format**. The override takes priority, followed by the customer setting, then Standard. ERPNext's built-in Print command remains available independently. On v15 the built-in Standard layout can clip the last amount column on wide tables. Check the PDF before sharing and select Classic or Compact if needed.
3. Select saved invoices on the list. Choose **Review selected invoice formats**, then **Download invoice PDFs**. The whole batch stops on a denied document, a failed print or more than 50 MB of PDF data. The server checks invoice read and print rights, customer read rights and access to the selected layout.
4. In a submitted Sales Order, select **Stage service invoice**. Choose the remaining balance, a percentage of the original value, or an amount in order currency. Review the new draft before submitting. A second linked draft stops the operation. Recheck the balance if other integrations also create invoices.

Staging supports a single non-stock service of one unit, fractional quantities, positive amounts, no tax, advance, additional discount or rounding adjustment. Returns and mismatched currencies require manual reconciliation. The app does not submit, email or collect payment. Starter formats are English source templates with translatable labels. Add local registration, payment and other required particulars before use.

## Verification and removal

Run `python3 tests/batch_contract.py` and `python3 tests/install_contract.py` from the repository root. CI adds JavaScript syntax, lint, wheel contents and Jinja rendering checks. These use synthetic data. For a real site, run `bench --site test.localhost execute wb_invoice_formats.smoke.check` after installation. This command checks only the link fields and layout metadata. Only disposable CI sites render the bundled fixtures for the pagination test. Also test a restricted role, the PDF engine, an edited customer default, duplicate drafts and two concurrent requests before putting the app into use.

This extension uses the existing site database, PDF renderer and user session. It sends no documents to an outside service. Downloaded archives contain private data. Restrict and remove them according to your retention rules.

Before removal, export edited formats, clear layout references and back up the site. Test `bench --site test.localhost uninstall-app wb_invoice_formats` on a copy first. Inspect the two custom fields and three layouts before manually retiring any retained configuration. Preserve accounting records. Restore the backup if verification fails.

Copyright WorksBien Studios Inc. Distributed under [GPL-3.0-only](LICENSE).
