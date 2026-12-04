"""PostgreSQL storage for Topic Radar. Credentials are provided only to the server."""
import psycopg


class RadarRow(dict):
    def __getitem__(self, key):
        if isinstance(key, int):
            return list(self.values())[key]
        return super().__getitem__(key)


def radar_row(cursor):
    columns = [column.name for column in cursor.description or ()]
    return lambda values: RadarRow(zip(columns, values))


class RadarConnection(psycopg.Connection):
    def execute(self, query, params=None, **kwargs):
        # The application's constant SQL uses DB-API qmark parameters.
        if isinstance(query, str) and params is not None:
            query = query.replace('?', '%s')
        return super().execute(query, params, **kwargs)


def connect(dsn):
    return RadarConnection.connect(dsn, options='-c search_path=topic_radar',
                                   connect_timeout=8, row_factory=radar_row,
                                   application_name='topic-radar')


def scheduler_lock(dsn):
    conn = connect(dsn)
    conn.autocommit = True
    if not conn.execute("SELECT pg_try_advisory_lock(187900126, 1)").fetchone()[0]:
        conn.close()
        raise RuntimeError('此資料庫已有排程器執行中')
    return conn
