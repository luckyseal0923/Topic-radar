import os,sys,unittest
from urllib.parse import urlparse,parse_qs
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from flex_news import build_news_flex
class FlexTests(unittest.TestCase):
 def test_card_hides_long_url_and_preserves_share(self):
  source='https://example.com/news/'+('a'*200)
  msg,can_share=build_news_flex({'title':'測試新聞','summary':'重點內容','url':source,'published':'Tue, 03 Nov 2026 08:00:00 GMT','basis':'RSS 簡介','tags':['AI開發']},'opaque:like','opaque:dislike')
  self.assertTrue(can_share);self.assertEqual(msg['type'],'flex');self.assertNotIn(source,str(msg['contents']['body']))
  footer=msg['contents']['footer']['contents'];self.assertEqual(footer[0]['action']['uri'],source)
  share=footer[2]['action']['uri'];self.assertIn(source,parse_qs(urlparse(share).query)['text'][0]);self.assertLessEqual(len(share),1000)
  self.assertEqual(footer[1]['contents'][0]['action']['data'],'opaque:like')
 def test_rejects_unsafe_sources_and_unsupported_postback(self):
  for source in ('javascript:alert(1)','https://user:password@example.com/a','https://example.com/'+('x'*1000)):
   with self.assertRaises(ValueError):build_news_flex({'title':'x','url':source},'x','y')
  with self.assertRaises(ValueError):build_news_flex({'title':'x','url':'https://example.com'},'', 'y')
 def test_long_encoded_share_is_omitted_when_source_alone_exceeds_limit(self):
  source='https://example.com/'+('中文字'*250)
  msg,can_share=build_news_flex({'title':'x','url':source},'like','dislike');self.assertFalse(can_share);self.assertEqual(len(msg['contents']['footer']['contents']),2)
if __name__=='__main__':unittest.main(verbosity=2)
