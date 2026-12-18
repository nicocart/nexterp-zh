"""Fetch upstream Frappe/ERPNext V16 sources and extract untranslated, broken, or POT-missed strings."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.po_utils import (
    PoCatalog,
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

JS_CALL_RE = re.compile(r"""(?<![A-Za-z0-9_$])__\s*\(\s*(['"])((?:\\.|(?!\1).)+)\1\s*(?:,|\))""")
PY_CALL_RE = re.compile(r"""(?<![A-Za-z0-9_])_\s*\(\s*(['"])((?:\\.|(?!\1).)+)\1\s*(?:,|\))""")
JS_SELECT_LIST_RE = re.compile(
    r"""fieldtype\s*:\s*['"]Select['"][^}]{0,1200}?options\s*:\s*\[([^\]]+)\]""", re.S
)
STR_LITERAL_RE = re.compile(r"""(['"])((?:\\.|(?!\1).)*)\1""")
NAMING_SERIES_RE = re.compile(r"^[A-Z0-9-]+(?:\.[A-Z0-9#]+)+[-.]*$")
IGNORED_SELECT_LITERALS = frozenset(
    {
        "all",
        "left",
        "right",
        "desc",
        "asc",
        "path",
        "browser",
        "referrer",
        "campaign",
        "medium",
        "content",
        "alignment",
        "total",
        "custom",
        "employee",
        "project",
        "date",
        "new-doctype-1",
        "new-doctype-2",
        "Roboto",
        "Open Sans",
        "Lato",
        "Noto Sans",
        "IBM Plex Sans",
        "Lora",
        "Merriweather",
        "Tally",
        "QuickBooks",
        "Zoho",
        "Sage",
        "SAP",
        "Microsoft Dynamics",
        "Oracle NetSuite",
        "Odoo",
        "Xero",
    }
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


def fetch_upstream_repos(
    dest_dir: Path,
    branch: str = "version-16",
    apps: tuple[str, ...] = ("frappe", "erpnext"),
) -> dict[str, Path]:
    """Shallow-clone or update upstream repositories for POT + code-level scanning."""
    repo_dirs: dict[str, Path] = {}
    dest_dir.mkdir(parents=True, exist_ok=True)
    for app in apps:
        repo_path = dest_dir / app
        url = f"https://github.com/{UPSTREAM_REPOS[app]}.git"
        if (repo_path / ".git").exists():
            subprocess.run(
                ["git", "-C", str(repo_path), "fetch", "--depth", "1", "origin", branch],
                check=True,
            )
            subprocess.run(
                ["git", "-C", str(repo_path), "-c", "core.longpaths=true", "checkout", "-f", "FETCH_HEAD"],
                check=True,
            )
        else:
            subprocess.run(
                [
                    "git",
                    "-c",
                    "core.longpaths=true",
                    "clone",
                    "--depth",
                    "1",
                    "--single-branch",
                    "--branch",
                    branch,
                    url,
                    str(repo_path),
                ],
                check=True,
            )
        repo_dirs[app] = repo_path
    return repo_dirs


def _classify_priority(refs: list[str]) -> tuple[int, str]:
    modules = {ref.split("/")[1] for ref in refs if len(ref.split("/")) >= 2}
    for idx, mod in enumerate(HIGH_PRIORITY_MODULES):
        if mod in modules:
            return (idx, mod)
    first_mod = next(iter(sorted(modules)), "other")
    return (len(HIGH_PRIORITY_MODULES), first_mod)


def _is_translatable_ui_string(text: str) -> bool:
    if not text or not re.search(r"[A-Za-z]", text):
        return False
    if text in IGNORED_SELECT_LITERALS:
        return False
    if any(tok in text for tok in ("value:", "label:", "__(", "},")):
        return False
    if NAMING_SERIES_RE.match(text):
        return False
    if re.fullmatch(r"[a-z0-9_.-]+", text) and ("_" in text or "-" in text):
        return False
    return True


def scan_code_todo_items(
    repo_dirs: dict[str, Path],
    translated_msgids: set[str],
    already_queued: set[tuple[str, str | None]],
) -> list[dict]:
    """Scan upstream `.py/.js/.ts/.vue` and DocType `.json` files for strings absent from POT/PO."""
    found: list[dict] = []

    def _add(app: str, rel: str, msgid: str, reason: str) -> None:
        if not _is_translatable_ui_string(msgid):
            return
        if msgid in translated_msgids or (msgid, None) in already_queued:
            return
        already_queued.add((msgid, None))
        prio_rank, primary_module = _classify_priority([rel])
        found.append(
            {
                "app": app,
                "module": primary_module,
                "priority": prio_rank,
                "reason": reason,
                "msgid": msgid,
                "msgctxt": None,
                "msgid_plural": None,
                "upstream_msgstr": "",
                "refs": [rel],
                "comments": [],
            }
        )

    for app, repo_root in repo_dirs.items():
        package_root = repo_root / app
        if not package_root.exists():
            continue
        for p in sorted(package_root.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(repo_root).as_posix()
            if any(seg in rel for seg in ("/tests/", "/test_", "/node_modules/", "/dist/", "/harness/")):
                continue

            suf = p.suffix.lower()
            if suf in (".js", ".ts", ".vue"):
                text = p.read_text(encoding="utf-8", errors="ignore")
                for _, lit in JS_CALL_RE.findall(text):
                    if "\\" not in lit:
                        _add(app, rel, lit, "missing_from_upstream_pot_code")
                for block in JS_SELECT_LIST_RE.findall(text):
                    for _, opt in STR_LITERAL_RE.findall(block):
                        _add(app, rel, opt.strip(), "unwrapped_js_select_option")
            elif suf == ".py":
                text = p.read_text(encoding="utf-8", errors="ignore")
                for _, lit in PY_CALL_RE.findall(text):
                    if "\\" not in lit:
                        _add(app, rel, lit, "missing_from_upstream_pot_code")
            elif suf == ".json":
                try:
                    data = json.loads(p.read_text(encoding="utf-8", errors="ignore"))
                except Exception:
                    continue
                if not isinstance(data, dict) or data.get("doctype") != "DocType":
                    continue
                if data.get("name"):
                    _add(app, rel, str(data["name"]), "missing_from_upstream_pot_doctype")
                for field in data.get("fields", []):
                    if not isinstance(field, dict):
                        continue
                    if field.get("label"):
                        _add(app, rel, str(field["label"]), "missing_from_upstream_pot_doctype")
                    if field.get("fieldtype") == "Select" and isinstance(field.get("options"), str):
                        for opt in field["options"].split("\n"):
                            opt = opt.strip()
                            if opt and "icon" not in opt:
                                _add(app, rel, opt, "missing_from_upstream_pot_doctype")

    return found


def extract_todo_items(
    app_files: dict[str, tuple[Path, Path]],
    overlay_po_path: Path,
    repo_dirs: dict[str, Path] | None = None,
) -> list[dict]:
    """Build prioritized worklist of untranslated, broken, or POT-missed strings missing from `overlay_po_path`."""
    overlay = parse_po_file(overlay_po_path) if overlay_po_path.exists() else PoCatalog()
    overlay_map = overlay.by_key()

    seen_keys: set[tuple[str, str | None]] = set()
    translated_msgids: set[str] = {
        entry.msgid for entry in overlay.entries if entry.is_translated
    }
    todo: list[dict] = []

    for app, (pot_path, po_path) in app_files.items():
        pot = parse_po_file(pot_path)
        upstream_po = parse_po_file(po_path)
        upstream_map = upstream_po.by_key()

        for entry in upstream_po.entries:
            if entry.is_translated:
                translated_msgids.add(entry.msgid)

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

    if repo_dirs:
        todo.extend(scan_code_todo_items(repo_dirs, translated_msgids, seen_keys))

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
        "--fetch-code",
        action="store_true",
        help="Shallow-clone upstream repositories to also scan code/JSON strings lagging behind main.pot.",
    )
    parser.add_argument(
        "--repo-cache-dir",
        type=Path,
        default=ROOT_DIR / ".cache" / "repos",
        help="Directory to cache shallow clones when --fetch-code is enabled.",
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

    repo_dirs: dict[str, Path] | None = None
    if args.fetch_code:
        repo_dirs = fetch_upstream_repos(args.repo_cache_dir, branch=args.branch)
        app_files = {
            app: (
                repo_path / app / "locale" / "main.pot",
                repo_path / app / "locale" / "zh.po",
            )
            for app, repo_path in repo_dirs.items()
        }
    elif args.upstream_dir:
        app_files = {}
        repo_dirs = {}
        for app in ("frappe", "erpnext"):
            direct_pot = args.upstream_dir / app / "locale" / "main.pot"
            direct_po = args.upstream_dir / app / "locale" / "zh.po"
            repo_pot = args.upstream_dir / app / app / "locale" / "main.pot"
            repo_po = args.upstream_dir / app / app / "locale" / "zh.po"
            if repo_pot.exists() and repo_po.exists():
                app_files[app] = (repo_pot, repo_po)
                repo_dirs[app] = args.upstream_dir / app
            elif direct_pot.exists() and direct_po.exists():
                app_files[app] = (direct_pot, direct_po)
        if not repo_dirs:
            repo_dirs = None
    else:
        app_files = fetch_upstream_files(args.cache_dir, branch=args.branch)

    todo = extract_todo_items(app_files, overlay_po_path=args.overlay, repo_dirs=repo_dirs)
    if args.limit > 0:
        todo = todo[: args.limit]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(todo, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Extracted {len(todo)} pending item(s) -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
