"""Post-install and post-migrate localization defaults for ERPNext ZH."""

from __future__ import annotations

import frappe
from frappe.translate import clear_cache as clear_translation_cache
from frappe.translate import set_default_language

DEFAULT_LANGUAGE = "zh"
DEFAULT_TIMEZONE = "Asia/Shanghai"
DEFAULT_COUNTRY = "China"
DEFAULT_CURRENCY = "CNY"
DEFAULT_DATE_FORMAT = "yyyy-mm-dd"
DEFAULT_TIME_FORMAT = "HH:mm:ss"
DEFAULT_NUMBER_FORMAT = "#,###.##"
DEFAULT_FIRST_DAY_OF_WEEK = "Monday"


def after_install() -> None:
    """Apply Chinese localization defaults after installing erpnext_zh."""
    apply_china_defaults(overwrite_existing=False)
    clear_translation_cache()
    frappe.db.commit()


def after_migrate() -> None:
    """Refresh translation cache after site migrations."""
    ensure_zh_language_enabled()
    clear_translation_cache()


def apply_china_defaults(overwrite_existing: bool = False) -> None:
    """Configure Chinese language, timezone, date/number formats, and CNY defaults.

    Args:
        overwrite_existing: When True, overwrite already configured System Settings
            and Global Defaults fields instead of filling only empty/default values.
    """
    ensure_zh_language_enabled()
    _configure_system_settings(overwrite_existing=overwrite_existing)
    _enable_cny_currency(overwrite_existing=overwrite_existing)
    set_default_language(DEFAULT_LANGUAGE)


def ensure_zh_language_enabled() -> None:
    """Ensure Simplified Chinese ('zh') exists and is enabled in Language DocType."""
    if frappe.db.exists("Language", DEFAULT_LANGUAGE):
        if not frappe.db.get_value("Language", DEFAULT_LANGUAGE, "enabled"):
            frappe.db.set_value("Language", DEFAULT_LANGUAGE, "enabled", 1)
        return

    doc = frappe.get_doc(
        {
            "doctype": "Language",
            "language_code": DEFAULT_LANGUAGE,
            "language_name": "简体中文",
            "enabled": 1,
        }
    )
    doc.insert(ignore_permissions=True)


def _configure_system_settings(overwrite_existing: bool = False) -> None:
    settings = frappe.get_single("System Settings")
    updates = {
        "language": DEFAULT_LANGUAGE,
        "time_zone": DEFAULT_TIMEZONE,
        "country": DEFAULT_COUNTRY,
        "date_format": DEFAULT_DATE_FORMAT,
        "time_format": DEFAULT_TIME_FORMAT,
        "number_format": DEFAULT_NUMBER_FORMAT,
        "first_day_of_the_week": DEFAULT_FIRST_DAY_OF_WEEK,
    }
    changed = False
    for fieldname, target_value in updates.items():
        current = settings.get(fieldname)
        if overwrite_existing or not current or (fieldname == "language" and current == "en"):
            if current != target_value:
                settings.set(fieldname, target_value)
                changed = True

    if changed:
        settings.flags.ignore_mandatory = True
        settings.save(ignore_permissions=True)


def _enable_cny_currency(overwrite_existing: bool = False) -> None:
    if frappe.db.exists("Currency", DEFAULT_CURRENCY):
        if not frappe.db.get_value("Currency", DEFAULT_CURRENCY, "enabled"):
            frappe.db.set_value("Currency", DEFAULT_CURRENCY, "enabled", 1)

    global_defaults = frappe.get_single("Global Defaults")
    current_currency = global_defaults.get("default_currency")
    if overwrite_existing or not current_currency:
        global_defaults.default_currency = DEFAULT_CURRENCY
        global_defaults.flags.ignore_mandatory = True
        global_defaults.save(ignore_permissions=True)
