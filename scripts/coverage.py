"""Compute Gettext POT/PO translation coverage and quality metrics."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.po_utils import PoCatalog, check_placeholder_parity, parse_po_file


@dataclass
class ModuleStats:
    """Coverage breakdown for a single app sub-module."""

    module: str
    total: int
    covered: int
    missing: int

    @property
    def coverage_pct(self) -> float:
        return (self.covered / self.total * 100.0) if self.total else 100.0


@dataclass
class AppCoverageReport:
    """Coverage metrics for a single Frappe/ERPNext app."""

    app: str
    pot_entries: int
    po_entries: int
    covered: int
    missing: int
    fuzzy: int
    placeholder_errors: int
    identical_english: int
    coverage_pct: float
    top_missing_modules: list[ModuleStats]


def compute_app_coverage(
    app: str,
    pot_path: Path,
    po_path: Path,
    overlay_po_path: Path | None = None,
    top_modules: int = 12,
) -> AppCoverageReport:
    """Evaluate how completely `po_path` (plus optional `overlay_po_path`) covers `pot_path`."""
    pot = parse_po_file(pot_path)
    po = parse_po_file(po_path)

    merged_map = po.by_key()
    if overlay_po_path and overlay_po_path.exists():
        overlay = parse_po_file(overlay_po_path)
        for key, entry in overlay.by_key().items():
            if entry.is_translated:
                merged_map[key] = entry

    pot_map = pot.by_key()
    covered = 0
    fuzzy = 0
    placeholder_errors = 0
    identical_english = 0

    mod_total: Counter[str] = Counter()
    mod_missing: Counter[str] = Counter()

    for key, pot_entry in pot_map.items():
        po_entry = merged_map.get(key)
        is_cov = False
        if po_entry is not None:
            if po_entry.is_fuzzy:
                fuzzy += 1
            elif po_entry.is_translated:
                is_cov = True
                covered += 1
                if check_placeholder_parity(pot_entry.msgid, po_entry.msgstr):
                    placeholder_errors += 1
                if po_entry.msgstr == pot_entry.msgid and re.search(r"[A-Za-z]{3,}", pot_entry.msgid):
                    identical_english += 1

        modules = _extract_modules(pot_entry.refs)
        for mod in modules:
            mod_total[mod] += 1
            if not is_cov:
                mod_missing[mod] += 1

    total = len(pot_map)
    missing = total - covered
    pct = (covered / total * 100.0) if total else 100.0

    top_mods = [
        ModuleStats(
            module=mod,
            total=mod_total[mod],
            covered=mod_total[mod] - miss,
            missing=miss,
        )
        for mod, miss in mod_missing.most_common(top_modules)
    ]

    return AppCoverageReport(
        app=app,
        pot_entries=total,
        po_entries=len(po.entries),
        covered=covered,
        missing=missing,
        fuzzy=fuzzy,
        placeholder_errors=placeholder_errors,
        identical_english=identical_english,
        coverage_pct=round(pct, 2),
        top_missing_modules=top_mods,
    )


def _extract_modules(refs: list[str]) -> set[str]:
    modules: set[str] = set()
    for ref in refs:
        parts = ref.split("/")
        if len(parts) >= 2:
            modules.add(parts[1])
    return modules or {"(other)"}


def format_markdown_report(reports: list[AppCoverageReport]) -> str:
    """Format one or more `AppCoverageReport` objects into Markdown."""
    lines = [
        "| App | POT Entries | Covered | Coverage | Missing | Placeholder Errors | Identical English |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    total_pot = 0
    total_cov = 0
    total_miss = 0
    total_ph = 0
    total_eq = 0
    for r in reports:
        total_pot += r.pot_entries
        total_cov += r.covered
        total_miss += r.missing
        total_ph += r.placeholder_errors
        total_eq += r.identical_english
        lines.append(
            f"| `{r.app}` | {r.pot_entries:,} | {r.covered:,} | {r.coverage_pct:.2f}% | "
            f"{r.missing:,} | {r.placeholder_errors} | {r.identical_english} |"
        )
    if len(reports) > 1 and total_pot:
        pct = total_cov / total_pot * 100.0
        lines.append(
            f"| **Total** | **{total_pot:,}** | **{total_cov:,}** | **{pct:.2f}%** | "
            f"**{total_miss:,}** | **{total_ph}** | **{total_eq}** |"
        )

    for r in reports:
        lines.append("")
        lines.append(f"### `{r.app}` Top Missing Modules")
        for m in r.top_missing_modules:
            lines.append(
                f"- `{m.module}`: missing {m.missing} / {m.total} ({m.coverage_pct:.1f}% covered)"
            )
    return "\n".join(lines) + "\n"


def _parse_pair(spec: str) -> tuple[str, Path, Path]:
    parts = spec.split(":", 2)
    if len(parts) != 3:
        raise argparse.ArgumentTypeError(f"Expected APP:POT_PATH:PO_PATH, got: {spec!r}")
    # Handle Windows drive letters like C:\... if split on ":" broke them
    if len(parts[1]) == 1 and parts[2].startswith("\\"):
        raise argparse.ArgumentTypeError(
            f"Use '=' or pass --pot/--po separately on Windows paths with drive letters: {spec!r}"
        )
    return parts[0], Path(parts[1]), Path(parts[2])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Analyze ERPNext/Frappe zh.po translation coverage.")
    parser.add_argument("--app", default="app", help="App name when using --pot and --po.")
    parser.add_argument("--pot", type=Path, help="Path to main.pot file.")
    parser.add_argument("--po", type=Path, help="Path to zh.po file.")
    parser.add_argument(
        "--pair",
        action="append",
        default=[],
        help="Multi-app spec in the form app|pot_path|po_path (or app:pot:po on POSIX).",
    )
    parser.add_argument("--overlay", type=Path, help="Optional erpnext_zh override zh.po path.")
    parser.add_argument("--top-modules", type=int, default=12, help="Number of top missing modules to show.")
    parser.add_argument("--json-out", type=Path, help="Write JSON report to path.")
    parser.add_argument("--md-out", type=Path, help="Write Markdown report to path.")
    args = parser.parse_args(argv)

    pairs: list[tuple[str, Path, Path]] = []
    if args.pot and args.po:
        pairs.append((args.app, args.pot, args.po))
    for item in args.pair:
        if "|" in item:
            app_name, pot_s, po_s = item.split("|", 2)
            pairs.append((app_name, Path(pot_s), Path(po_s)))
        else:
            pairs.append(_parse_pair(item))

    if not pairs:
        parser.error("Provide --pot and --po, or at least one --pair.")

    reports = [
        compute_app_coverage(
            app=app_name,
            pot_path=pot_p,
            po_path=po_p,
            overlay_po_path=args.overlay,
            top_modules=args.top_modules,
        )
        for app_name, pot_p, po_p in pairs
    ]

    md = format_markdown_report(reports)
    print(md)

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(
            json.dumps([asdict(r) for r in reports], ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    if args.md_out:
        args.md_out.parent.mkdir(parents=True, exist_ok=True)
        args.md_out.write_text(md, encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
