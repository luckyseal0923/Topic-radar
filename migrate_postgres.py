"""Copy an existing SQLite database into an empty, private topic_radar schema."""
from contextlib import closing
import hashlib
import os
from pathlib import Path
import sqlite3

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parent
TABLES = ('settings', 'bots', 'items', 'runs', 'deliveries', 'review_connector_deliveries',
          'social_flex_cards', 'social_flex_outbox', 'social_flex_events')


def snapshot_statements(source):
    """Return statements for one transaction. The caller must keep these private."""
    yield (ROOT / 'postgres_schema.sql').read_text(encoding='utf-8')
    with closing(sqlite3.connect(Path(source).resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('BEGIN')
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if tables != set(TABLES):
            raise ValueError('來源資料表與預期版本不同，請先核對')
        for table in TABLES:
            rows = db.execute(f'SELECT * FROM {table}')
            names = [col[0] for col in rows.description]
            fields = [sql.Identifier(col).as_string() for col in names]
            digests = []
            for row in rows:
                values = ', '.join(sql.Literal(value).as_string() for value in row)
                yield f'INSERT INTO {table} ({", ".join(fields)}) VALUES ({values});'
                canonical = '|'.join('-' if v is None else str(v).encode().hex() for v in row)
                digests.append(hashlib.sha256(canonical.encode()).hexdigest())
            # Compare every column, including NULLs, using an order-independent digest.
            expected = hashlib.sha256(''.join(sorted(digests)).encode()).hexdigest()
            segments = [f"COALESCE(encode(convert_to({f}::text,'UTF8'),'hex'),'-')" for f in fields]
            value = " || '|' || ".join(segments)
            yield f"""DO $verify$ BEGIN
                IF (SELECT encode(sha256(convert_to(COALESCE(string_agg(h,'' ORDER BY h COLLATE "C"),''),'UTF8')),'hex')
                    FROM (SELECT encode(sha256(convert_to({value},'UTF8')),'hex') AS h FROM {table}) rows)
                    <> '{expected}' THEN RAISE EXCEPTION 'Content mismatch in {table}'; END IF;
                END $verify$;"""
    for table in ('bots', 'items', 'runs'):
        yield f"SELECT setval(pg_get_serial_sequence('topic_radar.{table}','id'), COALESCE(MAX(id),1), MAX(id) IS NOT NULL) FROM {table};"


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    with psycopg.connect(os.environ['TOPIC_RADAR_MIGRATION_URL']) as conn:
        for statement in snapshot_statements(args.source):
            conn.execute(statement)
    print('已驗證並提交 9 張資料表。')
