# -*- coding: utf-8 -*-
"""Builds a self-contained mini-wiki.exe with the database embedded.

The resulting binary works without a data/ directory and is copied to the
project root as mini-wiki.exe.

Run:
  python pipeline/build_standalone.py
"""

import shutil
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(__file__).resolve().parent.parent
MANIFEST = BASE / "src-rs" / "Cargo.toml"
BUILT = BASE / "src-rs" / "target" / "release" / "mini-wiki.exe"
TARGET = BASE / "mini-wiki.exe"
PORTABLE = BASE / "mini-wiki-standalone.exe"


def main():
    subprocess.run(
        [
            "cargo",
            "build",
            "--release",
            "--features",
            "embedded",
            "--manifest-path",
            str(MANIFEST),
        ],
        check=True,
    )
    shutil.copy2(BUILT, PORTABLE)
    print(f"Автономный exe: {PORTABLE} ({PORTABLE.stat().st_size / 1048576:.2f} МБ)")
    try:
        shutil.copy2(BUILT, TARGET)
        print(f"Основной exe обновлён: {TARGET} ({TARGET.stat().st_size / 1048576:.2f} МБ)")
    except PermissionError:
        print(
            "mini-wiki.exe сейчас запущен и занят; автономная сборка сохранена "
            "как mini-wiki-standalone.exe."
        )


if __name__ == "__main__":
    main()
