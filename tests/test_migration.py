import os,sqlite3,tempfile,subprocess,sys
os.environ.pop('TOPIC_RADAR_DATABASE_URL', None)
os.environ.pop('TOPIC_RADAR_DATABASE_URL_FILE', None)
from pathlib import Path
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as t:
 dbpath=Path(t)/'old.db'
 with sqlite3.connect(dbpath) as c:
  c.executescript('''CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT); CREATE TABLE bots(id INTEGER PRIMARY KEY,name TEXT NOT NULL,direction TEXT NOT NULL,exclusions TEXT,sources TEXT,schedule TEXT,enabled INTEGER DEFAULT 0,token TEXT,recipient TEXT,last_day TEXT); CREATE TABLE items(id INTEGER PRIMARY KEY,bot_id INTEGER NOT NULL,url TEXT NOT NULL,title TEXT,published TEXT,basis TEXT,summary TEXT,status TEXT DEFAULT 'pending',UNIQUE(bot_id,url)); CREATE TABLE runs(id INTEGER PRIMARY KEY,bot_id INTEGER,started TEXT,result TEXT,input_tokens INTEGER DEFAULT 0,output_tokens INTEGER DEFAULT 0); INSERT INTO bots(id,name,direction) VALUES(1,'old','AI'); INSERT INTO items(bot_id,url,title,status) VALUES(1,'https://example.test','existing','approved'); INSERT INTO settings(key,value) VALUES('openai_key','test-only');''')
 c.close()
 env=os.environ.copy(); env['SOCIAL_DB_PATH']=str(dbpath)
 code="import app; c=app.db(); b=c.execute('select topic_order from bots where id=1').fetchone(); i=c.execute('select status,tags from items where bot_id=1').fetchone(); k=c.execute(\"select count(*) from settings where key='openai_key'\").fetchone()[0]; assert b[0]=='[]' and i[0]=='approved' and i[1]=='[]' and k==1; c.close(); print('PASS migration')"
 out=subprocess.check_output([sys.executable,'-c',code],cwd=root,env=env,text=True);print(out.strip())
