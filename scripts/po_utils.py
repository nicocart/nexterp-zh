"""Pure-Python Gettext PO/POT parser, writer, placeholder checker, and glossary loader."""

from __future__ import annotations

import ast
import csv
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from string import Formatter

DEFAULT_HEADER_LINES = [
    'msgid ""',
    'msgstr ""',
    '"Project-Id-Version: erpnext_zh\\n"',
    '"Report-Msgid-Bugs-To: maintainers@example.com\\n"',
    '"Language-Team: Chinese Simplified\\n"',
    '"Language: zh\\n"',
    '"MIME-Version: 1.0\\n"',
    '"Content-Type: text/plain; charset=UTF-8\\n"',
    '"Content-Transfer-Encoding: 8bit\\n"',
    '"Plural-Forms: nplurals=1; plural=0;\\n"',
]

PRINTF_PLACEHOLDER_RE = re.compile(
    r"%(?:\([a-zA-Z0-9_]+\))?[#0\-+]?(?:\d+|\*)?(?:\.(?:\d+|\*))?[hlL]?[diouxXeEfFgGcrs]"
)
HTML_TAG_RE = re.compile(r"<\s*(/?)\s*([a-zA-Z][a-zA-Z0-9-]*)\b([^>]*)>")
SELF_CLOSING_TAGS = frozenset({"br", "hr", "img", "input", "meta", "link", "wbr"})


@dataclass
class PoEntry:
    """Represents a single Gettext message entry."""

    msgid: str
    msgstr: str = ""
    msgctxt: str | None = None
    msgid_plural: str | None = None
    msgstr_plural: dict[int, str] = field(default_factory=dict)
    flags: list[str] = field(default_factory=list)
    refs: list[str] = field(default_factory=list)
    comments: list[str] = field(default_factory=list)

    @property
    def key(self) -> tuple[str, str | None]:
        return (self.msgid, self.msgctxt)

    @property
    def is_fuzzy(self) -> bool:
        return "fuzzy" in self.flags

    @property
    def is_translated(self) -> bool:
        if self.msgid_plural is not None:
            return bool(self.msgstr_plural.get(0)) and not self.is_fuzzy
        return bool(self.msgstr) and not self.is_fuzzy


@dataclass
class PoCatalog:
    """Represents a parsed PO or POT file."""

    header_lines: list[str] = field(default_factory=lambda: list(DEFAULT_HEADER_LINES))
    entries: list[PoEntry] = field(default_factory=list)
    duplicates: list[tuple[str, str | None]] = field(default_factory=list)

    def by_key(self) -> dict[tuple[str, str | None], PoEntry]:
        mapping: dict[tuple[str, str | None], PoEntry] = {}
        for entry in self.entries:
            mapping[entry.key] = entry
        return mapping


def _unquote_po_string(raw: str) -> str:
    raw = raw.strip()
    if not (raw.startswith('"') and raw.endswith('"')):
        raise ValueError(f"Invalid PO quoted string: {raw!r}")
    return ast.literal_eval(raw)


def _escape_po_string(text: str) -> list[str]:
    """Encode a Python string into PO string line(s), preserving multiline readability."""
    escaped = (
        text.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\t", "\\t")
        .replace("\r", "\\r")
    )
    if "\n" not in escaped:
        return [f'"{escaped}"']

    parts = escaped.split("\n")
    lines = ['""']
    for idx, part in enumerate(parts):
        if idx < len(parts) - 1:
            lines.append(f'"{part}\\n"')
        elif part:
            lines.append(f'"{part}"')
    return lines


