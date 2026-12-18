"""Strict CI validation gate for Gettext `.po` translation files and glossaries."""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.po_utils import (
    PoCatalog,
    check_html_parity,
    check_placeholder_parity,
    load_glossary,
    parse_po_file,
)


@dataclass
class ValidationIssue:
    """Single validation error or warning."""

    severity: str  # "ERROR" | "WARN"
    msgid: str
    msgctxt: str | None
    message: str


def validate_catalog(
    catalog: PoCatalog,
    glossary_dir: Path | None = None,
    fail_on_empty: bool = False,
    fail_on_fuzzy: bool = True,
) -> list[ValidationIssue]:
    """Validate PO catalog integrity, placeholders, HTML tags, and optional glossary compliance."""
    issues: list[ValidationIssue] = []

    for dup_id, dup_ctx in catalog.duplicates:
        issues.append(
            ValidationIssue(
                severity="ERROR",
                msgid=dup_id,
                msgctxt=dup_ctx,
                message="Duplicate (msgid, msgctxt) entry in PO file",
            )
        )

    glossary_exact: dict[str, set[str]] = {}
    if glossary_dir:
        for term in load_glossary(glossary_dir):
            if not term.context:
                glossary_exact.setdefault(term.source, set()).add(term.target)

    for entry in catalog.entries:
        if entry.is_fuzzy:
            issues.append(
                ValidationIssue(
                    severity="ERROR" if fail_on_fuzzy else "WARN",
                    msgid=entry.msgid,
                    msgctxt=entry.msgctxt,
                    message="Entry has 'fuzzy' flag (ignored by runtime .mo compilation)",
                )
            )

        targets = list(entry.msgstr_plural.values()) if entry.msgid_plural is not None else [entry.msgstr]
        for idx, target in enumerate(targets):
            if not target:
                issues.append(
                    ValidationIssue(
                        severity="ERROR" if fail_on_empty else "WARN",
                        msgid=entry.msgid,
                        msgctxt=entry.msgctxt,
                        message=f"Empty translation (msgstr[{idx}])"
                        if entry.msgid_plural is not None
                        else "Empty translation",
                    )
                )
                continue

            for err in check_placeholder_parity(entry.msgid, target):
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        msgid=entry.msgid,
                        msgctxt=entry.msgctxt,
                        message=err,
                    )
                )

            for err in check_html_parity(entry.msgid, target):
                issues.append(
                    ValidationIssue(
                        severity="ERROR",
                        msgid=entry.msgid,
                        msgctxt=entry.msgctxt,
                        message=err,
                    )
                )

            if entry.msgctxt is None and entry.msgid in glossary_exact:
                allowed = glossary_exact[entry.msgid]
                if target.strip() not in allowed:
                    issues.append(
                        ValidationIssue(
                            severity="WARN",
                            msgid=entry.msgid,
                            msgctxt=entry.msgctxt,
                            message=f"Differs from glossary target {sorted(allowed)}: got {target!r}",
                        )
                    )

    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate PO translation files.")
    parser.add_argument("po_files", nargs="+", type=Path, help="One or more .po files to validate.")
    parser.add_argument("--glossary-dir", type=Path, help="Optional glossary directory for consistency warnings.")
    parser.add_argument("--fail-on-empty", action="store_true", help="Treat empty msgstr as ERROR.")
    parser.add_argument(
        "--allow-fuzzy",
        action="store_true",
        help="Downgrade fuzzy entries from ERROR to WARN.",
    )
    args = parser.parse_args(argv)

    total_errors = 0
    total_warnings = 0

    for po_path in args.po_files:
        try:
            catalog = parse_po_file(po_path)
        except Exception as exc:
            print(f"[ERROR] {po_path}: failed to parse PO file: {exc}", file=sys.stderr)
            total_errors += 1
            continue

        issues = validate_catalog(
            catalog,
            glossary_dir=args.glossary_dir,
            fail_on_empty=args.fail_on_empty,
            fail_on_fuzzy=not args.allow_fuzzy,
        )
        errors = [i for i in issues if i.severity == "ERROR"]
        warnings = [i for i in issues if i.severity == "WARN"]
        total_errors += len(errors)
        total_warnings += len(warnings)

        print(f"{po_path}: {len(catalog.entries)} entries | {len(errors)} errors | {len(warnings)} warnings")
        for issue in issues[:50]:
            ctx = f" [ctx={issue.msgctxt}]" if issue.msgctxt else ""
            print(f"  [{issue.severity}] {issue.msgid!r}{ctx}: {issue.message}")
        if len(issues) > 50:
            print(f"  ... and {len(issues) - 50} more issues")

    if total_errors:
        print(f"Validation FAILED with {total_errors} error(s).", file=sys.stderr)
        return 1

    print(f"Validation PASSED ({total_warnings} warning(s)).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
