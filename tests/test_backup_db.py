import sqlite3

from scripts import backup_db


def test_backup_includes_wal_rows(tmp_path, monkeypatch):
    db_path = tmp_path / "flights.db"
    backup_dir = tmp_path / "backups"
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("CREATE TABLE results (id INTEGER PRIMARY KEY, destination TEXT)")
        conn.execute("INSERT INTO results (destination) VALUES ('VIE')")
        conn.commit()

        monkeypatch.setattr(backup_db, "DB_PATH", str(db_path))
        monkeypatch.setattr(backup_db, "BACKUP_DIR", str(backup_dir))
        backup_db.backup()
    finally:
        conn.close()

    backups = list(backup_dir.glob("flights_*.db"))
    assert len(backups) == 1
    check = sqlite3.connect(backups[0])
    try:
        rows = check.execute("SELECT destination FROM results").fetchall()
    finally:
        check.close()
    assert rows == [("VIE",)]
