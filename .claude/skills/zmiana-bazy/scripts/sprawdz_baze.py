#!/usr/bin/env python3
"""Sprawdza, czy baza utworzona starszym kodem przejdzie aktualizację: kolumny, indeksy, unikalność.

    python .claude/skills/zmiana-bazy/scripts/sprawdz_baze.py [commit]     domyślnie origin/main

Stara baza ma po jednym wierszu w każdej tabeli: SQLite odrzuca złą kolumnę (np. NOT NULL bez
wartości domyślnej) dopiero wtedy, gdy tabela nie jest pusta. Commit musi być w historii origin/main.
Pracuje w folderze tymczasowym; danych aplikacji nie dotyka.
"""

import io
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]

# Tylko to dostaje uruchamiany kod - bez tokenów i kluczy z sesji
KEEP_ENV = {"PATH", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "LANG"}

CREATE = """
from datetime import date, datetime
from sqlalchemy import insert, text
from app.database import Base, engine, init_db
init_db()
VALUES = {int: 900001, str: "proba", bool: True, float: 1.0, date: date(2026, 1, 1), datetime: datetime(2026, 1, 1)}
with engine.connect() as db:
    db.execute(text("PRAGMA foreign_keys=OFF"))
    for table in Base.metadata.sorted_tables:
        db.execute(insert(table).values({c.name: VALUES[c.type.python_type] for c in table.columns
                                         if c.primary_key or not c.nullable}))
    db.commit()
"""
COMPARE = """
from sqlalchemy import UniqueConstraint, inspect
from app.database import Base, engine, init_db
init_db()
init_db()
found = inspect(engine)
missing = []
for table in Base.metadata.sorted_tables:
    columns = {c["name"] for c in found.get_columns(table.name)}
    missing += [f"kolumna {table.name}.{c.name}" for c in table.columns if c.name not in columns]
    indexes = {i["name"]: i for i in found.get_indexes(table.name)}
    unique = [set(u["column_names"]) for u in found.get_unique_constraints(table.name)]
    unique += [set(i["column_names"]) for i in indexes.values() if i["unique"]]
    wanted = [{c.name for c in u.columns} for u in table.constraints if isinstance(u, UniqueConstraint)]
    wanted += [{c.name for c in i.columns} for i in table.indexes if i.unique]
    missing += [f"unikalność {table.name}: {', '.join(sorted(w))}" for w in wanted if w not in unique]
    missing += [f"indeks {i.name} ({table.name})" for i in table.indexes if i.name not in indexes]
print("\\n".join("BRAKUJE: " + item for item in missing)
      or "OK: stara baza ma wszystkie kolumny, indeksy i ograniczenia unikalności")
raise SystemExit(1 if missing else 0)
"""


def run(code: str, backend: Path, data: Path) -> int:
    env = {**{k: v for k, v in os.environ.items() if k.upper() in KEEP_ENV}, "DATA_DIR": str(data), "PYTHONUTF8": "1"}
    return subprocess.run([sys.executable, "-c", code], cwd=backend, env=env).returncode


def main() -> int:
    commit = sys.argv[1] if len(sys.argv) > 1 else "origin/main"
    found = subprocess.run(["git", "rev-parse", "--verify", "--end-of-options", commit + "^{commit}"],
                           cwd=REPO, capture_output=True, text=True)
    sha = found.stdout.strip()
    merged = ["git", "merge-base", "--is-ancestor", sha, "origin/main"]
    if found.returncode or subprocess.run(merged, cwd=REPO).returncode:
        print(f"{commit}: nie ma takiego commita w historii origin/main (uruchamiamy tylko scalony kod).")
        return 2
    archive = subprocess.run(["git", "archive", sha, "backend/app"], cwd=REPO, capture_output=True)
    if archive.returncode:
        print(archive.stderr.decode(errors="replace"))
        return 2
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        old, data = Path(tmp) / "stary", Path(tmp) / "dane"
        data.mkdir()
        with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
            tar.extractall(old, filter="data")
        if run(CREATE, old / "backend", data):
            print(f"Nie udało się utworzyć bazy kodem z {commit}.")
            return 2
        code = run(COMPARE, REPO / "backend", data)
        if code:
            print("Aktualizacja zepsułaby istniejącą bazę - popraw models.py albo ADDED_COLUMNS.")
        return code


if __name__ == "__main__":
    sys.exit(main())
