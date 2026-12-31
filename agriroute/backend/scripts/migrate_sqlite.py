"""Copy an existing SQLite store into an empty PostgreSQL target. Dry run by default."""
import argparse
import sqlite3
from contextlib import closing

from app import config, db

# Active login tokens, verification codes and temporary audio are deliberately excluded.
TABLES = ("farmers", "sales", "geo", "distances", "market_prices", "preferences", "sms_runs")


def migrate(path, apply=False):
    if not path.is_file():
        raise ValueError("Source file not found")
    if apply and not config.DATABASE_URL:
        raise ValueError("Set DATABASE_URL before importing")
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)) as src:
        src.execute("BEGIN")
        present = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "farmers" not in present:
            raise ValueError("Expected an AgriRoute database")
        counts = {t: src.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                  for t in TABLES if t in present}
        if not apply:
            return counts
        db.init()
        with db.connect() as dst:
            dst.execute("LOCK TABLE "+", ".join(TABLES)+" IN ACCESS EXCLUSIVE MODE")
            if any(dst.execute(f"SELECT 1 FROM {t} LIMIT 1").fetchone() for t in TABLES):
                raise ValueError("Refusing to import over an existing database")
            for t in counts:
                available = {c[1] for c in src.execute(f"PRAGMA table_info({t})")}
                # Only use the known destination schema for SQL identifiers.
                columns = [c[0] for c in dst.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() "
                    "AND table_name=? ORDER BY ordinal_position", (t,))]
                fields = [c if c in available else "'Onion'" if c=="commodity" else "''"
                          for c in columns]
                data = src.execute(f"SELECT {','.join(fields)} FROM {t}")
                with dst.raw.cursor() as cursor:
                    with cursor.copy(f"COPY {t} ({','.join(columns)}) FROM STDIN") as copy:
                        for row in data:
                            copy.write_row(row)
                if t in ("farmers", "sales"):
                    next_id = dst.execute(f"SELECT COALESCE(MAX(id), 0)+1 FROM {t}").fetchone()[0]
                    dst.execute(f"ALTER SEQUENCE {t}_id_seq RESTART WITH {int(next_id)}")
                if dst.execute(f"SELECT count(*) FROM {t}").fetchone()[0] != counts[t]:
                    raise ValueError("Row count mismatch")
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    print("Imported" if args.apply else "Dry run", migrate(config.DB_PATH, args.apply))
