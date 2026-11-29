"""Lokaler Smoke-Test nach der Installation der requirements.txt."""
from __future__ import annotations
import os
import tempfile
from pathlib import Path


def main() -> None:
    temp_dir = tempfile.TemporaryDirectory(prefix="candyquest_test_")
    db_path = Path(temp_dir.name) / "candyquest_test.db"
    os.environ["CANDY_QUEST_DB"] = str(db_path)
    os.environ["CANDY_TRUSTED_HOSTS"] = "localhost,127.0.0.1,[::1]"
    os.environ["CANDY_ADMIN_IPS"] = "127.0.0.1"

    try:
        import flask  # noqa: F401
        import paho.mqtt.publish  # noqa: F401
    except ImportError as exc:
        raise SystemExit(
            "Abhängigkeit fehlt. Virtuelle Umgebung aktivieren und "
            "'python -m pip install -r requirements.txt' ausführen.\n"
            f"Details: {exc}"
        ) from exc

    from app import app, init_db
    from database import connect

    init_db()
    with connect() as con:
        checks = {
            "categories": con.execute("SELECT COUNT(*) FROM categories").fetchone()[0],
            "active_slots": con.execute("SELECT COUNT(*) FROM slots WHERE active=1").fetchone()[0],
            "active_questions": con.execute("SELECT COUNT(*) FROM questions WHERE active=1").fetchone()[0],
            "answers": con.execute("SELECT COUNT(*) FROM answers").fetchone()[0],
            "active_games": con.execute("SELECT COUNT(*) FROM games WHERE active=1").fetchone()[0],
            "integrity": con.execute("PRAGMA integrity_check").fetchone()[0],
            "foreign_keys": con.execute("PRAGMA foreign_key_check").fetchall(),
        }

    expected = {
        "categories": 5,
        "active_slots": 4,
        "active_questions": 20,
        "answers": 80,
        "active_games": 1,
        "integrity": "ok",
        "foreign_keys": [],
    }
    if checks != expected:
        raise SystemExit(f"Datenbanktest fehlgeschlagen. Ist: {checks}; Soll: {expected}")

    client = app.test_client()
    paths = ["/", "/board", "/question/1", "/admin/login"]
    results = {path: client.get(path).status_code for path in paths}
    bad = {path: status for path, status in results.items() if status != 200}
    if bad:
        raise SystemExit(f"HTTP-Smoke-Test fehlgeschlagen: {bad}")

    for image in [
        "logo.png",
        "slot1_haribo.png",
        "slot2_maoam.png",
        "slot3_snickers.png",
        "slot4_kinderriegel.png",
    ]:
        status = client.get(f"/static/images/{image}").status_code
        if status != 200:
            raise SystemExit(f"Statische Datei fehlt: {image} (HTTP {status})")

    print("Candy Quest Smoke-Test erfolgreich.")
    print("Datenbank:", checks)
    print("HTTP:", results)
    temp_dir.cleanup()


if __name__ == "__main__":
    main()
