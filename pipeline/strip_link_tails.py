# -*- coding: utf-8 -*-
"""Strips mechanical trailing link-list clauses from entity summaries.

Examples of stripped tails (always at the end of summary_ru, always after a
complete sentence head):

  "X — тип. Ассоциирован со следующими статьями энциклопедии: A, B."
  "X — тип. Входит в понятийный контекст: A, B."
  "X — тип. Связан со статьями: A, B."
  "X — тип. Входит в смысловой контекст энциклопедии: A, B."

The link list itself is not lost: it is derived from links.parquet and shown
separately in the TUI.  The script only removes the trailing clause, never
touches the head punctuation other than whitespace cleanup and an accidental
trailing ".." (ellipsis "..." is kept).

Run (dry-run is the default):
  python pipeline/strip_link_tails.py --dry-run
  python pipeline/strip_link_tails.py --dry-run --min-head 70
  python pipeline/strip_link_tails.py --dry-run --all
  python pipeline/strip_link_tails.py --apply --min-head 70

Dry-run writes data/link_tails_report.json and does not modify entities.parquet.
"""

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent))
from enrich_content import summary_quality  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(__file__).resolve().parent.parent
DATA = BASE / "data"
ENTITIES = DATA / "entities.parquet"
REPORT = DATA / "link_tails_report.json"
BACKUP = DATA / "backups"

DEFAULT_MIN_HEAD = 40
REPORT_THRESHOLDS = (0, 40, 70)
EXAMPLE_COUNT = 30

# Tail templates found in the database.  Order matters only for reporting.
TAIL_PATTERNS = (
    (
        "associated_articles",
        r"Ассоциирован\w*\s+со\s+следующими\s+статьями(?:\s+энциклопедии)?",
    ),
    (
        "conceptual_context",
        r"Входит\s+в\s+понятийный\s+контекст(?:\s+энциклопедии)?",
    ),
    (
        "linked_articles",
        r"Связан\w*\s+со\s+(?:следующими\s+)?статьями(?:\s+энциклопедии)?",
    ),
    (
        "semantic_context",
        r"Входит\s+в\s+смысловой\s+контекст(?:\s+энциклопедии)?",
    ),
)
TAIL_TYPE_ORDER = [name for name, _ in TAIL_PATTERNS]
_MARKER_ALT = "|".join(f"(?P<{name}>{pattern})" for name, pattern in TAIL_PATTERNS)
MARKER_RE = re.compile(_MARKER_ALT, re.I)
# Phrase without colon/requirements: used only to detect phrases our patterns miss.
BROAD_MARKER_RE = re.compile(
    r"Ассоциирован\w*\s+со\s+следующими\s+статьями"
    r"|Входит\s+в\s+(?:понятийный|смысловой)\s+контекст"
    r"|Связан\w*\s+со\s+(?:следующими\s+)?статьями",
    re.I,
)
COLON_RE = re.compile(r"\s*:\s*")
HEAD_END_RE = re.compile(r"[.!?…][»\"”')\]]*$")
TAIL_END_RE = re.compile(r"[.!?…][»\"”')\]]*$")
# A tail should be a list of titles, not prose after the list.  Titles can
# contain ". " (initials, "Убить Билла. Фильм 1") so only flag obvious sentences.
SUSPECT_PROSE_RE = re.compile(
    r"[.!?]\s+(?:также|является|входит|связан\w*|имеет|может|находится"
    r"|родился|расположен\w*|включает|относится|был[аои]?)\b",
    re.I,
)


def marker_type(match):
    for name, _pattern in TAIL_PATTERNS:
        if match.group(name) is not None:
            return name
    return "unknown"


def normalize_head(head):
    """Return (normalized_head, spaces_collapsed, double_dot_fixed)."""
    stripped = head.strip()
    collapsed = re.sub(r"[ \t]{2,}", " ", stripped)
    spaces_collapsed = collapsed != stripped
    double_dot_fixed = False
    if collapsed.endswith("..") and not collapsed.endswith("..."):
        collapsed = collapsed[:-1]
        double_dot_fixed = True
    return collapsed, spaces_collapsed, double_dot_fixed


