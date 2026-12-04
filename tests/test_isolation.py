import os, sys, tempfile, subprocess
os.environ.pop('TOPIC_RADAR_DATABASE_URL', None)
os.environ.pop('TOPIC_RADAR_DATABASE_URL_FILE', None)
from pathlib import Path
from unittest.mock import patch
import datetime
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as t:
 os.environ['SOCIAL_DB_PATH']=str(Path(t)/'new'/'platform.db')
 sys.path.insert(0,str(root))
 import app
 with app.db() as c:
  c.execute("INSERT INTO bots(name,direction,schedule,enabled) VALUES('isolated','AI','09:30',1)")
 with patch.object(app,'run_bot',return_value='done') as run:
  app.scheduler_tick(datetime.datetime(2026,12,3,9,30))
  assert run.call_count==1
 newdb=app.DB
 olddb=str(Path(t)/'old'/'platform.db')
 childenv=os.environ.copy(); childenv['SOCIAL_DB_PATH']=olddb
 code="import app; c=app.db(); print(c.execute('select count(*) from bots').fetchone()[0]); c.close()"
 count=subprocess.check_output([sys.executable,'-c',code],env=childenv,cwd=root,text=True).strip()
 assert count=='0', count
 instance=app.acquire_instance_lock()
 try:
  childenv['SOCIAL_DB_PATH']=newdb
  code="import app,sys\ntry: app.acquire_instance_lock()\nexcept RuntimeError: print('LOCKED'); sys.exit(0)\nprint('UNEXPECTED'); sys.exit(1)"
  result=subprocess.check_output([sys.executable,'-c',code],env=childenv,cwd=root,text=True).strip()
  assert result=='LOCKED',result
 finally: instance.close()
 print('PASS: independent databases, scheduled Bot scoped to new database, duplicate scheduler lock and clean temp cleanup')
