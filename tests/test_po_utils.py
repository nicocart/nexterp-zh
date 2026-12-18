from __future__ import annotations

from pathlib import Path

from scripts.po_utils import (
    PoCatalog,
    PoEntry,
    check_html_parity,
    check_placeholder_parity,
    parse_po_file,
    write_po_file,
)


def test_parse_and_roundtrip_po(tmp_path: Path) -> None:
    sample = tmp_path / "sample.po"
    sample.write_text(
        'msgid ""\n'
        'msgstr ""\n'
        '"Language: zh\\n"\n\n'
        '#: app/file.py:10\n'
        'msgctxt "Stock Entry Type"\n'
        'msgid "Material Issue"\n'
        'msgstr "物料出库"\n\n'
        '#: app/file.py:20\n'
        '#, python-brace-format\n'
        'msgid "Line 1\\n"\n'
        '"Line {0}"\n'
        'msgstr "第 1 行\\n"\n'
        '"第 {0} 行"\n',
        encoding="utf-8",
    )

    catalog = parse_po_file(sample)
    assert len(catalog.entries) == 2
    assert catalog.entries[0].msgctxt == "Stock Entry Type"
    assert catalog.entries[0].msgstr == "物料出库"
    assert catalog.entries[1].msgid == "Line 1\nLine {0}"
    assert catalog.entries[1].msgstr == "第 1 行\n第 {0} 行"

    out = tmp_path / "out.po"
    write_po_file(catalog, out)
    reparsed = parse_po_file(out)
    assert [e.key for e in reparsed.entries] == [e.key for e in catalog.entries]
    assert [e.msgstr for e in reparsed.entries] == [e.msgstr for e in catalog.entries]


def test_placeholder_parity_checks() -> None:
    assert check_placeholder_parity("Item {0} in {1}", "仓库 {1} 中的物料 {0}") == []
    assert check_placeholder_parity("Total: %(amount).2f", "合计：%(amount).2f") == []
    assert check_placeholder_parity("% of Component Cost", "组件成本占比 %") == []
    assert check_placeholder_parity("Maximum discount % allowed", "允许的最大折扣百分比") == []
    assert check_placeholder_parity("Item {0} in {1}", "物料 {0}") != []
    assert check_placeholder_parity("Hello {name}", "你好 {wrong}") != []
    assert check_placeholder_parity("Value %s", "数值 %d") != []


def test_html_parity_checks() -> None:
    assert check_html_parity("Click <b>here</b><br>", "点击<b>这里</b><br>") == []
    assert check_html_parity("Open <a href='#'>link</a>", "打开链接") != []


def test_duplicate_detection(tmp_path: Path) -> None:
    po = tmp_path / "dup.po"
    po.write_text(
        'msgid ""\nmsgstr ""\n\n'
        'msgid "Submit"\nmsgstr "提交"\n\n'
        'msgid "Submit"\nmsgstr "提交"\n',
        encoding="utf-8",
    )
    catalog = parse_po_file(po)
    assert catalog.duplicates == [("Submit", None)]