def analyze_table(df):
    """Find and classify all rows with trailing link-list clauses.

    Also computes summary_quality for every row once (table_quality_before),
    so the report does not have to scan the whole table again.
    """
    checks = Counter()
    records = []
    table_quality_before = Counter()
    for idx, row in enumerate(df.itertuples(index=False)):
        text = str(row.summary_ru or "")
        q_before = summary_quality(row.name, row.category, text)
        table_quality_before[q_before] += 1
        low = text.lower()
        # Fast pre-filter before the case-insensitive regexes (Cyrillic re.I is slow).
        if not (
            "ассоциирован" in low
            or "входит в " in low
            or "связан со " in low
        ):
            continue
        broad = bool(BROAD_MARKER_RE.search(text))
        matches = list(MARKER_RE.finditer(text))
        if not matches:
            if broad:
                checks["rows_marker_phrase_without_known_template"] += 1
            continue
        if not broad:
            checks["rows_pattern_without_broad_phrase"] += 1
        checks["rows_with_tails"] += 1
        if len(matches) > 1:
            checks["rows_with_multiple_markers"] += 1
            continue
        match = matches[0]
        after_marker = text[match.end():]
        colon = COLON_RE.match(after_marker)
        if not colon:
            checks["rows_marker_without_colon"] += 1
            continue
        checks["rows_marker_with_colon"] += 1
        head_raw = text[: match.start()]
        tail = after_marker[colon.end():]
        tail_stripped = tail.strip()
        if not head_raw.strip():
            checks["rows_empty_head"] += 1
            continue
        if not tail_stripped:
            checks["rows_empty_tail"] += 1
            continue
        if "\n" in tail_stripped or "\r" in tail_stripped:
            checks["rows_tail_with_newline"] += 1
            continue
        if not HEAD_END_RE.search(head_raw.strip()):
            checks["rows_head_without_sentence_end"] += 1
            continue
        if not TAIL_END_RE.search(tail_stripped):
            checks["rows_tail_without_sentence_end"] += 1
            continue
        if SUSPECT_PROSE_RE.search(tail_stripped):
            checks["rows_tail_with_suspect_prose"] += 1
            continue

        head, spaces_collapsed, double_dot_fixed = normalize_head(head_raw)
        new_text = head
        if not new_text or new_text == text:
            checks["rows_no_change"] += 1
            continue
        checks["rows_strippable"] += 1
        if spaces_collapsed:
            checks["rows_head_spaces_collapsed"] += 1
        if double_dot_fixed:
            checks["rows_head_double_dot_fixed"] += 1
        if head_raw != head_raw.rstrip():
            checks["rows_head_trailing_ws"] += 1
        if head_raw != head_raw.lstrip():
            checks["rows_head_leading_ws"] += 1

        tail_type = marker_type(match)
        q_after = summary_quality(row.name, row.category, new_text)
        records.append(
            {
                "idx": idx,
                "id": int(row.id),
                "name": str(row.name),
                "category": str(row.category),
                "tail_type": tail_type,
                "marker": match.group(0),
                "old": text,
                "new": new_text,
                "tail": tail_stripped,
                "head_len": len(new_text),
                "old_len": len(text),
                "removed_chars": len(text) - len(new_text),
                "spaces_collapsed": spaces_collapsed,
                "double_dot_fixed": double_dot_fixed,
                "q_before": q_before,
                "q_after": q_after,
            }
        )
    return records, checks, table_quality_before


def zstd_l19_size(texts, codec):
    if not texts:
        return 0
    blob = "\x00".join(texts).encode("utf-8")
    return len(codec.compress(blob, asbytes=True))


