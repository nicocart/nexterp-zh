app_name = "erpnext_zh"
app_title = "ERPNext ZH"
app_publisher = "ERPNext-ZH Contributors"
app_description = "Simplified Chinese localization and Docker distribution for ERPNext v16"
app_email = "maintainers@example.com"
app_license = "gpl-3.0"

# Requires official Frappe + ERPNext v16
required_apps = ["erpnext"]

# Installation & migration hooks
after_install = "erpnext_zh.install.after_install"
after_migrate = "erpnext_zh.install.after_migrate"

# Note on V16 Gettext translation loading order:
# Frappe loads compiled .mo catalogs in installed-app order (frappe -> erpnext -> erpnext_zh).
# Entries in erpnext_zh/locale/zh.po override upstream translations with matching (msgid, msgctxt).
