from django.urls import path
from finreports import views
from finreports import views_crm, views_esg, views_ai, views_exports

urlpatterns = [
    # ---- Auth ----
    path("login/",          views.login_view,    name="login"),
    path("logout/",         views.logout_view,   name="logout"),
    path("access-denied/",  views.access_denied, name="access_denied"),

    # ---- Home + Search ----
    path("",            views.index,     name="index"),
    path("search/",     views.search,    name="search"),
    path("dashboard/",  views.dashboard, name="dashboard"),

    # ---- IFRS Financial Reports (legacy) ----
    path("balancesheet/",      views.balancesheet,      name="bs"),
    path("balancesheet/pdf/",  views.balancesheet_pdf,  name="bs_pdf"),
    path("pl/",                views.pl,                name="pl"),
    path("pl/pdf/",            views.pl_pdf,            name="pl_pdf"),
    path("cashflow/",          views.cash_flow,         name="cashflow"),
    path("cashflow/pdf/",      views.cash_flow_pdf,     name="cashflow_pdf"),
    path("trialbalance/",      views.trial_balance,     name="trialbalance"),
    path("trialbalance/pdf/",  views.trial_balance_pdf, name="tb_pdf"),
    path("generalledger/",     views.general_ledger,    name="generalledger"),
    path("notes/",             views.notes_to_fs,       name="notes"),

    # ---- Operational reports ----
    path("araging/",          views.araging,          name="araging"),
    path("araging/pdf/",      views.araging_pdf,      name="araging_pdf"),
    path("apaging/",          views.ap_aging,         name="apaging"),
    path("fixedassets/",      views.fixed_assets,     name="fixedassets"),
    path("fixedassets/pdf/",  views.fixed_assets_pdf, name="fa_pdf"),
    path("payroll/",          views.payroll,          name="payroll"),
    path("payroll/pdf/",      views.payroll_pdf,      name="payroll_pdf"),
    path("budget/",           views.budget_vs_actual, name="budget"),

    # ---- Custom Reports & Analytics ----
    path("reports/", views.custom_reports, name="custom_reports"),

    # ---- Invoicing ----
    path("invoicing/",                          views.invoice_list,          name="invoice_list"),
    path("invoicing/new/",                      views.invoice_create,        name="invoice_create"),
    path("invoicing/<int:invoice_id>/",         views.invoice_detail,        name="invoice_detail"),
    path("invoicing/<int:invoice_id>/pdf/",     views.invoice_pdf_view,      name="invoice_pdf"),
    path("invoicing/<int:invoice_id>/paid/",    views.invoice_mark_paid,     name="invoice_paid"),
    path("invoicing/<int:invoice_id>/remind/",  views.invoice_send_reminder, name="invoice_remind"),

    # ---- Expenses ----
    path("expenses/",                          views.expense_list,    name="expense_list"),
    path("expenses/new/",                      views.expense_create,  name="expense_create"),
    path("expenses/<int:expense_id>/approve/", views.expense_approve, name="expense_approve"),

    # ---- Banking ----
    path("banking/",                                   views.bank_accounts_list,     name="bank_list"),
    path("banking/new/",                               views.bank_account_create,    name="bank_create"),
    path("banking/<int:account_id>/transactions/",     views.bank_transactions_list, name="bank_txns"),
    path("banking/<int:account_id>/transactions/add/", views.bank_transaction_add,   name="bank_txn_add"),
    path("banking/reconcile/<int:txn_id>/",            views.reconcile_transaction,  name="reconcile"),

    # ---- Time Tracking ----
    path("time/",         views.project_list,      name="project_list"),
    path("time/new/",     views.project_create,    name="project_create"),
    path("time/entries/", views.time_entry_list,   name="time_entries"),
    path("time/log/",     views.time_entry_create, name="time_log"),

    # ---- Inventory ----
    path("inventory/",          views.inventory_list,        name="inventory_list"),
    path("inventory/new/",      views.inventory_item_create, name="inventory_create"),
    path("inventory/movement/", views.stock_movement_create, name="stock_movement"),

    # ---- Tax ----
    path("tax/",        views.tax_management,    name="tax"),
    path("tax/return/", views.tax_return_create, name="tax_return"),

    # ---- Multi-Currency & FX ----
    path("currency/",       views.exchange_rates,       name="exchange_rates"),
    path("currency/new/",   views.exchange_rate_create, name="rate_create"),
    path("fx-revaluation/", views.fx_revaluation_view,  name="fx_reval"),

    # ---- Mileage ----
    path("mileage/",     views.mileage_list,   name="mileage_list"),
    path("mileage/log/", views.mileage_create, name="mileage_log"),

    # ---- Chart of Accounts ----
    path("coa/",     views.coa_list,   name="coa_list"),
    path("coa/new/", views.coa_create, name="coa_create"),

    # ---- Enterprise: Multi-Company ----
    path("companies/",        views.company_list,   name="company_list"),
    path("companies/new/",    views.company_create, name="company_create"),
    path("companies/switch/", views.switch_company, name="switch_company"),

    # ---- Enterprise: Consolidation ----
    path("consolidation/",                          views.consolidation,            name="consolidation"),
    path("consolidation/ic/new/",                   views.ic_transaction_create,    name="ic_create"),
    path("consolidation/ic/<int:ic_id>/eliminate/", views.eliminate_ic_transaction, name="ic_eliminate"),
    path("consolidation/run/",                      views.consolidation_run_create, name="consol_run"),

    # ---- Enterprise: Dimensions ----
    path("dimensions/",           views.dimensions_list,        name="dimensions"),
    path("dimensions/new/",       views.dimension_create,       name="dim_create"),
    path("dimensions/value/new/", views.dimension_value_create, name="dim_value_create"),
    path("dimensions/report/",    views.dimensional_report,     name="dim_report"),

    # ---- Enterprise: Segments (IFRS 8) ----
    path("segments/",          views.segment_report,      name="segment_report"),
    path("segments/new/",      views.segment_create,      name="segment_create"),
    path("segments/data/new/", views.segment_data_create, name="segment_data"),

    # ---- Enterprise: Revenue Recognition (IFRS 15) ----
    path("revrec/",                            views.rev_rec_list,     name="revrec_list"),
    path("revrec/new/",                        views.rev_rec_create,   name="revrec_create"),
    path("revrec/<int:contract_id>/schedule/", views.rev_rec_schedule, name="revrec_schedule"),

    # ---- Enterprise: Workflows & Approvals ----
    path("workflows/",                           views.workflow_rules_view,  name="workflows"),
    path("workflows/rule/new/",                  views.workflow_rule_create, name="wf_rule"),
    path("workflows/approve/<int:approval_id>/", views.workflow_approve,     name="wf_approve"),

    # ---- Enterprise: Project Accounting ----
    path("projects/",                             views.project_accounting,  name="proj_accounting"),
    path("projects/cost/new/",                    views.project_cost_create, name="proj_cost"),
    path("projects/<int:project_id>/completion/", views.project_pct_update,  name="proj_pct"),

    # ---- Enterprise: Audit Trail ----
    path("audit/", views.audit_log_view, name="audit_log"),

    # ---- Enterprise: Period Management ----
    path("periods/",      views.period_management, name="periods"),
    path("periods/lock/", views.period_lock,       name="period_lock"),

    # ---- Data Entry ----
    path("data/",                             views.data_entry_home,      name="data_home"),
    path("data/customers/",                   views.customer_list,        name="customer_list"),
    path("data/customers/new/",               views.customer_create,      name="customer_create"),
    path("data/customers/<str:customer_id>/", views.customer_detail,      name="customer_detail"),
    path("data/sales-orders/",                views.sales_order_list,     name="so_list"),
    path("data/sales-orders/new/",            views.sales_order_create,   name="so_create"),
    path("data/sales-orders/<int:order_id>/", views.sales_order_detail,   name="so_detail"),
    path("data/journal-entries/",             views.journal_entry_list,   name="je_list"),
    path("data/journal-entries/new/",         views.journal_entry_create, name="je_create"),
    path("data/ar-receipts/",                 views.ar_receipt_list,      name="ar_receipt_list"),
    path("data/ar-receipts/new/",             views.ar_receipt_create,    name="ar_receipt_create"),
    path("data/ap-invoices/",                 views.ap_invoice_list,      name="ap_invoice_list"),
    path("data/ap-invoices/new/",             views.ap_invoice_create,    name="ap_invoice_create"),
    path("data/employees/",                   views.employee_list,        name="employee_list"),
    path("data/employees/new/",               views.employee_create,      name="employee_create"),
    path("data/fixed-asset/new/",             views.fixed_asset_create,   name="fa_create"),
    path("data/budget/",                      views.budget_entry,         name="budget_entry"),

    # ---- GL shortcut ----
    path("gl/<int:gl_number>/", views.gl_account_detail, name="gl_detail"),

    # ---- Admin Panel ----
    path("admin-panel/",                            views.admin_panel,   name="admin_panel"),
    path("admin-panel/reset/",                      views.system_reset,  name="system_reset"),
    path("admin-panel/users/new/",                  views.user_create,   name="user_create"),
    path("admin-panel/users/<int:user_id>/edit/",   views.user_edit,     name="user_edit"),
    path("admin-panel/users/<int:user_id>/toggle/", views.user_toggle,   name="user_toggle"),
    path("admin-panel/users/<int:user_id>/delete/", views.user_delete,   name="user_delete"),

    # ---- JSON API ----
    path("api/pl/",            views.pl_json,            name="pl_json"),
    path("api/balance_sheet/", views.balance_sheet_json, name="balance_sheet_json"),
    path("api/ar_aging/",      views.araging_json,       name="araging_json"),
    path("api/trial_balance/", views.trial_balance_json, name="trial_balance_json"),
    path("api/kpis/",          views.kpi_json,           name="kpi_json"),

    # ---- Misc ----
    path("smart/",                                  views.smart_dashboard,     name="smart_dashboard"),
    path("payroll/payslip/<str:employee_id>/",      views.payslip_view,        name="payslip"),
    path("payroll/payslip/<str:employee_id>/pdf/",  views.payslip_pdf_view,    name="payslip_pdf"),
    path("receipts/",                               views.receipt_upload,      name="receipt_upload"),
    path("forecast/",                               views.cashflow_forecast,   name="cf_forecast"),
    path("vendors/",                                views.vendor_list,         name="vendor_list"),
    path("currency/convert/",                       views.currency_converter,  name="converter"),
    path("multicurrency/",                          views.multicurrency_dashboard, name="multicurrency_dash"),
    path("budget-dashboard/",                       views.budget_dashboard,    name="budget_dashboard"),
    path("stock-alerts/",                           views.stock_alerts,        name="stock_alerts"),
    path("health/",                                 views.financial_health,    name="financial_health"),
    path("payroll/detail/",                         views.payroll_detail,      name="payroll_detail"),

    # ---- GRI Sustainability (legacy) ----
    path("gri/",   views.gri_index, name="gri_index"),
    path("gri/1/", views.gri1,      name="gri1"),
    path("gri/2/", views.gri2,      name="gri2"),
    path("gri/3/", views.gri3,      name="gri3"),

    # ==========================================================================
    #   SAGE PRO REWORK LAYER
    # ==========================================================================

    # ---- Structured ESG (GRI + IFRS S1/S2) ----
    path("esg/",              views_esg.esg_dashboard,    name="esg_dashboard"),
    path("esg/data/new/",     views_esg.esg_data_entry,   name="esg_data_entry"),
    path("esg/snapshot/",     views_esg.esg_snapshot,     name="esg_snapshot"),
    path("esg/pdf/",          views_esg.esg_pdf,          name="esg_pdf"),
    path("esg/excel/",        views_esg.esg_excel,        name="esg_excel"),
    path("esg/ai-narrative/", views_esg.esg_ai_narrative, name="esg_ai_narrative"),

    # ---- CRM ----
    path("crm/",                                    views_crm.crm_dashboard,        name="crm_dashboard"),
    path("crm/leads/",                              views_crm.lead_list,            name="crm_leads"),
    path("crm/leads/new/",                          views_crm.lead_create,          name="crm_lead_create"),
    path("crm/leads/<int:lead_id>/",                views_crm.lead_detail,          name="crm_lead_detail"),
    path("crm/opportunities/",                      views_crm.opportunity_list,     name="crm_opportunities"),
    path("crm/opportunities/new/",                  views_crm.opportunity_create,   name="crm_opportunity_create"),
    path("crm/opportunities/<int:opportunity_id>/", views_crm.opportunity_detail,   name="crm_opportunity_detail"),
    path("crm/activities/new/",                     views_crm.activity_create,      name="crm_activity_create"),

    # ---- AI Assistant (Anthropic Claude) ----
    path("ai/",                       views_ai.ai_chat_home,       name="ai_home"),
    path("ai/<int:conversation_id>/", views_ai.ai_chat_thread,     name="ai_thread"),
    path("ai/send/",                  views_ai.ai_chat_send,       name="ai_send"),
    path("ai/journal/",               views_ai.ai_journal_suggest, name="ai_journal"),
    path("ai/anomaly-scan/",          views_ai.ai_anomaly_scan,    name="ai_anomaly"),
    path("ai/pl-narrative/",          views_ai.ai_pl_narrative,    name="ai_pl_narrative"),

    # ---- Structured PDF + Excel exporters ----
    path("export/bs/pdf/",  views_exports.bs_pdf_v2, name="export_bs_pdf"),
    path("export/pl/pdf/",  views_exports.pl_pdf_v2, name="export_pl_pdf"),
    path("export/cf/pdf/",  views_exports.cf_pdf_v2, name="export_cf_pdf"),
    path("export/tb/pdf/",  views_exports.tb_pdf_v2, name="export_tb_pdf"),
    path("export/bs/xlsx/", views_exports.bs_xlsx,   name="export_bs_xlsx"),
    path("export/pl/xlsx/", views_exports.pl_xlsx,   name="export_pl_xlsx"),
    path("export/cf/xlsx/", views_exports.cf_xlsx,   name="export_cf_xlsx"),
    path("export/tb/xlsx/", views_exports.tb_xlsx,   name="export_tb_xlsx"),
]