def threshold_stats(records, min_head, total_rows, table_quality_before, codec):
    selected = [r for r in records if r["head_len"] >= min_head]
    before_q = Counter(r["q_before"] for r in selected)
    after_q = Counter(r["q_after"] for r in selected)
    transitions = Counter(
        f"{r['q_before']}->{r['q_after']}" for r in selected
    )
    new_flags = {}
    for flag in ("tiny", "generic", "tautology", "synthetic", "ok"):
        new_flags[flag] = sum(
            1
            for r in selected
            if r["q_after"] == flag and r["q_before"] != flag
        )
    from_ok = {
        flag: sum(
            1
            for r in selected
            if r["q_before"] == "ok" and r["q_after"] == flag
        )
        for flag in ("tiny", "generic", "tautology", "synthetic")
    }
    table_after = {}
    for q in set(table_quality_before) | set(before_q) | set(after_q):
        table_after[q] = (
            table_quality_before.get(q, 0) - before_q.get(q, 0) + after_q.get(q, 0)
        )
    before_chars = sum(r["old_len"] for r in selected)
    after_chars = sum(r["head_len"] for r in selected)
    before_bytes = sum(len(r["old"].encode("utf-8")) for r in selected)
    after_bytes = sum(len(r["new"].encode("utf-8")) for r in selected)
    old_compressed = zstd_l19_size([r["old"] for r in selected], codec)
    new_compressed = zstd_l19_size([r["new"] for r in selected], codec)
    return {
        "min_head": min_head,
        "eligible_rows": len(selected),
        "share_of_tail_rows": round(len(selected) / len(records), 4) if records else 0.0,
        "share_of_all_rows": round(len(selected) / total_rows, 4) if total_rows else 0.0,
        "head_len_min": min((r["head_len"] for r in selected), default=0),
        "head_len_max": max((r["head_len"] for r in selected), default=0),
        "head_len_avg": round(
            sum(r["head_len"] for r in selected) / len(selected), 1
        )
        if selected
        else 0.0,
        "text_chars_before": before_chars,
        "text_chars_after": after_chars,
        "text_chars_saved": before_chars - after_chars,
        "text_bytes_before": before_bytes,
        "text_bytes_after": after_bytes,
        "text_bytes_saved": before_bytes - after_bytes,
        "text_bytes_saved_share_of_affected": round(
            (before_bytes - after_bytes) / before_bytes, 4
        )
        if before_bytes
        else 0.0,
        "estimated_parquet_saved_bytes": old_compressed - new_compressed,
        "estimate_method": "zstd level 9 on concatenated eligible summaries (parquet is written at level 19)",
        "quality_before": dict(sorted(before_q.items())),
        "quality_after": dict(sorted(after_q.items())),
        "quality_transitions": dict(sorted(transitions.items())),
        "new_quality_flags": new_flags,
        "from_ok_to": from_ok,
        "quality_all_rows_after": dict(sorted(table_after.items())),
    }


