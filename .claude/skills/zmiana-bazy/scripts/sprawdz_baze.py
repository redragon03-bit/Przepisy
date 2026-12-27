#!/usr/bin/env python3
"""Sprawdza, czy baza utworzona starszym kodem dostanie po aktualizacji wszystkie kolumny i indeksy.

    python .claude/skills/zmiana-bazy/scripts/sprawdz_baze.py [commit]     domyślnie origin/main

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

CREATE = "from app.database import init_db; init_db()"
COMPARE = """
from sqlalchemy import inspect
from app.database import Base, engine, init_db
init_db()
init_db()
found = inspect(engine)
missing = []
for table in Base.metadata.sorted_tables:
    columns = {c["name"] for c in found.get_columns(table.name)}
    missing += [f"kolumna {table.name}.{c.name}" for c in table.columns if c.name not in columns]
    indexes = {i["name"] for i in found.get_indexes(table.name)}
    missing += [f"indeks {i.name} ({table.name})" for i in table.indexes if i.name not in indexes]
print("\\n".join("BRAKUJE: " + item for item in missing) or "OK: stara baza ma wszystkie kolumny i indeksy")
raise SystemExit(1 if missing else 0)
"""


def run(code: str, backend: Path, data: Path) -> int:
    env = {**os.environ, "DATA_DIR": str(data), "PYTHONUTF8": "1"}
    return subprocess.run([sys.executable, "-c", code], cwd=backend, env=env).returncode


def main() -> int:
    commit = sys.argv[1] if len(sys.argv) > 1 else "origin/main"
    archive = subprocess.run(["git", "archive", commit, "backend/app"], cwd=REPO, capture_output=True)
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
        return run(COMPARE, REPO / "backend", data)


if __name__ == "__main__":
    sys.exit(main())
