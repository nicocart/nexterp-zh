from __future__ import annotations

import json
from pathlib import Path

from scripts.coverage import compute_app_coverage
from scripts.extract import extract_todo_items
from scripts.po_utils import load_glossary, parse_po_file
from scripts.translate import apply_translations
from scripts.validate import validate_catalog

ROOT = Path(__file__).resolve().parent.parent


def test_repo_zh_po_is_valid() -> None:
    po_path = ROOT / "erpnext_zh" / "locale" / "zh.po"
    glossary_dir = ROOT / "glossary"
    catalog = parse_po_file(po_path)
    issues = validate_catalog(catalog, glossary_dir=glossary_dir, fail_on_empty=True, fail_on_fuzzy=True)
    errors = [i for i in issues if i.severity == "ERROR"]
    assert errors == []


def test_glossary_files_load_cleanly() -> None:
    terms = load_glossary(ROOT / "glossary")
    assert len(terms) >= 50
    sources = {(t.source, t.context) for t in terms}
    assert ("Work Order", "") in sources
    assert ("Item Variant", "") in sources


def test_extract_translate_and_coverage_pipeline(tmp_path: Path) -> None:
    pot_path = tmp_path / "main.pot"
    upstream_po_path = tmp_path / "upstream_zh.po"
    overlay_po_path = tmp_path / "overlay_zh.po"

    pot_path.write_text(
        'msgid ""\nmsgstr ""\n\n'
        '#: erpnext/manufacturing/doctype/work_order/work_order.json:10\n'
        'msgid "Work Order"\nmsgstr ""\n\n'
        '#: erpnext/stock/doctype/item/item.py:55\n'
        'msgid "Item {0} not found"\nmsgstr ""\n',
        encoding="utf-8",
    )
    upstream_po_path.write_text(
        'msgid ""\nmsgstr ""\n\n'
        'msgid "Work Order"\nmsgstr ""\n\n'
        'msgid "Item {0} not found"\nmsgstr "未找到物料"\n',  # broken placeholder
        encoding="utf-8",
    )
    overlay_po_path.write_text(
        'msgid ""\nmsgstr ""\n\n'
        'msgid "Item {0} not found"\nmsgstr "未找到物料 {0}"\n',
        encoding="utf-8",
    )

    todo = extract_todo_items({"erpnext": (pot_path, upstream_po_path)}, overlay_po_path)
    assert len(todo) == 1
    assert todo[0]["msgid"] == "Work Order"

    stats = apply_translations(
        todo_items=todo,
        po_path=overlay_po_path,
        glossary_dir=ROOT / "glossary",
        use_llm=False,
    )
    assert stats["glossary_applied"] == 1

    report = compute_app_coverage(
        app="erpnext",
        pot_path=pot_path,
        po_path=upstream_po_path,
        overlay_po_path=overlay_po_path,
    )
    assert report.covered == 2
    assert report.missing == 0
    assert report.placeholder_errors == 0