def spread_pick(items, count):
    if count <= 0 or not items:
        return []
    if count >= len(items):
        return list(items)
    if count == 1:
        return [items[len(items) // 2]]
    indices = sorted(
        {round(i * (len(items) - 1) / (count - 1)) for i in range(count)}
    )
    return [items[i] for i in indices]


def is_clean_example(record):
    """Prefer complete, non-tautological examples for the report."""
    if record["q_after"] in {"tiny", "tautology", "empty", "synthetic"}:
        return False
    text = record["new"].strip()
    if not TAIL_END_RE.search(text):
        return False
    # Avoid showing heads that look truncated ("... и п.", "... первого се.").
    if re.search(r"\b[а-яёa-z]{1,2}\.$", text):
        return False
    low = text.lower().rstrip(".")
    name = record["name"].strip().lower()
    category = record["category"].strip().lower()
    if low in {name, category, f"{name} — {name}", f"{category} — {category}"}:
        return False
    return True


def pick_examples(records, min_head, count=EXAMPLE_COUNT):
    selected = [r for r in records if r["head_len"] >= min_head]
    if not selected:
        return []
    clean = [r for r in selected if is_clean_example(r)]
    # Use clean examples; fall back to all only if there are too few of them.
    pool = clean if len(clean) >= count else selected
    by_type = {
        t: sorted(
            (r for r in pool if r["tail_type"] == t),
            key=lambda r: (r["head_len"], r["id"]),
        )
        for t in TAIL_TYPE_ORDER
    }
    counts = {t: len(by_type[t]) for t in TAIL_TYPE_ORDER}
    total = sum(counts.values())
    quotas = {t: (1 if counts[t] else 0) for t in TAIL_TYPE_ORDER}
    remaining = count - sum(quotas.values())
    if remaining > 0:
        raw = {t: remaining * counts[t] / total for t in TAIL_TYPE_ORDER}
        for t in TAIL_TYPE_ORDER:
            quotas[t] += int(raw[t])
        left = count - sum(quotas.values())
        order = sorted(
            TAIL_TYPE_ORDER,
            key=lambda t: (raw[t] - int(raw[t]), counts[t]),
            reverse=True,
        )
        for t in order[:left]:
            quotas[t] += 1
    chosen = []
    for t in TAIL_TYPE_ORDER:
        full = by_type[t]
        ok_only = [r for r in full if r["q_after"] == "ok"]
        pool_t = ok_only if len(ok_only) >= quotas[t] else full
        chosen.extend(spread_pick(pool_t, quotas[t]))
    chosen_ids = {r["id"] for r in chosen}

    # Make sure at least one example demonstrates the ".." -> "." cleanup.
    normalized = [r for r in pool if r["double_dot_fixed"] and is_clean_example(r)]
    if normalized and not any(r["double_dot_fixed"] for r in chosen):
        replacement = min(normalized, key=lambda r: (r["head_len"], r["id"]))
        if len(chosen) >= count:
            # Drop one example from the most represented type.
            majority = max(
                TAIL_TYPE_ORDER,
                key=lambda t: sum(1 for r in chosen if r["tail_type"] == t),
            )
            for i in range(len(chosen) - 1, -1, -1):
                if chosen[i]["tail_type"] == majority:
                    chosen.pop(i)
                    break
        if replacement["id"] not in chosen_ids:
            chosen.append(replacement)
    chosen.sort(
        key=lambda r: (TAIL_TYPE_ORDER.index(r["tail_type"]), r["head_len"], r["id"])
    )
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "category": r["category"],
            "tail_type": r["tail_type"],
            "marker": r["marker"],
            "head_len": r["head_len"],
            "before_len": r["old_len"],
            "after_len": r["head_len"],
            "removed_chars": r["removed_chars"],
            "normalized_double_dot": r["double_dot_fixed"],
            "quality_before": r["q_before"],
            "quality_after": r["q_after"],
            "before": r["old"],
            "after": r["new"],
        }
        for r in chosen[:count]
    ]


def head_bucket(length):
    if length < 25:
        return "<25"
    if length < 40:
        return "25-39"
    if length < 70:
        return "40-69"
    if length < 120:
        return "70-119"
    return "120+"


