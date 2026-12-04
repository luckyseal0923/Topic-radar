import os,sys,sqlite3,unittest
from unittest.mock import Mock
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from social_flex_feedback import ensure_schema,create_reference,target_hash
from connector_feedback import poll_gateway_feedback
class PollTests(unittest.TestCase):
 def setUp(self):
  self.c=sqlite3.connect(':memory:');self.c.execute('create table items(id integer primary key,bot_id integer,status text)');self.c.execute("insert into items values(1,1,'pending')");ensure_schema(self.c);self.h=target_hash('route');self.ref,_=create_reference(self.c,1,1,self.h);self.c.commit();self.key='fbk_'+'a'*43
  self.event={'id':'00000000-0000-4000-8000-000000000001','reference':self.ref,'choice':'like','occurredAt':'2026-12-04T00:00:00Z'}
 def tearDown(self):self.c.close()
 def test_ack_only_after_commit_and_deduplicates(self):
  http=Mock();http.get.return_value.status_code=200;http.get.return_value.json.return_value={'events':[self.event]};http.post.return_value.status_code=200;http.post.return_value.json.return_value={'acknowledged':True}
  self.assertEqual(poll_gateway_feedback(self.c,self.key,self.h,http=http)['applied'],1)
  self.assertEqual(self.c.execute('select status from items').fetchone()[0],'approved')
  self.assertEqual(poll_gateway_feedback(self.c,self.key,self.h,http=http)['applied'],0);self.assertEqual(http.post.call_count,2)
 def test_unknown_route_is_never_acknowledged(self):
  http=Mock();http.get.return_value.status_code=200;http.get.return_value.json.return_value={'events':[self.event]}
  result=poll_gateway_feedback(self.c,self.key,target_hash('different'),http=http);self.assertEqual(result['unmatched'],1);http.post.assert_not_called()
 def test_errors_do_not_expose_key(self):
  http=Mock();http.get.side_effect=__import__('requests').Timeout('lbc_credential')
  result=poll_gateway_feedback(self.c,self.key,self.h,http=http);self.assertNotIn('lbc_',str(result))
if __name__=='__main__':unittest.main(verbosity=2)
