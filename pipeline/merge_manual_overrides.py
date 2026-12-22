# -*- coding: utf-8 -*-
"""Merges additional manual override files into the main list.

Usage:
  python pipeline/merge_manual_overrides.py data/manual_overrides_agent_a.json data/manual_overrides_agent_b.json
  python pipeline/merge_manual_overrides.py --inplace extra.json

Without --inplace the result is written to data/manual_overrides_merged.json
so it can be checked with apply_manual_overrides.py --dry-run first.
"""

import argparse
import json
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
MAIN = BASE / "data" / "manual_overrides.json"
MERGED = BASE / "data" / "manual_overrides_merged.json"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="+")
    parser.add_argument("--inplace", action="store_true")
    parser.add_argument("--output", default=str(MERGED))
    args = parser.parse_args()

    merged = json.loads(MAIN.read_text(encoding="utf-8"))
    seen = {int(item["id"]) for item in merged}
    added = 0
    skipped = []

    for path in args.files:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise SystemExit(f"{path}: ожидался JSON-массив")
        for item in data:
            if "id" not in item or "name" not in item:
                raise SystemExit(f"{path}: запись без id/name: {item!r}")
            eid = int(item["id"])
            if eid in seen:
                skipped.append(eid)
                continue
            if not any(key in item for key in ("category", "summary", "new_name")):
                raise SystemExit(f"{path}: запись #{eid} без изменений")
            merged.append(item)
            seen.add(eid)
            added += 1

    output = MAIN if args.inplace else Path(args.output)
    output.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Было: {len(merged) - added}; добавлено: {added}; пропущено дублей: {len(skipped)}")
    print(f"Записано: {output} ({len(merged)} записей)")
    if skipped:
        print("Дубли id:", ", ".join(map(str, skipped[:30])))


if __name__ == "__main__":
    main()