def parse_po_file(path: Path) -> PoCatalog:
    """Parse a Gettext `.po` or `.pot` file into a `PoCatalog`."""
    content = path.read_text(encoding="utf-8")
    raw_blocks = re.split(r"\r?\n\r?\n+", content.strip()) if content.strip() else []

    header_lines: list[str] = list(DEFAULT_HEADER_LINES)
    entries: list[PoEntry] = []
    seen_keys: set[tuple[str, str | None]] = set()
    duplicates: list[tuple[str, str | None]] = []

    for block in raw_blocks:
        lines = block.splitlines()
        if all(not line.strip() or line.lstrip().startswith("#~") for line in lines):
            continue

        flags: list[str] = []
        refs: list[str] = []
        comments: list[str] = []
        msgctxt_parts: list[str] = []
        msgid_parts: list[str] = []
        msgid_plural_parts: list[str] = []
        msgstr_parts: list[str] = []
        msgstr_plural_parts: dict[int, list[str]] = {}
        has_msgctxt = False
        has_msgid_plural = False
        mode: tuple[str, int | None] | None = None

        for line in lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#~"):
                continue
            if stripped.startswith("#,"):
                flags.extend(f.strip() for f in stripped[2:].split(",") if f.strip())
            elif stripped.startswith("#:"):
                refs.extend(stripped[2:].strip().split())
            elif stripped.startswith("#."):
                comments.append(stripped[2:].strip())
            elif stripped.startswith("#"):
                continue
            elif stripped.startswith("msgctxt "):
                has_msgctxt = True
                mode = ("ctx", None)
                msgctxt_parts.append(_unquote_po_string(stripped[8:]))
            elif stripped.startswith("msgid_plural "):
                has_msgid_plural = True
                mode = ("id_plural", None)
                msgid_plural_parts.append(_unquote_po_string(stripped[13:]))
            elif stripped.startswith("msgid "):
                mode = ("id", None)
                msgid_parts.append(_unquote_po_string(stripped[6:]))
            elif stripped.startswith("msgstr["):
                bracket_end = stripped.index("]")
                plural_idx = int(stripped[7:bracket_end])
                mode = ("str_plural", plural_idx)
                msgstr_plural_parts.setdefault(plural_idx, []).append(
                    _unquote_po_string(stripped[bracket_end + 1 :])
                )
            elif stripped.startswith("msgstr "):
                mode = ("str", None)
                msgstr_parts.append(_unquote_po_string(stripped[7:]))
            elif stripped.startswith('"') and mode is not None:
                val = _unquote_po_string(stripped)
                kind, idx = mode
                if kind == "ctx":
                    msgctxt_parts.append(val)
                elif kind == "id":
                    msgid_parts.append(val)
                elif kind == "id_plural":
                    msgid_plural_parts.append(val)
                elif kind == "str":
                    msgstr_parts.append(val)
                elif kind == "str_plural" and idx is not None:
                    msgstr_plural_parts.setdefault(idx, []).append(val)
            else:
                raise ValueError(f"Unrecognized PO line in {path}: {line!r}")

        msgid = "".join(msgid_parts)
        msgctxt = "".join(msgctxt_parts) if has_msgctxt else None

        if msgid == "" and msgctxt is None:
            header_lines = [line for line in lines if not line.startswith("#~")]
            continue

        entry = PoEntry(
            msgid=msgid,
            msgstr="".join(msgstr_parts),
            msgctxt=msgctxt,
            msgid_plural="".join(msgid_plural_parts) if has_msgid_plural else None,
            msgstr_plural={k: "".join(v) for k, v in sorted(msgstr_plural_parts.items())},
            flags=flags,
            refs=refs,
            comments=comments,
        )
        if entry.key in seen_keys:
            duplicates.append(entry.key)
        seen_keys.add(entry.key)
        entries.append(entry)

    return PoCatalog(header_lines=header_lines, entries=entries, duplicates=duplicates)


def _format_keyword_lines(keyword: str, text: str) -> list[str]:
    encoded = _escape_po_string(text)
    first = f"{keyword} {encoded[0]}"
    return [first, *encoded[1:]]


