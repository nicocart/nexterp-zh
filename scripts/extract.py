"""Fetch upstream Frappe/ERPNext V16 POT/PO files and extract untranslated or broken strings."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.po_utils import (
    PoCatalog,
    PoEntry,
    check_html_parity,
    check_placeholder_parity,
    parse_po_file,
)

UPSTREAM_REPOS = {
    "frappe": "frappe/frappe",
    "erpnext": "frappe/erpnext",
}

HIGH_PRIORITY_MODULES = (
    "stock",
    "manufacturing",
    "accounts",
    "buying",
    "selling",
    "setup",
    "desk",
    "public",
)


def fetch_upstream_files(
    dest_dir: Path,
    branch: str = "version-16",
    apps: tuple[str, ...] = ("frappe", "erpnext"),
) -> dict[str, tuple[Path, Path]]:
    """Download `main.pot` and `zh.po` for each requested upstream app."""
    results: dict[str, tuple[Path, Path]] = {}
    for app in apps:
        repo = UPSTREAM_REPOS[app]
        app_dir = dest_dir / app / "locale"
        app_dir.mkdir(parents=True, exist_ok=True)
        pot_path = app_dir / "main.pot"
        po_path = app_dir / "zh.po"
        for filename, target in (("main.pot", pot_path), ("zh.po", po_path)):
            url = f"https://raw.githubusercontent.com/{repo}/{branch}/{app}/locale/{filename}"
            req = urllib.request.Request(url, headers={"User-Agent": "erpnext-zh-sync/0.1"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                target.write_bytes(resp.read())
        results[app] = (pot_path, po_path)
    return results


def _classify_priority(refs: list[str]) -> tuple[int, str]:
    modules = {ref.split("/")[1] for ref in refs if len(ref.split("/")) >= 2}
    for idx, mod in enumerate(HIGH_PRIORITY_MODULES):
        if mod in modules:
            return (idx, mod)
    first_mod = next(iter(sorted(modules)), "other")
    return (len(HIGH_PRIORITY_MODULES), first_mod)


def extract_todo_items(
    app_files: dict[str, tuple[Path, Path]],
    overlay_po_path: Path,
) -> list[dict]:
    """Build prioritized worklist of untranslated or invalid strings missing from `overlay_po_path`."""
    overlay = parse_po_file(overlay_po_path) if overlay_po_path.exists() else PoCatalog()
    overlay_map = overlay.by_key()

    seen_keys: set[tuple[str, str | None]] = set()
    todo: list[dict] = []

    for app, (pot_path, po_path) in app_files.items():
        pot = parse_po_file(pot_path)
        upstream_po = parse_po_file(po_path)
        upstream_map = upstream_po.by_key()

        for pot_entry in pot.entries:
            key = pot_entry.key
            if key in seen_keys:
                continue

            overlay_entry = overlay_map.get(key)
            if overlay_entry and overlay_entry.is_translated:
                continue

            upstream_entry = upstream_map.get(key)
            reason = None
            current_msgstr = ""

            if upstream_entry is None:
                reason = "missing_from_upstream_po"
            elif upstream_entry.is_fuzzy:
                reason = "fuzzy_in_upstream_po"
                current_msgstr = upstream_entry.msgstr
            elif not upstream_entry.msgstr:
                reason = "untranslated_in_upstream_po"
            else:
                ph_errors = check_placeholder_parity(pot_entry.msgid, upstream_entry.msgstr)
                html_errors = check_html_parity(pot_entry.msgid, upstream_entry.msgstr)
                if ph_errors or html_errors:
                    reason = "invalid_upstream_translation"
                    current_msgstr = upstream_entry.msgstr

            if reason is None:
                continue

            seen_keys.add(key)
            prio_rank, primary_module = _classify_priority(pot_entry.refs)
            todo.append(
                {
                    "app": app,
                    "module": primary_module,
                    "priority": prio_rank,
                    "reason": reason,
                    "msgid": pot_entry.msgid,
                    "msgctxt": pot_entry.msgctxt,
                    "msgid_plural": pot_entry.msgid_plural,
                    "upstream_msgstr": current_msgstr,
                    "refs": pot_entry.refs[:5],
                    "comments": pot_entry.comments[:3],
                }
            )

    todo.sort(key=lambda item: (item["priority"], item["app"], item["msgid"]))
    return todo


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract missing/broken V16 zh translations.")
    parser.add_argument("--branch", default="version-16", help="Upstream Frappe/ERPNext branch.")
    parser.add_argument(
        "--upstream-dir",
        type=Path,
        help="Read already-downloaded <dir>/<app>/locale/{main.pot,zh.po} instead of fetching.",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=ROOT_DIR / ".cache" / "upstream",
        help="Directory to cache downloaded upstream files.",
    )
    parser.add_argument(
        "--overlay",
        type=Path,
        default=ROOT_DIR / "erpnext_zh" / "locale" / "zh.po",
        help="Path to erpnext_zh override zh.po.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT_DIR / ".cache" / "todo.json",
        help="Output JSON worklist path.",
    )
    parser.add_argument("--limit", type=int, default=0, help="Optional cap on exported items (0 = all).")
    args = parser.parse_args(argv)

    if args.upstream_dir:
        app_files = {
            app: (
                args.upstream_dir / app / "locale" / "main.pot",
                args.upstream_dir / app / "locale" / "zh.po",
            )
            for app in ("frappe", "erpnext")
            if (args.upstream_dir / app / "locale" / "main.pot").exists()
        }
    else:
        app_files = fetch_upstream_files(args.cache_dir, branch=args.branch)

    todo = extract_todo_items(app_files, overlay_po_path=args.overlay)
    if args.limit > 0:
        todo = todo[: args.limit]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(todo, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Extracted {len(todo)} pending item(s) -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
