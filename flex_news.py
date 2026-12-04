"""LINE Flex content builder; transport and trusted callbacks are configured separately."""
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse, quote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

MAX_URI_LENGTH = 1000

def _valid_source(url):
    try:
        p = urlparse(url)
        return p.scheme in ('http','https') and bool(p.hostname) and not p.username and not p.password and len(url) <= MAX_URI_LENGTH
    except (ValueError, TypeError):
        return False

def _display_date(value):
    value = (value or '').strip()
    if not value or value == '日期未提供': return '日期未提供'
    try:
        try: dt = datetime.fromisoformat(value.replace('Z','+00:00'))
        except ValueError: dt = parsedate_to_datetime(value)
        if dt.tzinfo is None: return value[:40]
        try: tz = ZoneInfo('Asia/Taipei')
        except ZoneInfoNotFoundError:
            from datetime import timedelta
            tz = timezone(timedelta(hours=8))
        return dt.astimezone(tz).strftime('%Y/%m/%d')
    except (ValueError,TypeError,OverflowError): return value[:40]

def _share_uri(title,summary,source):
    # The LINE URI limit is 1,000 characters; trim visible text, never the source URL.
    title = title[:100]; summary = summary[:240]
    while True:
        text = title + ('\n'+summary if summary else '') + '\n'+source
        uri = 'https://line.me/R/share?text=' + quote(text,safe='')
        if len(uri)<=MAX_URI_LENGTH: return uri
        if summary: summary=summary[:-20] if len(summary)>20 else ''
        elif title: title=title[:-10] if len(title)>10 else ''
        else: return None

def build_news_flex(item,like_data,dislike_data):
    """Return a LINE Flex message. Postback data must come from a trusted routing layer."""
    title = (item.get('title') or '').strip()[:180]
    source = (item.get('url') or '').strip()
    if not title or not _valid_source(source): raise ValueError('來源網址無法安全放入 LINE 按鈕')
    if not all(isinstance(x,str) and 0<len(x)<=300 for x in (like_data,dislike_data)):
        raise ValueError('審核按鈕資料不正確')
    summary = (item.get('summary') or '資料不足，請先查看來源。').strip()[:500]
    basis = (item.get('basis') or '依據未提供').strip()[:120]
    tags = [str(t).strip()[:20] for t in (item.get('tags') or []) if isinstance(t,str) and t.strip()][:5]
    date = _display_date(item.get('published'))
    body=[{'type':'text','text':'NEWS REVIEW','size':'xs','color':'#137A67','weight':'bold'},
          {'type':'text','text':title,'weight':'bold','size':'lg','wrap':True},
          {'type':'text','text':summary,'size':'sm','color':'#344F4A','wrap':True,'margin':'md'},
          {'type':'separator','margin':'lg'},
          {'type':'text','text':'日期：'+date,'size':'xs','color':'#647D75','wrap':True,'margin':'md'},
          {'type':'text','text':'摘要依據：'+basis,'size':'xs','color':'#647D75','wrap':True}]
    if tags: body.append({'type':'text','text':'議題：'+'、'.join(tags),'size':'xs','color':'#647D75','wrap':True,'margin':'sm'})
    actions=[{'type':'button','style':'link','action':{'type':'uri','label':'查看來源','uri':source}},
             {'type':'box','layout':'horizontal','contents':[
               {'type':'button','style':'primary','color':'#14765F','action':{'type':'postback','label':'喜歡','data':like_data,'displayText':'喜歡這則新聞'}},
               {'type':'button','style':'secondary','action':{'type':'postback','label':'不喜歡','data':dislike_data,'displayText':'不喜歡這則新聞'}}]}]
    share=_share_uri(title,summary,source)
    if share: actions.append({'type':'button','style':'link','action':{'type':'uri','label':'分享給好友或群組','uri':share}})
    return {'type':'flex','altText':'待審新聞：'+title[:50], 'contents':{'type':'bubble','size':'kilo','body':{'type':'box','layout':'vertical','contents':body},'footer':{'type':'box','layout':'vertical','spacing':'sm','contents':actions}}}, bool(share)
