import os, sys, tempfile, unittest, json, hmac, base64, hashlib, datetime
os.environ.pop('TOPIC_RADAR_DATABASE_URL', None)
os.environ.pop('TOPIC_RADAR_DATABASE_URL_FILE', None)
from unittest.mock import patch
from werkzeug.security import generate_password_hash
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
original=os.getcwd(); tmp=tempfile.TemporaryDirectory(); os.chdir(tmp.name)
os.environ['SOCIAL_DB_PATH']=os.path.join(tmp.name,'test-data','platform.db')
os.environ['SOCIAL_PUBLIC_ORIGIN']='https://social.test'
os.environ['SOCIAL_PASSWORD_HASH']=generate_password_hash('safe-test-password')
import app

class Tests(unittest.TestCase):
 def setUp(self):
  self.client=app.app.test_client(); self.h={'Host':'social.test','X-Forwarded-Proto':'https','Origin':'https://social.test'}
  self.assertEqual(self.client.post('/login',data={'password':'safe-test-password'},headers=self.h).status_code,302)
 def post(self,path,data): return self.client.post(path,json=data,headers=self.h)
 def test_admin_password_rotation(self):
  endpoint='/api/settings/password'
  original='safe-test-password'
  replacement='正好八個字元密碼'
  new={'password':replacement,'confirm':replacement}
  other=self.client.application.test_client()
  self.assertEqual(other.post(endpoint,json=new,headers=self.h).status_code,401)
  other.post('/login',data={'password':original},headers=self.h)
  self.assertEqual(self.post(endpoint,{**new,'confirm':'different'}).status_code,400)
  self.assertEqual(self.post(endpoint,{'password':'七個字元不夠長','confirm':'七個字元不夠長'}).status_code,400)
  self.assertEqual(self.client.post(endpoint,json=new,headers={**self.h,'Origin':'https://invalid.test'}).status_code,403)
  with patch('app.time.time',return_value=app.time.time()+301):
   self.assertEqual(self.post(endpoint,new).status_code,403)
  try:
   self.assertEqual(self.post(endpoint,new).status_code,200)
   self.assertNotEqual(app.get_setting('admin_password_hash'),replacement)
   self.assertEqual(self.client.get('/api/state',headers=self.h).status_code,200)
   self.assertEqual(other.get('/api/state',headers=self.h).status_code,401)
   self.assertEqual(other.post('/login',data={'password':original},headers=self.h).status_code,401)
   res=other.post('/login?settings=1',data={'password':replacement},headers=self.h)
   self.assertEqual(res.location,'/#settings')
  finally:
   with app.db() as c: c.execute("DELETE FROM settings WHERE key='admin_password_hash'")
 def test_mobile_security(self):
  c=app.app.test_client(); h=self.h
  self.assertEqual(c.get('/api/state',headers=h).status_code,401)
  self.assertEqual(c.post('/login',data={'password':'bad'},headers=h).status_code,401)
  self.assertEqual(c.post('/login',data={'password':'safe-test-password'},headers={**h,'Origin':'https://evil.test'}).status_code,403)
  self.assertEqual(c.get('/api/state',headers={'Host':'social.test','X-Forwarded-Proto':'http'}).status_code,403)
  r=c.post('/login',data={'password':'safe-test-password'},headers=h); self.assertEqual(r.status_code,302)
  self.assertIn('Secure',r.headers['Set-Cookie']); self.assertEqual(c.get('/api/state',headers=h).status_code,200)
 def test_line_approved_send_idempotent(self):
  bid=self.post('/api/bot',{'name':'test','direction':'AI','recipient':'Ctarget','review_recipient':'Ureview','token':'token','channel_secret':'secret'}).json['id']
  with app.db() as db:
   iid=db.execute("INSERT INTO items(bot_id,url,title,published,basis,summary,status) VALUES(?,?,?,?,?,?,?)",(bid,'https://example.org/'+str(bid),'title','date','basis','summary','pending')).lastrowid
  event={'type':'postback','source':{'userId':'Ureview'},'postback':{'data':f'send:{iid}'},'replyToken':'reply'}
  def webhook(ev,secret='secret'):
   raw=json.dumps({'events':[ev]}).encode(); sig=base64.b64encode(hmac.new(secret.encode(),raw,hashlib.sha256).digest()).decode()
   return self.client.post(f'/webhook/{bid}',data=raw,headers={'Content-Type':'application/json','X-Line-Signature':sig})
  class R:
   ok=True; status_code=200; headers={}; text=''
  calls=[]
  def request(url,**kw): calls.append((url,kw)); return R()
  with patch.object(app.requests,'post',side_effect=request):
   self.assertEqual(webhook(event,'wrong').status_code,401)
   webhook(event); self.assertFalse(any('/push' in x[0] for x in calls))
   event['postback']['data']=f'approve:{iid}'; webhook(event)
   self.assertEqual(calls[-1][1]['json']['messages'][0]['quickReply']['items'][0]['action']['data'],f'send:{iid}')
   event['postback']['data']=f'send:{iid}'; webhook(event); webhook(event)
   pushes=[x for x in calls if '/push' in x[0]]; self.assertEqual(len(pushes),1); self.assertIn('X-Line-Retry-Key',pushes[0][1]['headers'])
   self.assertEqual(self.post(f'/api/send/{bid}',{}).status_code,400)
 def test_youtube_sources(self):
  def api(endpoint,params):
   if endpoint=='channels': return [{'id':'UC'+'a'*22}]
   return [{'id':'abcdefghijk','snippet':{'title':'Video','description':'Info','publishedAt':'2026-12-03'}}]
  feed=b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Example</title><link href="https://www.youtube.com/watch?v=abcdefghijk"/><id>example</id></entry></feed>'
  with patch.object(app,'youtube_api',side_effect=api),patch.object(app,'fetch',return_value=(feed,'https://youtube.com')):
   self.assertEqual(app.youtube_source('https://youtube.com/@example')[0]['title'],'Example')
   self.assertEqual(app.youtube_source('https://youtube.com/channel/UC'+'a'*22)[0]['title'],'Example')
   self.assertEqual(app.youtube_source('https://youtu.be/abcdefghijk')[0]['title'],'Video')
   self.assertEqual(app.youtube_source('https://youtube.com/watch?v=abcdefghijk')[0]['basis'],'YouTube Data API 標題與影片簡介，未觀看影片')
 def test_scheduler_once(self):
  bid=self.post('/api/bot',{'name':'scheduled','direction':'AI','schedule':'09:30','enabled':True}).json['id']
  now=datetime.datetime(2026,12,3,9,30)
  with patch.object(app,'run_bot',return_value='complete') as run:
   app.scheduler_tick(now); app.scheduler_tick(now)
   self.assertEqual([x.args[0] for x in run.call_args_list].count(bid),1)
 def test_youtube_search_is_real_api_adapter(self):
  fake={'id':{'videoId':'abcdefghijk'},'snippet':{'title':'Video','description':'Description','publishedAt':'2026-12-03'}}
  rss=b'<rss version="2.0"><channel><title>News</title></channel></rss>'
  with patch.object(app,'youtube_api',return_value=[fake]) as api,patch.object(app,'fetch',return_value=(rss,'https://news.google.com')):
   items,errors=app.collect({'direction':'AI','youtube_query':'AI agents','sources':''})
   api.assert_called_once_with('search',{'part':'snippet','type':'video','order':'date','q':'AI agents','maxResults':15})
   self.assertTrue(any(i['url']=='https://www.youtube.com/watch?v=abcdefghijk' for i in items))
 def test_article_excerpt_and_fallback(self):
  text='內容段落具有足夠長度，提供真實公開資訊給使用者辨識其摘要依據。' * 12
  page=('<html><head><title>Article</title><meta property="article:published_time" content="2026-12-03"></head><body><article><p>'+text+'</p></article></body></html>').encode('utf-8')
  title,body,date,basis=app.extract_page(page,'https://example.com')
  self.assertIn('公開文章可取得的內文節錄',basis); self.assertIn('真實公開資訊',body); self.assertEqual(date,'2026-12-03'); self.assertLessEqual(len(body),app.MAX_ARTICLE_CHARS)
  restricted=b'<html><head><meta name="description" content="preview"><script type="application/ld+json">{"isAccessibleForFree":false}</script></head><body><article><p>'+b'x'*500+b'</p></article></body></html>'
  _,body,_,basis=app.extract_page(restricted,'https://example.com'); self.assertEqual(body,'preview'); self.assertIn('未取得內文',basis)
 def test_feedback_scope_and_controls(self):
  b1=self.post('/api/bot',{'name':'feedback-one','direction':'AI tools','exclusions':'投資建議'}).json['id']
  b2=self.post('/api/bot',{'name':'feedback-two','direction':'medical education'}).json['id']
  with app.db() as c:
   for n,status in [('approved-one','approved'),('approved-two','approved'),('single-negative','rejected'),('pending-not-negative','pending')]:
    c.execute('INSERT INTO items(bot_id,url,title,summary,status) VALUES(?,?,?,?,?)',(b1,'https://example.org/'+str(b1)+n,n,'sample',status))
   c.execute('INSERT INTO items(bot_id,url,title,summary,status) VALUES(?,?,?,?,?)',(b2,'https://example.org/isolated'+str(b2),'other-bot','sample','approved'))
   b=dict(c.execute('SELECT * FROM bots WHERE id=?',(b1,)).fetchone())
  ctx=app.preference_context(b)
  self.assertEqual((ctx['approved_count'],ctx['rejected_count'],ctx['count']),(2,1,3))
  self.assertNotIn('pending-not-negative',str(ctx));self.assertNotIn('other-bot',str(ctx))
  class R:
   ok=True;status_code=200
   def json(self):return {'output':[{'content':[{'type':'output_text','text':json.dumps({'query':'AI practical tools','reason':'核准的工具案例'})}]}],'usage':{'input_tokens':25,'output_tokens':10}}
  with patch.object(app.requests,'post',return_value=R()) as post,patch.object(app,'get_setting',return_value='model'):
   q,reason,usage=app.plan_preferences(b,ctx,'testkey')
   self.assertEqual(q,'AI practical tools'); request=post.call_args.kwargs['json']; instructions=request['input'][0]['content']; user=json.loads(request['input'][1]['content'])
   self.assertIn('原始搜尋方向',instructions);self.assertEqual(user['明確排除'],'投資建議'); self.assertEqual(len(user['核准案例']),2);self.assertNotIn('single-negative',str(user))
  self.assertEqual(self.post(f'/api/preferences/{b1}',{'enabled':False,'notes':'保留新題材'}).status_code,200)
  with app.db() as c: disabled=dict(c.execute('SELECT * FROM bots WHERE id=?',(b1,)).fetchone())
  with patch.object(app.requests,'post') as post:
   self.assertEqual(app.plan_preferences(disabled,app.preference_context(disabled),'key'),('','',{}));post.assert_not_called()
  with app.db() as c: other=dict(c.execute('SELECT * FROM bots WHERE id=?',(b2,)).fetchone())
  self.assertFalse(app.preference_context(other)['enough'])
  self.assertEqual(app.plan_preferences(other,app.preference_context(other),'key'),('','',{}))
 def test_preference_search_keeps_original(self):
  seen=[]
  def fetch(url):
   seen.append(url)
   return b'<rss version="2.0"><channel><title>Test</title></channel></rss>',url
  with patch.object(app,'fetch',side_effect=fetch),patch.object(app,'youtube_api',return_value=[]):
   app.collect({'direction':'AI tools','_preference_query':'AI clinical tools','sources':''})
  self.assertTrue(any('q=AI%20tools' in x for x in seen));self.assertTrue(any('q=AI%20clinical%20tools' in x for x in seen))
 def test_tag_counts_and_single_rejection(self):
  bid=self.post('/api/bot',{'name':'tag-feedback','direction':'AI'}).json['id']
  with app.db() as c:
   for idx,status,tags in [(1,'approved',['AI工具','臨床']), (2,'approved',['AI工具']), (3,'rejected',['臨床','投資']), (4,'pending',['投資'])]:
    c.execute('INSERT INTO items(bot_id,url,title,status,tags) VALUES(?,?,?,?,?)',(bid,'https://example.org/tags/'+str(bid)+'/'+str(idx),str(idx),status,json.dumps(tags,ensure_ascii=False)))
   bot=dict(c.execute('SELECT * FROM bots WHERE id=?',(bid,)).fetchone())
  context=app.preference_context(bot);topics={x['tag']:x for x in context['topics']}
  self.assertEqual(topics['AI工具']['signal'],'可能多看')
  self.assertEqual(topics['臨床']['signal'],'訊號不足或混合')
  self.assertEqual((topics['投資']['rejected'],topics['投資']['signal']),(1,'訊號不足或混合'))
  self.assertEqual(context['count'],3)
 def test_tag_backfill_preserves_history_and_manual_edits(self):
  bid=self.post('/api/bot',{'name':'backfill','direction':'AI'}).json['id']
  with app.db() as c:
   first=c.execute("INSERT INTO items(bot_id,url,title,status) VALUES(?,?,?,?)",(bid,'https://example.org/backfill/'+str(bid),'AI應用開發來源標題','approved')).lastrowid
   second=c.execute("INSERT INTO items(bot_id,url,title,status) VALUES(?,?,?,?)",(bid,'https://example.org/pending/'+str(bid),'pending','pending')).lastrowid
  class R:
   ok=True;status_code=200
   def json(self): return {'output':[{'content':[{'type':'output_text','text':json.dumps({'items':[{'id':first,'tags':[{'name':'AI應用','evidence':'AI應用開發'},{'name':'開發','evidence':'AI應用開發'}]},{'id':second,'tags':[{'name':'invalid','evidence':'pending'}]}]},ensure_ascii=False)}]}], 'usage':{'input_tokens':10,'output_tokens':4}}
  get_setting=app.get_setting
  with patch.object(app.requests,'post',return_value=R()) as post,patch.object(app,'get_setting',side_effect=lambda key:'test-key' if key=='openai_key' else get_setting(key)):
   result=self.post(f'/api/preferences/{bid}/backfill',{});self.assertEqual(result.status_code,200);self.assertEqual(result.json['count'],1)
   content=json.loads(post.call_args.kwargs['json']['input'][1]['content']);self.assertEqual(len(content['來源資料']),1);self.assertEqual(content['來源資料'][0]['已保存的來源文字'],'')
  with app.db() as c:
   item=c.execute('SELECT * FROM items WHERE id=?',(first,)).fetchone();self.assertEqual(item['status'],'approved');self.assertEqual(app.read_tags(item['tags']),['AI應用','開發']);self.assertIn('僅保存的來源標題',item['tag_source'])
  self.assertEqual(self.post(f'/api/item/{first}/tags',{'tags':['自行修正']}).status_code,200)
  with patch.object(app.requests,'post') as post:
   result=self.post(f'/api/preferences/{bid}/backfill',{});self.assertEqual(result.json['count'],0);post.assert_not_called()
 def test_all_history_percent_multitag_and_pending(self):
  bid=self.post('/api/bot',{'name':'all-history','direction':'AI'}).json['id']
  with app.db() as c:
   for n in range(25):
    status='approved' if n<20 else 'rejected'
    tags=['共同','多標籤'] if n==0 else ['共同']
    c.execute('INSERT INTO items(bot_id,url,title,status,tags) VALUES(?,?,?,?,?)',(bid,f'https://example.org/history/{bid}/{n}',str(n),status,json.dumps(tags,ensure_ascii=False)))
   c.execute('INSERT INTO items(bot_id,url,title,status,tags) VALUES(?,?,?,?,?)',(bid,f'https://example.org/pending/{bid}','pending','pending',json.dumps(['共同','未知'],ensure_ascii=False)))
   bot=dict(c.execute('SELECT * FROM bots WHERE id=?',(bid,)).fetchone())
  context=app.preference_context(bot);topic={x['tag']:x for x in context['topics']}
  self.assertEqual(context['count'],20);self.assertEqual(context['total_reviewed'],25)
  self.assertEqual((topic['共同']['approved'],topic['共同']['rejected'],topic['共同']['sample_count'],topic['共同']['like_percentage']),(20,5,25,80.0))
  self.assertEqual(topic['多標籤']['sample_count'],1);self.assertIsNone(topic['未知']['like_percentage']);self.assertEqual(topic['未知']['sample_count'],0)
 def test_manual_order_persists_isolated_and_search(self):
  a=self.post('/api/bot',{'name':'order-a','direction':'AI tools'}).json['id']; b=self.post('/api/bot',{'name':'order-b','direction':'AI'}).json['id']
  with app.db() as c:
   for tag in ('教育','工具','研究'):
    c.execute('INSERT INTO items(bot_id,url,title,status,tags) VALUES(?,?,?,?,?)',(a,f'https://example.org/order/{a}/{tag}',tag,'pending',json.dumps([tag],ensure_ascii=False)))
   c.execute('INSERT INTO items(bot_id,url,title,status,tags) VALUES(?,?,?,?,?)',(b,f'https://example.org/order/{b}','其他','pending',json.dumps(['其他'],ensure_ascii=False)))
  self.assertEqual(self.post(f'/api/preferences/{a}/order',{'order':['研究','教育','工具']}).status_code,200)
  state=self.client.get('/api/state',headers=self.h).json;p=state['preferences'][str(a)];self.assertEqual(p['manual_order'],['研究','教育','工具']);self.assertEqual(state['preferences'][str(b)]['manual_order'],[])
  before=[(x['tag'],x['sample_count'],x['like_percentage']) for x in p['topics']]
  self.assertEqual(self.post(f'/api/preferences/{a}/order',{'order':['教育','研究','工具']}).status_code,200)
  state=self.client.get('/api/state',headers=self.h).json;after=state['preferences'][str(a)];self.assertEqual(after['manual_order'][0],'教育');self.assertEqual(sorted(before),sorted((x['tag'],x['sample_count'],x['like_percentage']) for x in after['topics']))
  with app.db() as c: bot=dict(c.execute('SELECT * FROM bots WHERE id=?',(a,)).fetchone())
  self.assertIn('教育',app.manual_search_query(bot,after)); disabled=dict(after,enabled=False);self.assertEqual(app.manual_search_query(bot,disabled),'')
  self.assertEqual(self.post(f'/api/preferences/{a}/order',{'order':['其他']}).status_code,400)
 def test_candidate_order_and_exploration(self):
  stats=app.topic_stats([{'status':'approved','tags':['優先']},{'status':'approved','tags':['優先']},{'status':'rejected','tags':['較少']},{'status':'rejected','tags':['較少']}],['優先','較少'])
  ctx={'enabled':True,'manual_order':['優先','較少'],'topics':stats}
  pool=[{'index':n,'summary':'x','tags':['優先']} for n in range(5)]+[{'index':5,'summary':'x','tags':['未見']},{'index':6,'summary':'x','tags':['較少']}]
  result=app.rank_candidates(pool,[{}]*7,ctx)
  self.assertEqual(len(result),5);self.assertIn(5,[x['index'] for x in result])
  reverse=app.rank_candidates([{'index':0,'summary':'x','tags':['較少']},{'index':1,'summary':'x','tags':['優先']}],[{},{}],ctx)
  self.assertEqual(reverse[0]['index'],1)
  ctx['manual_order']=['較少','優先']; self.assertEqual(app.rank_candidates(reverse,[{},{}],ctx)[0]['index'],0)
  ctx['enabled']=False;self.assertEqual(app.rank_candidates(reverse,[{},{}],ctx),reverse)
 def test_real_run_path_uses_manual_order_without_sending(self):
  bid=self.post('/api/bot',{'name':'run-ranking','direction':'AI','exclusions':'投資建議'}).json['id']
  with app.db() as c:
   for tag in ('教育','工具'):
    c.execute('INSERT INTO items(bot_id,url,title,status,tags) VALUES(?,?,?,?,?)',(bid,'https://example.org/run/'+str(bid)+tag,tag,'pending',json.dumps([tag],ensure_ascii=False)))
  self.assertEqual(self.post(f'/api/preferences/{bid}/order',{'order':['工具','教育']}).status_code,200)
  items=[{'url':'https://example.org/new-edu','title':'education','date':'2026','basis':'來源節錄','text':'education training'},{'url':'https://example.org/new-tools','title':'tools','date':'2026','basis':'來源節錄','text':'工具 development'}]
  class R:
   ok=True;status_code=200
   def json(self): return {'output':[{'content':[{'type':'output_text','text':json.dumps({'items':[{'index':0,'summary':'education','tags':[{'name':'教育','evidence':'education training'}]},{'index':1,'summary':'tools','tags':[{'name':'工具','evidence':'工具 development'}]}]},ensure_ascii=False)}]}],'usage':{'input_tokens':50,'output_tokens':10}}
  def collect(bot): self.assertIn('工具',bot['_manual_query']); return items,[]
  with patch.object(app,'collect',side_effect=collect),patch.object(app,'get_setting',return_value='test'),patch.object(app.requests,'post',return_value=R()) as post:
   result=app.run_bot(bid);self.assertIn('新增 2',result)
   sent=post.call_args.kwargs['json']; data=json.loads(sent['input'][1]['content']);self.assertEqual(data['人工議題順位'],['工具','教育']);self.assertEqual(data['排除'],'投資建議')
  with app.db() as c:
   new=c.execute('SELECT title FROM items WHERE bot_id=? AND url LIKE ? ORDER BY id DESC',(bid,'https://example.org/new-%')).fetchall();self.assertEqual([x['title'] for x in new],['tools','education'])
   run=c.execute('SELECT manual_query FROM runs WHERE bot_id=? ORDER BY id DESC',(bid,)).fetchone();self.assertIn('工具',run['manual_query'])
 def test_laravel_tag_evidence_regression(self):
  title='Laravel跨出PHP生態系，推出針對AI輔助開發設計的Rust與Go全端框架 - iThome'
  source='Laravel跨出PHP生態系，推出針對AI輔助開發設計的Rust與Go全端框架 iThome'
  suggestions=[{'name':'AI教育','evidence':'AI輔助開發'},{'name':'AI代理人','evidence':'AI輔助開發'},{'name':'AI開發','evidence':'AI輔助開發'},{'name':'Rust','evidence':'Rust'},{'name':'AI教育','evidence':'不存在的教育課程'}]
  tags,evidence=app.grounded_tags(suggestions,title,source)
  self.assertEqual(tags,['AI開發','Rust']);self.assertEqual(evidence['AI開發'],'AI輔助開發')
  tags,_=app.grounded_tags([{'name':'AI教育','evidence':'AI教學課程'}],'AI教學課程開放報名','AI教學課程開放報名')
  self.assertEqual(tags,['AI教育'])
  tags,_=app.grounded_tags([{'name':'AI教育','evidence':'AI'}],title,source);self.assertEqual(tags,[])
 def test_unsupported_topic_cannot_affect_final_ranking(self):
  bid=self.post('/api/bot',{'name':'evidence-ranking','direction':'AI'}).json['id']
  with app.db() as c:
   c.execute('INSERT INTO items(bot_id,url,title,status,tags) VALUES(?,?,?,?,?)',(bid,'https://example.org/tags/'+str(bid),'seed','pending',json.dumps(['AI教育','AI開發'],ensure_ascii=False)))
  self.assertEqual(self.post(f'/api/preferences/{bid}/order',{'order':['AI教育','AI開發']}).status_code,200)
  items=[{'url':'https://example.org/laravel','title':'Laravel針對AI輔助開發設計Rust框架','date':'2026','basis':'RSS 未取得原文','text':'Laravel針對AI輔助開發設計Rust框架'},{'url':'https://example.org/lesson','title':'AI教育課程','date':'2026','basis':'來源節錄','text':'AI教育課程'}]
  class R:
   ok=True;status_code=200
   def json(self): return {'output':[{'content':[{'type':'output_text','text':json.dumps({'items':[{'index':0,'summary':'x','tags':[{'name':'AI教育','evidence':'AI輔助開發'},{'name':'AI開發','evidence':'AI輔助開發'}]},{'index':1,'summary':'y','tags':[{'name':'AI教育','evidence':'AI教育課程'}]}]},ensure_ascii=False)}]}],'usage':{}}
  with patch.object(app,'collect',return_value=(items,[])),patch.object(app,'get_setting',return_value='test'),patch.object(app.requests,'post',return_value=R()):
   self.assertIn('新增 2',app.run_bot(bid))
  with app.db() as c:
   rows=c.execute("SELECT title,tags,tag_evidence FROM items WHERE bot_id=? AND url IN (?,?) ORDER BY id DESC",(bid,items[0]['url'],items[1]['url'])).fetchall()
  self.assertEqual(rows[0]['title'],'AI教育課程');self.assertEqual(app.read_tags(rows[1]['tags']),['AI開發']);self.assertIn('AI輔助開發',rows[1]['tag_evidence'])
 def test_connector_review_queue_and_idempotency(self):
  bid=self.post('/api/bot',{'name':'connector-test','direction':'AI'}).json['id']
  hook='https://linebot-next.wfhai.org/api/v1/webhooks/00000000-0000-4000-8000-000000000000/wh_'+'a'*30
  self.assertEqual(self.post(f'/api/bot/{bid}/review-connector',{'url':hook,'auto':True}).status_code,200)
  state=self.client.get('/api/state',headers=self.h).json;bot=next(x for x in state['bots'] if x['id']==bid)
  self.assertTrue(bot['has_review_webhook']);self.assertTrue(bot['review_auto']);self.assertNotIn('review_webhook',bot);self.assertNotIn(hook,str(state))
  with app.db() as c:
   iid=c.execute("INSERT INTO items(bot_id,url,title,published,basis,summary,status) VALUES(?,?,?,?,?,?,?)",(bid,'https://example.com/a','title','today','basis','😀'*4000,'pending')).lastrowid
  class R:
   status_code=202
   def json(self):return {'status':'queued','messageId':'safe-test-id'}
  with patch.object(app.requests,'post',return_value=R()) as request:
   one=self.post(f'/api/review-connector/{bid}/{iid}',{});self.assertEqual(one.status_code,200);self.assertIn('已受理',one.json['result'])
   two=self.post(f'/api/review-connector/{bid}/{iid}',{});self.assertEqual(two.status_code,200);self.assertEqual(request.call_count,1)
   sent=request.call_args.kwargs; self.assertEqual(sent['json']['eventId'],sent['headers']['Idempotency-Key']);self.assertLessEqual(len(sent['json']['message'].encode('utf-16-le'))//2,2000);self.assertIn('https://example.com/a',sent['json']['message'])
  with app.db() as c: c.execute("UPDATE items SET status='approved' WHERE id=?",(iid,))
  self.assertEqual(self.post(f'/api/review-connector/{bid}/{iid}',{}).status_code,400)
  self.assertEqual(self.post(f'/api/bot/{bid}/review-connector',{'url':'https://evil.example/webhook','auto':True}).status_code,400)
 def test_connector_retry_reuses_exact_message(self):
  bid=self.post('/api/bot',{'name':'retry-test','direction':'AI'}).json['id']
  hook='https://linebot-next.wfhai.org/api/v1/webhooks/00000000-0000-4000-8000-000000000000/wh_'+'b'*30
  self.post(f'/api/bot/{bid}/review-connector',{'url':hook,'auto':True})
  with app.db() as c: iid=c.execute("INSERT INTO items(bot_id,url,title,published,basis,summary,status) VALUES(?,?,?,?,?,?,?)",(bid,'https://example.com/b','title','today','basis','original','pending')).lastrowid
  class OK:
   status_code=200
   def json(self):return {'status':'accepted'}
  calls=[]
  def fake(url,**kw):
   calls.append(kw)
   if len(calls)==1:raise app.requests.Timeout('private URL must not be echoed')
   return OK()
  with patch.object(app.requests,'post',side_effect=fake):
   first=self.post(f'/api/review-connector/{bid}/{iid}',{});self.assertEqual(first.status_code,400);self.assertNotIn(hook,str(first.json))
   with app.db() as c:c.execute("UPDATE items SET summary='changed' WHERE id=?",(iid,))
   second=self.post(f'/api/review-connector/{bid}/{iid}',{});self.assertEqual(second.status_code,200)
  self.assertEqual(calls[0]['json'],calls[1]['json']);self.assertEqual(calls[0]['headers']['Idempotency-Key'],calls[1]['headers']['Idempotency-Key'])
 def test_search_queues_new_candidates_only_to_review(self):
  bid=self.post('/api/bot',{'name':'auto-review','direction':'AI'}).json['id']
  hook='https://linebot-next.wfhai.org/api/v1/webhooks/00000000-0000-4000-8000-000000000000/wh_'+'c'*30
  self.post(f'/api/bot/{bid}/review-connector',{'url':hook,'auto':True})
  items=[{'url':'https://example.org/news','title':'AI 教育課程','date':'2026','basis':'來源節錄','text':'AI 教育課程'}]
  class R:
   status_code=200;ok=True
   def json(self):return {'output':[{'content':[{'type':'output_text','text':json.dumps({'items':[{'index':0,'summary':'AI 教育課程','tags':[{'name':'AI教育','evidence':'AI 教育課程'}]}]},ensure_ascii=False)}]}],'usage':{'input_tokens':1,'output_tokens':1}}
  class Q:
   status_code=202
   def json(self):return {'status':'queued'}
  def send(url,**kw):return Q() if url==hook else R()
  with patch.object(app,'collect',return_value=(items,[])),patch.object(app,'get_setting',return_value='test'),patch.object(app.requests,'post',side_effect=send) as post:
   result=app.run_bot(bid);self.assertIn('接線站已受理',result);self.assertEqual(post.call_count,2)
  with app.db() as c:
   self.assertEqual(c.execute('SELECT count(*) FROM review_connector_deliveries WHERE bot_id=? AND status=?',(bid,'queued')).fetchone()[0],1)
   self.assertEqual(c.execute('SELECT count(*) FROM deliveries WHERE bot_id=?',(bid,)).fetchone()[0],0)
 def test_flex_gateway_full_mock_and_safe_capability(self):
  bid=self.post('/api/bot',{'name':'flex-gateway','direction':'AI'}).json['id']
  hook='https://linebot-next.wfhai.org/api/v1/webhooks/00000000-0000-4000-8000-000000000000/wh_'+'d'*30
  key='fbk_'+'d'*43
  self.post(f'/api/bot/{bid}/review-connector',{'url':hook,'auto':True})
  with patch.object(app,'gateway_capabilities',return_value=False):
   r=self.post(f'/api/bot/{bid}/review-flex',{'enabled':True,'key':key});self.assertEqual(r.status_code,400)
  with app.db() as c:
   state=c.execute('SELECT review_flex_enabled,review_feedback_key FROM bots WHERE id=?',(bid,)).fetchone();self.assertEqual(state[0],0);self.assertFalse(state[1])
   iid=c.execute("INSERT INTO items(bot_id,url,title,published,basis,summary,status,tags) VALUES(?,?,?,?,?,?,?,?)",(bid,'https://example.com/news','AI 新聞','2026','來源','摘要','pending','[]')).lastrowid
  with patch.object(app,'gateway_capabilities',return_value=True):self.assertEqual(self.post(f'/api/bot/{bid}/review-flex',{'enabled':True,'key':key}).status_code,200)
  class Q:
   status_code=202
   def json(self):return {'status':'queued'}
  with patch.object(app,'gateway_capabilities',return_value=True),patch.object(app.requests,'post',return_value=Q()) as push:
   first=self.post(f'/api/review-connector/{bid}/{iid}',{});self.assertEqual(first.status_code,200)
   data=push.call_args.kwargs['json'];self.assertIn('card',data);self.assertEqual([x['id'] for x in data['feedback']['choices']],['like','dislike']);self.assertNotIn(hook,str(data))
   self.post(f'/api/review-connector/{bid}/{iid}',{});self.assertEqual(push.call_count,1)
  from connector_feedback import poll_gateway_feedback
  from social_flex_feedback import target_hash
  event={'id':'00000000-0000-4000-8000-000000000003','reference':data['feedback']['reference'],'choice':'like','occurredAt':'2026-12-05T00:00:00Z'}
  fake=__import__('unittest.mock',fromlist=['Mock']).Mock();fake.get.return_value.status_code=200;fake.get.return_value.json.return_value={'events':[event]};fake.post.return_value.status_code=200;fake.post.return_value.json.return_value={'acknowledged':True}
  conn=app.db()
  try:self.assertEqual(poll_gateway_feedback(conn,key,target_hash(hook),http=fake)['applied'],1)
  finally:conn.close()
  with app.db() as c:self.assertEqual(c.execute('SELECT status FROM items WHERE id=?',(iid,)).fetchone()[0],'approved')
  state=self.client.get('/api/state',headers=self.h).json;self.assertNotIn(key,str(state));self.assertNotIn(hook,str(state))
 def test_no_text_fallback_after_card_attempt(self):
  bid=self.post('/api/bot',{'name':'no-duplicate','direction':'AI'}).json['id']
  hook='https://linebot-next.wfhai.org/api/v1/webhooks/00000000-0000-4000-8000-000000000000/wh_'+'e'*30;key='fbk_'+'e'*43
  self.post(f'/api/bot/{bid}/review-connector',{'url':hook,'auto':True})
  with patch.object(app,'gateway_capabilities',return_value=True):self.post(f'/api/bot/{bid}/review-flex',{'enabled':True,'key':key})
  with app.db() as c:iid=c.execute("INSERT INTO items(bot_id,url,title,published,basis,summary,status) VALUES(?,?,?,?,?,?,?)",(bid,'https://example.com/news','title','today','basis','summary','pending')).lastrowid
  class R:
   status_code=202
   def json(self):return {'status':'queued'}
  with patch.object(app,'gateway_capabilities',return_value=True),patch.object(app.requests,'post',return_value=R()):self.assertEqual(self.post(f'/api/review-connector/{bid}/{iid}',{}).status_code,200)
  with patch.object(app,'gateway_capabilities',return_value=False),patch.object(app.requests,'post') as request:
   result=self.post(f'/api/review-connector/{bid}/{iid}',{});self.assertEqual(result.status_code,400);request.assert_not_called()
 def test_flex_retry_accepts_already_delivered(self):
  bid=self.post('/api/bot',{'name':'flex-retry','direction':'AI'}).json['id']
  hook='https://linebot-next.wfhai.org/api/v1/webhooks/00000000-0000-4000-8000-000000000000/wh_'+'f'*30
  self.post(f'/api/bot/{bid}/review-connector',{'url':hook,'auto':True})
  with patch.object(app,'gateway_capabilities',return_value=True):self.post(f'/api/bot/{bid}/review-flex',{'enabled':True,'key':'fbk_'+'f'*43})
  with app.db() as c:iid=c.execute("INSERT INTO items(bot_id,url,title,published,basis,summary,status) VALUES(?,?,?,?,?,?,?)",(bid,'https://example.com/news','title','today','basis','summary','pending')).lastrowid
  class Accepted:
   status_code=200
   def json(self):return {'status':'accepted'}
  with patch.object(app,'gateway_capabilities',return_value=True),patch.object(app.requests,'post',side_effect=[app.requests.Timeout(),Accepted()]) as push:
   self.assertEqual(self.post(f'/api/review-connector/{bid}/{iid}',{}).status_code,400)
   self.assertEqual(self.post(f'/api/review-connector/{bid}/{iid}',{}).status_code,200)
   self.assertEqual(push.call_args_list[0].kwargs['headers'],push.call_args_list[1].kwargs['headers'])
 def test_database_closes(self):
  with app.db() as c: c.execute('SELECT 1')
  with self.assertRaises(Exception): c.execute('SELECT 1')

 def test_digest_mix_configuration_and_delivery(self):
  from unittest.mock import Mock
  bid=self.post('/api/bot',{'name':'AI 應用與開發','direction':'AI'}).json['id']
  other=self.post('/api/bot',{'name':'AI 應用與開發','direction':'AI'}).json['id']
  with patch.object(app.dialogue,'PILOT_ID',bid):
   def bots(): return {b['id']:b for b in self.client.get('/api/state',headers=self.h).json['bots']}
   self.assertEqual(bots()[bid]['digest_mix'],app.digest_mix.DEFAULT)
   self.assertNotIn('digest_mix',bots()[other])
   config={'total':2,'videos':1,'news_mode':'latest','video_mode':'popular'}
   self.assertEqual(self.post(f'/api/bot/{bid}/digest-mix',config).status_code,200)
   self.assertEqual(self.post(f'/api/bot/{other}/digest-mix',config).status_code,404)
   self.assertEqual(self.post(f'/api/bot/{bid}/digest-mix',{**config,'total':0}).status_code,400)
   self.assertEqual(bots()[bid]['digest_mix'],config)
   with app.db() as conn:
    conn.execute('UPDATE bots SET review_auto=1,review_webhook=? WHERE id=?',('mock',bid))
   urls=['https://youtu.be/abcdefghij0','https://youtu.be/abcdefghij1','https://example.com/news']
   items=[{'url':u,'title':str(i),'text':'AI text','date':'2026-12-05','basis':'來源','views':i} for i,u in enumerate(urls)]
   ai=Mock(ok=True)
   ai.json.return_value={'output':[{'content':[{'type':'output_text','text':json.dumps({'items':[{'index':i,'summary':'summary','tags':[]} for i in range(3)]})}]}]}
   real_get=app.get_setting
   with patch.object(app,'get_setting',side_effect=lambda k:'test' if k=='openai_key' else real_get(k)),patch.object(app,'collect',return_value=(items,[])),patch.object(app.requests,'post',return_value=ai),patch.object(app,'send_review',return_value=(True,'mock')) as send:
    result=self.post(f'/api/run/{bid}',{}).json['result']
    self.assertIn('實際文章 1、YouTube 1',result)
    self.assertEqual(send.call_count,2)
   with app.db() as conn:
    saved=[r[0] for r in conn.execute('SELECT url FROM items WHERE bot_id=?',(bid,))]
   self.assertCountEqual(saved,urls[1:])

 def test_digest_mix_youtube_search_and_stats(self):
  def api(endpoint,params):
   if endpoint=='search':
    self.assertEqual(params['order'],'viewCount')
    self.assertIn('publishedAfter',params)
    return [{'id':{'videoId':'abcdefghijk'},'snippet':{'title':'Demo'}}]
   self.assertEqual(params,{'part':'statistics','id':'abcdefghijk'})
   return [{'id':'abcdefghijk','statistics':{'viewCount':'1234'}}]
  bot={'direction':'tools','sources':'','_digest_mix':{**app.digest_mix.DEFAULT,'video_mode':'popular','videos':5}}
  with patch.object(app,'youtube_api',side_effect=api),patch.object(app,'get_setting',return_value='test'),patch.object(app,'fetch') as fetch:
   items,errors=app.collect(bot)
   self.assertEqual(errors,[])
   self.assertEqual(items[0]['views'],1234)
   fetch.assert_not_called()

 def test_article_sources_controls_and_isolation(self):
  bid=self.post('/api/bot',{'name':'AI 應用與開發','direction':'AI'}).json['id']
  other=self.post('/api/bot',{'name':'other','direction':'test'}).json['id']
  with patch.object(app.dialogue,'PILOT_ID',bid):
   def settings(): return {b['id']:b for b in self.client.get('/api/state',headers=self.h).json['bots']}
   self.assertEqual(settings()[bid]['article_sources'],['openai','vscode','papers'])
   self.assertNotIn('article_sources',settings()[other])
   self.assertEqual(self.post(f'/api/bot/{other}/article-sources',['openai']).status_code,404)
   self.assertEqual(self.post(f'/api/bot/{bid}/article-sources',['unknown']).status_code,400)
   self.assertEqual(self.post(f'/api/bot/{bid}/article-sources',[]).status_code,200)
   self.assertEqual(settings()[bid]['article_sources'],[])
   bot={'direction':'AI','sources':'','_digest_mix':{**app.digest_mix.DEFAULT,'videos':0},'_article_sources':['papers','vscode']}
   sample={'title':'paper','date':'today','text':'abstract','basis':'Hugging Face 每日論文：論文標題與作者摘要','url':'https://huggingface.co/papers/1234.56789'}
   with patch.object(app.discovery_sources,'collect',side_effect=[[sample],ValueError('offline')]) as sources,patch.object(app,'fetch',side_effect=ValueError('offline')),patch.object(app,'youtube_api',return_value=[]):
    items,issues=app.collect(bot)
    self.assertEqual([x.args[0] for x in sources.call_args_list],['papers','vscode'])
    self.assertEqual(items,[sample])
    self.assertTrue(any('VS Code' in w for w in issues))
    bot['_digest_mix']['videos']=5
    app.collect(bot)
    self.assertEqual(sources.call_count,2)

 def test_dialogue_search_and_selection_are_scoped(self):
  from unittest.mock import Mock
  name='測試｜AI 應用與開發'
  bid=self.post('/api/bot',{'name':name,'direction':'AI','exclusions':'投資'}).json['id']
  other=self.post('/api/bot',{'name':name,'direction':'other'}).json['id']
  message_id='3436f21b-c58e-47c6-a841-602be4a25e9c'
  path=f'/api/preferences/{bid}/dialogue/{message_id}'
  note={'scope':'ongoing','text':'多找有示範的開發工具'}
  def state():
   return self.client.get('/api/state',headers=self.h).json['preferences']
  def response(value):
   resp=Mock(ok=True)
   resp.json.return_value={'output':[{'content':[{'type':'output_text','text':json.dumps(value)}]}]}
   return resp
  with patch.object(app.dialogue,'PILOT_ID',bid):
   self.assertEqual(self.post(path,note).status_code,200)
   self.assertEqual(self.post(path,note).status_code,200)
   self.assertEqual(self.post(path,{**note,'text':'different'}).status_code,409)
   self.assertEqual(self.post(f'/api/preferences/{other}/dialogue/{message_id}',note).status_code,404)
   prefs=state()
   self.assertNotIn('dialogue',prefs[str(other)])
   self.assertEqual(len(prefs[str(bid)]['dialogue']['messages']),1)
   raw={'title':'dev demo','url':'https://example.org/demo','text':'example','date':'today','basis':'excerpt'}
   get_setting=app.get_setting
   with patch.object(app,'get_setting',side_effect=lambda key:'test' if key=='openai_key' else get_setting(key)),patch.object(app,'collect',return_value=([raw],[])) as collect,patch.object(app.requests,'post',side_effect=[response({'query':'tool demo','reason':'examples'}),response({'items':[]})]) as api:
    self.assertIn('完成',self.post(f'/api/run/{bid}',{}).json['result'])
    self.assertEqual(collect.call_args.args[0]['_dialogue_query'],'tool demo')
    for call in api.call_args_list:
     prompt=json.loads(call.kwargs['json']['input'][1]['content'])
     self.assertEqual(prompt['編輯對話（由舊到新）'],[note['text']])
     self.assertIn('投資',prompt.values())
   self.post(f'/api/preferences/{bid}',{'enabled':False})
   self.assertEqual(state()[str(bid)]['dialogue']['selected'],[])
   self.post(f'/api/preferences/{bid}',{'enabled':True})
   self.assertEqual(self.post(path,{'action':'withdraw'}).status_code,200)
   panel=state()[str(bid)]['dialogue']
   self.assertEqual(panel['selected'],[])
   self.assertEqual(panel['messages'][0]['text'],note['text'])

 def test_dialogue_bounded_context_and_taipei_expiry(self):
  def note(i,text,scope='ongoing'):
   return {'id':str(i),'text':text,'scope':scope,'active':True,'created':f'2026-12-{i:02}T18:00:00+08:00'}
  messages=[note(12,'昨天', 'today'),*[note(i,'other') for i in range(11,1,-1)],note(1,'操作示範')]
  picked=app.dialogue.select_messages(messages,'操作示範','2026-12-13')
  self.assertEqual(len(picked),8)
  self.assertEqual(picked[0]['id'],'1')
  self.assertEqual(picked[-1]['id'],'11')
  self.assertEqual(app.dialogue.select_messages(messages[:1],'','2026-12-12'),messages[:1])

if __name__=='__main__':
 result=unittest.main(exit=False,verbosity=2).result
 os.chdir(original); tmp.cleanup()
 if not result.wasSuccessful(): sys.exit(1)
