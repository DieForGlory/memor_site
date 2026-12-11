"""Миграции не должны терять данные: в SQLite batch_alter_table пересоздаёт таблицу,
и при включённых внешних ключах DROP старой таблицы каскадом стирал галереи и связи."""
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
BEFORE_SEO = "5b1f0c2a9d47"  # ревизия до миграции, которая пересоздаёт projects и services


def alembic(db: Path, *args: str) -> None:
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db.as_posix()}"}
    subprocess.run([sys.executable, "-m", "alembic", *args], cwd=BACKEND, env=env, check=True,
                   capture_output=True)


def insert(conn: sqlite3.Connection, table: str, **values) -> int:
    """Вставка с заглушками для обязательных колонок — тест не зависит от точной схемы."""
    for _cid, name, type_, notnull, default, pk in conn.execute(f"PRAGMA table_info({table})"):
        if name in values or pk or not notnull or default is not None:
            continue
        type_ = type_.upper()
        if "INT" in type_ or "BOOL" in type_ or "FLOAT" in type_ or "NUMERIC" in type_:
            values[name] = 0
        elif "JSON" in type_:
            values[name] = "{}"
        elif "DATE" in type_:
            values[name] = "2026-01-01 00:00:00"
        else:
            values[name] = f"{table}-{name}"
    cols = ", ".join(f'"{c}"' for c in values)
    marks = ", ".join("?" for _ in values)
    return conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", list(values.values())).lastrowid


def count(conn: sqlite3.Connection, sql: str) -> int:
    return conn.execute(sql).fetchone()[0]


def test_upgrade_keeps_photos_services_and_slides(tmp_path):
    db = tmp_path / "migrate.db"
    alembic(db, "upgrade", BEFORE_SEO)

    conn = sqlite3.connect(db)
    project = insert(conn, "projects", slug="obj")
    service = insert(conn, "services", slug="svc")
    insert(conn, "project_photos", project_id=project, image="projects/1/a.webp")
    insert(conn, "project_photos", project_id=project, image="projects/1/b.webp")
    conn.execute("INSERT INTO project_services (project_id, service_id) VALUES (?, ?)", (project, service))
    insert(conn, "hero_slides", project_id=project, image="projects/1/a.webp")
    conn.commit()
    conn.close()

    alembic(db, "upgrade", "head")

    conn = sqlite3.connect(db)
    assert count(conn, "SELECT count(*) FROM project_photos") == 2
    assert count(conn, "SELECT count(*) FROM project_services") == 1
    assert count(conn, "SELECT count(project_id) FROM hero_slides") == 1
    assert count(conn, "SELECT count(*) FROM projects WHERE seo_title = '{}'") == 1
    conn.close()
