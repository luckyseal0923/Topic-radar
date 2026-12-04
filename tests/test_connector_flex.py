import os,sys,unittest
from urllib.parse import quote
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from connector_flex import prepare_gateway_card
class GatewayCardTests(unittest.TestCase):
 def test_full_card_and_share_hide_link_in_body(self):
  u='https://example.com/news/'+('a'*200)
  out=prepare_gateway_card({'title':'測試新聞','summary':'真實摘要','basis':'來源節錄','url':u,'published':'2026-12-03T10:00:00Z','tags':['AI開發']},'sn:1:2','event-123')
  self.assertEqual(out['card']['url'],u);self.assertNotIn(u,out['card']['summary']);self.assertIn(u,out['shareText']);self.assertLessEqual(len(quote(out['shareText'],safe="~()*!.'-")),900)
  self.assertEqual([c['id'] for c in out['feedback']['choices']],['like','dislike']);self.assertEqual(out['feedback']['reference'],'sn:1:2')
 def test_limits_and_rejects_insecure_or_bad_references(self):
  out=prepare_gateway_card({'title':'😀'*120,'summary':'😀'*600,'url':'https://example.com'},'valid','event')
  self.assertLessEqual(len(out['card']['title'].encode('utf-16-le'))//2,120);self.assertLessEqual(len(out['card']['summary'].encode('utf-16-le'))//2,600)
  for url in ('http://example.com','https://user:pw@example.com'):
   with self.assertRaises(ValueError):prepare_gateway_card({'title':'x','url':url},'valid','event')
  with self.assertRaises(ValueError):prepare_gateway_card({'title':'x','url':'https://example.com'},'invalid secret','event')
 def test_oversized_share_has_no_share_button_instead_of_broken_link(self):
  out=prepare_gateway_card({'title':'x','url':'https://example.com/'+('a'*950)},'valid','event');self.assertNotIn('shareText',out)
if __name__=='__main__':unittest.main(verbosity=2)