def build_report(
    df,
    records,
    checks,
    min_head,
    mode,
    codec,
    source_size,
    source_mtime,
    source_sha256,
    table_q_before,
    total_summary_bytes,
):
    total_rows = len(df)

    tail_types = Counter(r["tail_type"] for r in records)
    markers = {}
    marker_stats = {}
    for r in records:
        marker_stats.setdefault(r["tail_type"], Counter())[r["marker"]] += 1

    tail_type_details = {}
    for t in TAIL_TYPE_ORDER:
        rows = [r for r in records if r["tail_type"] == t]
        if not rows:
            continue
        len_counter = Counter(head_bucket(r["head_len"]) for r in rows)
        tail_type_details[t] = {
            "count": len(rows),
            "share_of_tail_rows": round(len(rows) / len(records), 4),
            "markers": dict(marker_stats.get(t, {})),
            "head_len_min": min(r["head_len"] for r in rows),
            "head_len_avg": round(sum(r["head_len"] for r in rows) / len(rows), 1),
            "head_len_max": max(r["head_len"] for r in rows),
            "head_len_buckets": {
                b: len_counter.get(b, 0)
                for b in ("<25", "25-39", "40-69", "70-119", "120+")
            },
            "eligible_by_threshold": {
                str(th): sum(1 for r in rows if r["head_len"] >= th)
                for th in sorted(set(REPORT_THRESHOLDS) | {min_head})
            },
        }
    markers = {t: dict(marker_stats[t]) for t in marker_stats}

    thresholds = {}
    for th in sorted(set(REPORT_THRESHOLDS) | {min_head}):
        thresholds[str(th)] = threshold_stats(
            records, th, total_rows, table_q_before, codec
        )

    buckets = Counter(head_bucket(r["head_len"]) for r in records)
    total_with_tails = len(records)
    total_with_tails_any = checks.get("rows_with_tails", 0)
    selected = thresholds[str(min_head)]

    report = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "mode": mode,
        "source": str(ENTITIES.relative_to(BASE)).replace("\\", "/"),
        "report_path": str(REPORT.relative_to(BASE)).replace("\\", "/"),
        "source_file_size_bytes": source_size,
        "source_mtime": source_mtime,
        "source_sha256": source_sha256,
        "entities_total": total_rows,
        "summary_total_bytes": total_summary_bytes,
        "quality_all_rows_before": dict(sorted(table_q_before.items())),
        "entities_with_tails": total_with_tails_any,
        "rows_with_suspect_or_unmatched_tails": total_with_tails_any - total_with_tails,
        "share_of_entities_with_tails": round(total_with_tails_any / total_rows, 4),
        "default_min_head": DEFAULT_MIN_HEAD,
        "selected_min_head": min_head,
        "tail_types": {t: tail_types.get(t, 0) for t in TAIL_TYPE_ORDER},
        "tail_type_details": tail_type_details,
        "markers": markers,
        "position_checks": {
            "rows_with_multiple_markers": checks.get("rows_with_multiple_markers", 0),
            "rows_marker_without_colon": checks.get("rows_marker_without_colon", 0),
            "rows_empty_head": checks.get("rows_empty_head", 0),
            "rows_empty_tail": checks.get("rows_empty_tail", 0),
            "rows_head_without_sentence_end": checks.get(
                "rows_head_without_sentence_end", 0
            ),
            "rows_tail_without_sentence_end": checks.get(
                "rows_tail_without_sentence_end", 0
            ),
            "rows_tail_with_newline": checks.get("rows_tail_with_newline", 0),
            "rows_tail_with_suspect_prose": checks.get(
                "rows_tail_with_suspect_prose", 0
            ),
            "rows_marker_phrase_without_known_template": checks.get(
                "rows_marker_phrase_without_known_template", 0
            ),
            "rows_pattern_without_broad_phrase": checks.get(
                "rows_pattern_without_broad_phrase", 0
            ),
            "rows_no_change": checks.get("rows_no_change", 0),
            "all_tails_are_terminal": checks.get("rows_tail_with_suspect_prose", 0) == 0
            and checks.get("rows_tail_without_sentence_end", 0) == 0
            and checks.get("rows_tail_with_newline", 0) == 0,
        },
        "normalization": {
            "rules": [
                "strip whitespace around the cut point",
                "collapse runs of 2+ spaces/tabs inside head",
                'trailing exactly ".." (not ellipsis "...") -> "."',
            ],
            "head_trailing_2_dots_fixed": checks.get(
                "rows_head_double_dot_fixed", 0
            ),
            "head_internal_spaces_fixed": checks.get(
                "rows_head_spaces_collapsed", 0
            ),
            "head_trailing_whitespace_trimmed": checks.get(
                "rows_head_trailing_ws", 0
            ),
            "head_leading_whitespace_trimmed": checks.get(
                "rows_head_leading_ws", 0
            ),
            "head_trailing_2_dots_fixed_in_selected": sum(
                1
                for r in records
                if r["head_len"] >= min_head and r["double_dot_fixed"]
            ),
        },
        "head_length_buckets": {
            b: buckets.get(b, 0)
            for b in ("<25", "25-39", "40-69", "70-119", "120+")
        },
        "thresholds": thresholds,
        "selected": {
            "min_head": min_head,
            "eligible_rows": selected["eligible_rows"],
            "text_bytes_saved": selected["text_bytes_saved"],
            "estimated_parquet_saved_bytes": selected[
                "estimated_parquet_saved_bytes"
            ],
            "new_quality_flags": selected["new_quality_flags"],
            "from_ok_to": selected["from_ok_to"],
        },
        "examples": pick_examples(records, min_head, EXAMPLE_COUNT),
        "examples_note": (
            f"{EXAMPLE_COUNT} examples selected at min_head={min_head}; "
            "spread across tail types and head lengths; one normalization "
            "case included when available."
        ),
        "apply": None,
    }
    return report


