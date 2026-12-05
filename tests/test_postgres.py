"""Install pgserver for this optional, real PostgreSQL integration test."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from migrate_postgres import snapshot_statements
from radar_postgres import scheduler_lock

try:
    from pgserver import get_server
except ImportError:
    get_server = None


@unittest.skipUnless(get_server, 'install pgserver for an isolated PostgreSQL instance')
class PostgresIntegration(unittest.TestCase):
    def test_migration_api_and_single_scheduler(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {k: v for k, v in os.environ.items()
                   if not k.startswith(('TOPIC_RADAR_', 'SOCIAL_'))}
            source = Path(tmp) / 'test.db'
            env['SOCIAL_DB_PATH'] = str(source)
            subprocess.run([sys.executable, '-c',
                            "import app; c=app.db(); c.execute(\"INSERT INTO bots(id,name,direction) VALUES(41,'既有','AI')\"); c.commit(); c.close()"],
                           env=env, cwd=ROOT, check=True)
            server = get_server(Path(tmp) / 'pg')
            try:
                dsn = server.get_uri()
                with psycopg.connect(dsn) as conn:
                    conn.execute('CREATE SCHEMA topic_radar')
                    conn.execute('CREATE ROLE topic_radar_app LOGIN')
                    for stmt in snapshot_statements(source):
                        conn.execute(stmt)
                    conn.execute((ROOT / 'postgres_runtime.sql').read_text(encoding='utf-8'))
                env['TOPIC_RADAR_DATABASE_URL'] = psycopg.conninfo.make_conninfo(dsn, user='topic_radar_app')
                code = """import app
client = app.app.test_client()
headers = {'Host':'127.0.0.1:8768', 'Origin':'http://127.0.0.1:8768'}
assert client.get('/api/state',headers=headers).json['bots'][0]['name']=='既有'
assert client.post('/api/bot',headers=headers,json={'name':'新增','direction':'AI'}).json['id']==42
with app.db() as c:
    app.begin_review_write(c)
    stmt = 'INSERT INTO items(bot_id,url) VALUES(?,?) ON CONFLICT(bot_id,url) DO NOTHING RETURNING id'
    assert c.execute(stmt,(42,'test')).fetchone()[0]==1
    assert c.execute(stmt,(42,'test')).fetchone() is None
assert client.post('/api/item/1',headers=headers,json={'status':'approved','summary':'審核'}).status_code==200
assert client.get('/api/state',headers=headers).json['items'][0]['status']=='approved'
with app.db() as c:
    c.execute('INSERT INTO bots(id,name,direction) VALUES(1,?,?)',('測試｜AI 應用與開發','AI'))
note='/api/preferences/1/dialogue/3436f21b-c58e-47c6-a841-602be4a25e9c'
assert client.post(note,headers=headers,json={'scope':'ongoing','text':'操作示範'}).status_code==200
prefs=client.get('/api/state',headers=headers).json['preferences']
assert len(prefs['1']['dialogue']['selected'])==1 and 'dialogue' not in prefs['41']
assert client.post(note,headers=headers,json={'action':'withdraw'}).status_code==200
assert not client.get('/api/state',headers=headers).json['preferences']['1']['dialogue']['selected']
mix={'total':3,'videos':2,'news_mode':'latest','video_mode':'popular'}
assert client.post('/api/bot/1/digest-mix',headers=headers,json=mix).status_code==200
bots=client.get('/api/state',headers=headers).json['bots']
assert bots[0]['digest_mix']==mix and all('digest_mix' not in bot for bot in bots[1:])
assert bots[0]['article_sources']==['openai','vscode','papers']
assert client.post('/api/bot/1/article-sources',headers=headers,json=['papers']).status_code==200
assert client.get('/api/state',headers=headers).json['bots'][0]['article_sources']==['papers']
"""
                subprocess.run([sys.executable, '-c', code], env=env, cwd=ROOT, check=True)
                leader = scheduler_lock(dsn)
                try:
                    with self.assertRaises(RuntimeError):
                        scheduler_lock(dsn)
                finally:
                    leader.close()
                with self.assertRaises(psycopg.errors.DuplicateTable):
                    with psycopg.connect(dsn) as conn:
                        for stmt in snapshot_statements(source):
                            conn.execute(stmt)
            finally:
                server.cleanup()


if __name__ == '__main__':
    unittest.main()
