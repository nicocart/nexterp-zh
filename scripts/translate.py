"""Incremental glossary-first and AI-assisted translation pipeline for erpnext_zh."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.po_utils import (
    GlossaryTerm,
    PoCatalog,
    PoEntry,
    check_html_parity,
    check_placeholder_parity,
    load_glossary,
    parse_po_file,
    write_po_file,
)


def match_exact_glossary(
    msgid: str,
    msgctxt: str | None,
    terms: list[GlossaryTerm],
) -> str | None:
    """Return exact glossary translation if a deterministic context-compatible match exists."""
    ctx_lower = (msgctxt or "").lower()
    # Prefer context-specific match first
    for term in terms:
        if term.source == msgid and term.context and term.context.lower() in ctx_lower:
            return term.target
    # Fall back to context-free glossary entry
    for term in terms:
        if term.source == msgid and not term.context:
            return term.target
    return None


def find_relevant_terms(msgid: str, terms: list[GlossaryTerm], limit: int = 12) -> list[GlossaryTerm]:
    """Find glossary terms appearing inside `msgid` to guide LLM translation."""
    lower = msgid.lower()
    matched = [t for t in terms if len(t.source) >= 3 and t.source.lower() in lower]
    matched.sort(key=lambda t: len(t.source), reverse=True)
    return matched[:limit]


def translate_batch_openai(
    batch: list[dict],
    glossary_terms: list[GlossaryTerm],
    api_key: str,
    base_url: str,
    model: str,
) -> dict[int, str]:
    """Call an OpenAI-compatible Chat Completions endpoint for a batch of PO items."""
    relevant_terms: dict[str, str] = {}
    payload_items = []
    for idx, item in enumerate(batch):
        for term in find_relevant_terms(item["msgid"], glossary_terms):
            relevant_terms[term.source] = term.target
        payload_items.append(
            {
                "id": idx,
                "msgid": item["msgid"],
                "msgctxt": item.get("msgctxt"),
                "module": item.get("module"),
            }
        )

    glossary_hint = "\n".join(f"- {src} -> {tgt}" for src, tgt in sorted(relevant_terms.items()))
    system_prompt = (
        "You are a senior ERPNext / Frappe v16 Simplified Chinese (zh-CN) localization engineer.\n"
        "Rules:\n"
        "1. Preserve ALL placeholders verbatim: {0}, {1}, {name}, %s, %(var)s, %.2f.\n"
        "2. Preserve ALL HTML tags and code/field identifiers inside quotes/backticks verbatim.\n"
        "3. Use concise, natural Mainland China ERP terminology.\n"
        "4. Return strictly a JSON object mapping string index keys (\"0\", \"1\", ...) to translated strings."
    )
    if glossary_hint:
        system_prompt += f"\n\nPreferred Glossary:\n{glossary_hint}"

    body = {
        "model": model,
        "temperature": 0.1,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(payload_items, ensure_ascii=False)},
        ],
    }

    url = base_url.rstrip("/") + "/chat/completions"
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "erpnext-zh-translator/0.1",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        resp_data = json.loads(resp.read().decode("utf-8"))

    content = resp_data["choices"][0]["message"]["content"]
    parsed = json.loads(content)
    return {int(k): str(v) for k, v in parsed.items() if str(k).isdigit() and isinstance(v, str)}


def apply_translations(
    todo_items: list[dict],
    po_path: Path,
    glossary_dir: Path,
    use_llm: bool = False,
    batch_size: int = 25,
    max_llm_items: int = 100,
    dry_run: bool = False,
) -> dict[str, int]:
    """Apply glossary and optional LLM translations into `po_path` with strict validation."""
    catalog = parse_po_file(po_path) if po_path.exists() else PoCatalog()
    entry_map = catalog.by_key()
    glossary_terms = load_glossary(glossary_dir)

    stats = {"glossary_applied": 0, "llm_applied": 0, "rejected": 0, "skipped": 0}
    llm_queue: list[dict] = []

    def _accept(item: dict, translated: str, source_tag: str) -> bool:
        if not translated.strip():
            return False
        if check_placeholder_parity(item["msgid"], translated):
            stats["rejected"] += 1
            return False
        if check_html_parity(item["msgid"], translated):
            stats["rejected"] += 1
            return False

        key = (item["msgid"], item.get("msgctxt"))
        if key in entry_map:
            entry_map[key].msgstr = translated
            if "fuzzy" in entry_map[key].flags:
                entry_map[key].flags.remove("fuzzy")
        else:
            new_entry = PoEntry(
                msgid=item["msgid"],
                msgstr=translated,
                msgctxt=item.get("msgctxt"),
                refs=item.get("refs", []),
                comments=item.get("comments", []),
            )
            catalog.entries.append(new_entry)
            entry_map[key] = new_entry

        stats[f"{source_tag}_applied"] += 1
        return True

    for item in todo_items:
        key = (item["msgid"], item.get("msgctxt"))
        if key in entry_map and entry_map[key].is_translated:
            stats["skipped"] += 1
            continue

        exact = match_exact_glossary(item["msgid"], item.get("msgctxt"), glossary_terms)
        if exact is not None:
            _accept(item, exact, "glossary")
        elif item.get("msgid_plural") is None:
            llm_queue.append(item)
        else:
            stats["skipped"] += 1

    if use_llm and llm_queue:
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").strip()
        model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini").strip()
        if not api_key:
            print("OPENAI_API_KEY not set; skipping LLM translation step.", file=sys.stderr)
        else:
            capped = llm_queue[:max_llm_items] if max_llm_items > 0 else llm_queue
            for start in range(0, len(capped), batch_size):
                batch = capped[start : start + batch_size]
                translations = translate_batch_openai(batch, glossary_terms, api_key, base_url, model)
                for idx, item in enumerate(batch):
                    if idx in translations:
                        _accept(item, translations[idx], "llm")

    if not dry_run:
        write_po_file(catalog, po_path)

    return stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Translate pending todo.json items into erpnext_zh/locale/zh.po.")
    parser.add_argument(
        "--todo",
        type=Path,
        default=ROOT_DIR / ".cache" / "todo.json",
        help="Input JSON worklist produced by scripts/extract.py.",
    )
    parser.add_argument(
        "--po",
        type=Path,
        default=ROOT_DIR / "erpnext_zh" / "locale" / "zh.po",
        help="Target PO file to update.",
    )
    parser.add_argument(
        "--glossary-dir",
        type=Path,
        default=ROOT_DIR / "glossary",
        help="Directory containing glossary CSV files.",
    )
    parser.add_argument("--use-llm", action="store_true", help="Enable OpenAI-compatible LLM translation.")
    parser.add_argument("--batch-size", type=int, default=25, help="Items per LLM request.")
    parser.add_argument("--max-llm-items", type=int, default=100, help="Max items to send to LLM per run.")
    parser.add_argument("--dry-run", action="store_true", help="Compute stats without writing PO file.")
    args = parser.parse_args(argv)

    todo_items = json.loads(args.todo.read_text(encoding="utf-8"))
    stats = apply_translations(
        todo_items=todo_items,
        po_path=args.po,
        glossary_dir=args.glossary_dir,
        use_llm=args.use_llm,
        batch_size=args.batch_size,
        max_llm_items=args.max_llm_items,
        dry_run=args.dry_run,
    )
    print(f"Translation run complete: {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