def print_summary(report):
    print(
        f"Записей в entities.parquet: {report['entities_total']:,}; "
        f"с хвостами-списками: {report['entities_with_tails']:,} "
        f"({report['share_of_entities_with_tails']:.1%})"
    )
    print("\nТипы хвостов:")
    for t, d in report["tail_type_details"].items():
        markers = "; ".join(
            f"{m} — {n:,}" for m, n in sorted(d["markers"].items(), key=lambda x: -x[1])
        )
        print(f"  {t:20s} {d['count']:7,}  {d['share_of_tail_rows']:5.1%}  [{markers}]")
    pc = report["position_checks"]
    print(
        "\nПроверки формы: "
        f"несколько маркеров={pc['rows_with_multiple_markers']}, "
        f"без двоеточия={pc['rows_marker_without_colon']}, "
        f"пустая голова={pc['rows_empty_head']}, "
        f"пустой хвост={pc['rows_empty_tail']}, "
        f"голова без конца предложения={pc['rows_head_without_sentence_end']}, "
        f"хвост без конца предложения={pc['rows_tail_without_sentence_end']}, "
        f"переносы={pc['rows_tail_with_newline']}, "
        f"подозрение на прозу в хвосте={pc['rows_tail_with_suspect_prose']}, "
        f"фраза без известного шаблона={pc['rows_marker_phrase_without_known_template']}"
    )
    print(
        "Нормализация: "
        f"двойные точки -> одна: {report['normalization']['head_trailing_2_dots_fixed']}, "
        f"пробелы схлопнуты: {report['normalization']['head_internal_spaces_fixed']}"
    )
    print("\nПорог | Записей | Доля хвостов | ok→ok | →generic | →tiny | →tautology | Δтекста, МБ | Δparquet, МБ (оценка)")
    for key, th in report["thresholds"].items():
        tr = th["quality_transitions"]
        ok_ok = tr.get("ok->ok", 0)
        new = th["new_quality_flags"]
        print(
            f"{key:>5s} | {th['eligible_rows']:7,} | {th['share_of_tail_rows']:11.1%} | "
            f"{ok_ok:6,} | {new['generic']:8,} | {new['tiny']:5,} | "
            f"{new['tautology']:10,} | {th['text_bytes_saved']/1048576:10.2f} | "
            f"{th['estimated_parquet_saved_bytes']/1048576:14.2f}"
        )
    print(
        f"\nВыбранный порог: min_head={report['selected_min_head']} "
        f"(eligible {report['selected']['eligible_rows']:,})"
    )
    print(
        "  quality after (все строки): "
        + ", ".join(
            f"{k}={v:,}"
            for k, v in report["thresholds"][str(report["selected_min_head"])][
                "quality_all_rows_after"
            ].items()
        )
    )
    print(
        "  новые флаги качества среди очищенных: "
        + ", ".join(f"{k}={v:,}" for k, v in report["selected"]["new_quality_flags"].items())
    )
    print(
        "  из ok стали: "
        + ", ".join(f"{k}={v:,}" for k, v in report["selected"]["from_ok_to"].items())
    )