def write_po_file(catalog: PoCatalog, path: Path) -> None:
    """Serialize a `PoCatalog` back to a `.po` file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    chunks: list[str] = ["\n".join(catalog.header_lines)]

    for entry in catalog.entries:
        lines: list[str] = []
        for comment in entry.comments:
            lines.append(f"#. {comment}")
        for ref in entry.refs:
            lines.append(f"#: {ref}")
        if entry.flags:
            lines.append(f"#, {', '.join(entry.flags)}")
        if entry.msgctxt is not None:
            lines.extend(_format_keyword_lines("msgctxt", entry.msgctxt))
        lines.extend(_format_keyword_lines("msgid", entry.msgid))
        if entry.msgid_plural is not None:
            lines.extend(_format_keyword_lines("msgid_plural", entry.msgid_plural))
            if entry.msgstr_plural:
                for idx, val in sorted(entry.msgstr_plural.items()):
                    lines.extend(_format_keyword_lines(f"msgstr[{idx}]", val))
            else:
                lines.extend(_format_keyword_lines("msgstr[0]", ""))
        else:
            lines.extend(_format_keyword_lines("msgstr", entry.msgstr))
        chunks.append("\n".join(lines))

    path.write_text("\n\n".join(chunks) + "\n", encoding="utf-8")


def extract_brace_placeholders(text: str) -> set[str] | None:
    """Extract Python `.format()` placeholder root names; returns None if brace syntax is invalid."""
    try:
        fields = [field for _, field, _, _ in Formatter().parse(text) if field is not None]
    except ValueError:
        return None

    result: set[str] = set()
    auto_idx = 0
    for field_name in fields:
        root = re.split(r"[.\[]", field_name, maxsplit=1)[0]
        if root == "":
            result.add(str(auto_idx))
            auto_idx += 1
        elif root.isdigit() or root.isidentifier():
            result.add(root)
    return result


def extract_printf_placeholders(text: str) -> Counter[str]:
    """Extract printf-style placeholders such as `%s`, `%(name)s`, `%.2f`."""
    return Counter(PRINTF_PLACEHOLDER_RE.findall(text))


def check_placeholder_parity(source: str, target: str) -> list[str]:
    """Return human-readable error strings if placeholders differ between source and target."""
    errors: list[str] = []

    src_braces = extract_brace_placeholders(source)
    tgt_braces = extract_brace_placeholders(target)
    if src_braces is not None:
        if tgt_braces is None:
            errors.append("Invalid Python brace placeholder syntax in translation")
        elif src_braces != tgt_braces:
            errors.append(
                f"Brace placeholder mismatch: expected {sorted(src_braces)}, got {sorted(tgt_braces)}"
            )

    src_printf = extract_printf_placeholders(source)
    tgt_printf = extract_printf_placeholders(target)
    if src_printf != tgt_printf:
        errors.append(
            f"Printf placeholder mismatch: expected {dict(src_printf)}, got {dict(tgt_printf)}"
        )

    return errors


def extract_html_tag_balance(text: str) -> Counter[tuple[str, str]]:
    """Count opening and closing non-void HTML tags in text."""
    counts: Counter[tuple[str, str]] = Counter()
    for is_closing, tag_name, attrs in HTML_TAG_RE.findall(text):
        tag = tag_name.lower()
        if tag in SELF_CLOSING_TAGS or attrs.rstrip().endswith("/"):
            continue
        kind = "close" if is_closing else "open"
        counts[(kind, tag)] += 1
    return counts


def check_html_parity(source: str, target: str) -> list[str]:
    """Return errors if source and target have mismatched HTML tag counts."""
    src_tags = extract_html_tag_balance(source)
    tgt_tags = extract_html_tag_balance(target)
    if src_tags != tgt_tags:
        return [f"HTML tag mismatch: expected {dict(src_tags)}, got {dict(tgt_tags)}"]
    return []


@dataclass(frozen=True)
class GlossaryTerm:
    """Single canonical term mapping."""

    source: str
    target: str
    domain: str
    context: str
    notes: str


def load_glossary(glossary_dir: Path) -> list[GlossaryTerm]:
    """Load all `.csv` glossary files from `glossary_dir`."""
    terms: list[GlossaryTerm] = []
    if not glossary_dir.exists():
        return terms

    for csv_path in sorted(glossary_dir.glob("*.csv")):
        with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            for row in reader:
                source = (row.get("source") or "").strip()
                target = (row.get("target") or "").strip()
                if not source or not target:
                    continue
                terms.append(
                    GlossaryTerm(
                        source=source,
                        target=target,
                        domain=(row.get("domain") or csv_path.stem).strip(),
                        context=(row.get("context") or "").strip(),
                        notes=(row.get("notes") or "").strip(),
                    )
                )
    return terms
