# -*- coding: utf-8 -*-
"""Recompiles ANSI art and SVG for every schematic that has vector_dsl."""

import os
import shutil
import sys
import time
from pathlib import Path

import duckdb

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))
from graphics.vector_engine import compile_vector_to_ascii, compile_vector_to_svg  # noqa: E402

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

P = BASE_DIR / "data" / "schematics.parquet"
BACKUP = BASE_DIR / "data" / "backups"


def main():
    con = duckdb.connect()
    rows = con.sql(
        f"SELECT id, title, vector_dsl FROM '{P}' WHERE length(coalesce(vector_dsl,''))>0"
    ).fetchall()
    if not rows:
        print("Нет схем с DSL.")
        return

    BACKUP.mkdir(parents=True, exist_ok=True)
    shutil.copy2(P, BACKUP / f"schematics-recompile-{time.strftime('%Y%m%d-%H%M%S')}.parquet")

    con.execute("CREATE TABLE tmp_s AS SELECT * FROM '" + str(P) + "'")
    updated = 0
    errors = 0
    for sid, title, dsl in rows:
        try:
            art = compile_vector_to_ascii(dsl)
            svg = compile_vector_to_svg(dsl, title=title or "")
            con.execute(
                "UPDATE tmp_s SET ascii_art=?, svg_vector=? WHERE id=?",
                (art, svg, sid),
            )
            updated += 1
        except Exception as exc:  # noqa: BLE001
            errors += 1
            print(f"  ! id={sid}: {exc}")

    temp = str(P) + ".tmp"
    con.execute(f"COPY tmp_s TO '{temp}' (FORMAT PARQUET, COMPRESSION ZSTD)")
    con.close()
    os.replace(temp, P)
    print(f"Перекомпилировано: {updated}; ошибок: {errors}")


if __name__ == "__main__":
    main()
