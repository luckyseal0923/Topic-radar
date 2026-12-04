import os,sys,sqlite3,unittest
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from social_flex_feedback import ensure_schema,create_reference,apply_verified_event,target_hash
class FeedbackTests(unittest.TestCase):
 def setUp(self):
  self.c=sqlite3.connect(':memory:');self.c.execute('CREATE TABLE items(id INTEGER PRIMARY KEY,bot_id INTEGER,status TEXT)');self.c.execute("INSERT INTO items VALUES(1,1,'pending')");ensure_schema(self.c);self.h=target_hash('test-route');self.ref,self.key=create_reference(self.c,1,1,self.h)
 def tearDown(self):self.c.close()
 def event(self,id='00000000-0000-4000-8000-000000000001',choice='like',time='2026-12-04T00:00:00Z'):
  return {'id':id,'reference':self.ref,'choice':choice,'occurredAt':time}
 def test_like_dislike_and_duplicate(self):
  e=self.event();self.assertEqual(apply_verified_event(self.c,self.h,e),'applied');self.assertEqual(apply_verified_event(self.c,self.h,e),'duplicate')
  self.assertEqual(self.c.execute('SELECT status FROM items').fetchone()[0],'approved')
  e=self.event('00000000-0000-4000-8000-000000000002','dislike','2026-12-04T00:01:00Z');self.assertEqual(apply_verified_event(self.c,self.h,e),'applied');self.assertEqual(self.c.execute('SELECT status FROM items').fetchone()[0],'rejected')
 def test_wrong_route_or_stale_cannot_change_review(self):
  self.assertEqual(apply_verified_event(self.c,target_hash('different'),self.event()),'unknown')
  self.c.execute("UPDATE items SET status='approved',review_changed_at='2026-12-04T01:00:00+00:00'")
  self.assertEqual(apply_verified_event(self.c,self.h,self.event(choice='dislike')),'stale');self.assertEqual(self.c.execute('SELECT status FROM items').fetchone()[0],'approved')
 def test_retry_reference_is_stable_and_bad_events_are_ignored(self):
  self.assertEqual(create_reference(self.c,1,1,self.h),(self.ref,self.key));self.assertEqual(apply_verified_event(self.c,self.h,self.event(choice='remove')),'invalid')
if __name__=='__main__':unittest.main(verbosity=2)