def print_examples(examples, limit):
    if limit <= 0:
        return
    print(f"\nПримеры ({min(limit, len(examples))} из {len(examples)} в отчёте):")
    for ex in examples[:limit]:
        flags = []
        if ex["normalized_double_dot"]:
            flags.append("..->.")
        suffix = f" [{', '.join(flags)}]" if flags else ""
        print(
            f"\n#{ex['id']} {ex['name']} "
            f"[{ex['tail_type']}; head={ex['head_len']}; "
            f"{ex['quality_before']}→{ex['quality_after']}]{suffix}"
        )
        print(f"  было:  {ex['before']}")
        print(f"  стало: {ex['after']}")


def apply_changes(df, records, min_head, report, expected_sha256):
    changes = [r for r in records if r["head_len"] >= min_head and r["old"] != r["new"]]
    started = time.time()
    before_size = ENTITIES.stat().st_size
    if not changes:
        print("\n--apply: изменений нет, файл не тронут.")
        report["apply"] = {
            "changed": 0,
            "verified": True,
            "backup": None,
            "file_size_before": before_size,
            "file_size_after": before_size,
            "file_size_saved": 0,
        }
        return report

    if hashlib.sha256(ENTITIES.read_bytes()).hexdigest() != expected_sha256:
        raise SystemExit(
            "entities.parquet изменился после чтения; повторите запуск"
        )
    BACKUP.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = BACKUP / f"entities-linktails-{stamp}.parquet"
    shutil.copy2(ENTITIES, backup_path)
    print(f"\nБэкап: {backup_path}")

    updated = df.copy()
    changed_ids = set()
    for r in changes:
        if r["id"] in changed_ids:
            raise SystemExit(f"дублирующийся id в изменениях: {r['id']}")
        changed_ids.add(r["id"])
        updated.at[r["idx"], "summary_ru"] = r["new"]

    ordered = updated.sort_values(["category", "id"], kind="stable").reset_index(drop=True)
    temp = ENTITIES.with_suffix(".parquet.tmp")
    try:
        pq.write_table(
            pa.Table.from_pandas(ordered, preserve_index=False),
            temp,
            compression="zstd",
            compression_level=19,
            data_page_size=16 * 1024 * 1024,
        )
        check = pd.read_parquet(temp)
        if list(check.columns) != list(df.columns):
            raise SystemExit("проверка после записи: изменился набор колонок")
        if len(check) != len(ordered):
            raise SystemExit("проверка после записи: изменилось число строк")
        if not check.equals(ordered):
            raise SystemExit("проверка после записи: содержимое не совпало с ожидаемым")

        old_by_id = df.set_index("id")
        check_by_id = check.set_index("id")
        if set(old_by_id.index) != set(check_by_id.index):
            raise SystemExit("проверка после записи: изменился набор id")
        check_by_id = check_by_id.reindex(old_by_id.index)
        for col in ("name", "category"):
            if not old_by_id[col].equals(check_by_id[col]):
                raise SystemExit(f"проверка после записи: изменилась колонка {col}")
        diff_mask = old_by_id["summary_ru"] != check_by_id["summary_ru"]
        actual_changed_ids = set(old_by_id.index[diff_mask])
        if actual_changed_ids != changed_ids:
            extra = sorted(actual_changed_ids - changed_ids)[:5]
            missing = sorted(changed_ids - actual_changed_ids)[:5]
            raise SystemExit(
                "проверка после записи: набор изменённых строк не совпал "
                f"(лишние={extra}, пропущенные={missing})"
            )
        summary_by_id = check_by_id["summary_ru"]
        for r in changes:
            if summary_by_id.at[r["id"]] != r["new"]:
                raise SystemExit(
                    f"проверка после записи: #{r['id']} имеет неожиданное описание"
                )
        if hashlib.sha256(ENTITIES.read_bytes()).hexdigest() != expected_sha256:
            raise SystemExit(
                "entities.parquet изменился во время записи; повторите запуск"
            )
        os.replace(temp, ENTITIES)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise

    after_size = ENTITIES.stat().st_size
    elapsed = time.time() - started
    report["apply"] = {
        "changed": len(changes),
        "verified": True,
        "backup": str(backup_path.relative_to(BASE)).replace("\\", "/"),
        "file_size_before": before_size,
        "file_size_after": after_size,
        "file_size_saved": before_size - after_size,
        "elapsed_sec": round(elapsed, 2),
        "written_with": {
            "compression": "zstd",
            "compression_level": 19,
            "data_page_size": 16 * 1024 * 1024,
            "sort": ["category", "id"],
        },
    }
    print(
        f"Записано: изменено строк {len(changes):,}; "
        f"размер {before_size/1048576:.2f} -> {after_size/1048576:.2f} МБ "
        f"(экономия {(before_size-after_size)/1048576:.2f} МБ), "
        f"{elapsed:.1f} c; проверка чтением пройдена."
    )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="только отчёт data/link_tails_report.json (режим по умолчанию)",
    )
    mode_group.add_argument(
        "--apply",
        action="store_true",
        help="забэкапить и перезаписать data/entities.parquet",
    )
    parser.add_argument(
        "--min-head",
        type=int,
        default=None,
        help=f"минимальная длина головы после очистки (по умолчанию {DEFAULT_MIN_HEAD})",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="без порога: очищать все хвосты (эквивалент --min-head 0)",
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=12,
        help="сколько примеров печатать в консоль (в отчёте всегда 30)",
    )
    parser.add_argument(
        "--report",
        default=str(REPORT),
        help="путь к JSON-отчёту",
    )
    args = parser.parse_args()

    if args.all and args.min_head is not None:
        parser.error("--all и --min-head нельзя указывать одновременно")
    if args.all:
        min_head = 0
    elif args.min_head is None:
        min_head = DEFAULT_MIN_HEAD
    else:
        min_head = args.min_head
    if min_head < 0:
        parser.error("--min-head должен быть >= 0")
    mode = "apply" if args.apply else "dry-run"

    started = time.time()
    # Read one immutable snapshot so sha256/size always describe exactly the rows
    # that were analyzed (other jobs may rewrite entities.parquet concurrently).
    raw = ENTITIES.read_bytes()
    source_size = len(raw)
    source_mtime = datetime.fromtimestamp(ENTITIES.stat().st_mtime).isoformat(
        timespec="seconds"
    )
    source_sha256 = hashlib.sha256(raw).hexdigest()
    df = pd.read_parquet(io.BytesIO(raw))
    records, checks, table_q_before = analyze_table(df)
    summary_total_bytes = sum(
        len(str(t or "").encode("utf-8")) for t in df["summary_ru"].tolist()
    )
    # Fast estimate codec; parquet itself is always written at zstd level 19.
    codec = pa.Codec("zstd", compression_level=9)
    report = build_report(
        df,
        records,
        checks,
        min_head,
        mode,
        codec,
        source_size,
        source_mtime,
        source_sha256,
        table_q_before,
        summary_total_bytes,
    )
    print_summary(report)
    print_examples(report["examples"], args.samples)

    if args.apply:
        report = apply_changes(df, records, min_head, report, source_sha256)
    else:
        print("\nDry-run: data/entities.parquet не изменялся.")

    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        f"\nОтчёт: {report_path} "
        f"(режим {mode}, {time.time()-started:.1f} c)"
    )


if __name__ == "__main__":
    main()
