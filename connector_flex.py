"""Prepare the gateway's proposed structured card contract without exposing credentials."""
import re
from urllib.parse import quote, urlparse
from flex_news import _display_date

def _utf16_cut(value,limit):
    out=[];count=0
    for ch in value:
        size=len(ch.encode('utf-16-le'))//2
        if count+size>limit: break
        out.append(ch);count+=size
    return ''.join(out)

def prepare_gateway_card(item,reference,event_id):
    if not isinstance(reference,str) or not re.fullmatch(r'[A-Za-z0-9._:-]{1,128}',reference): raise ValueError('回報識別碼格式不正確')
    if not isinstance(event_id,str) or not re.fullmatch(r'[A-Za-z0-9._:-]{1,128}',event_id): raise ValueError('事件識別碼格式不正確')
    title=_utf16_cut((item.get('title') or '').strip(),120)
    summary=_utf16_cut((item.get('summary') or '資料不足，請查看來源。').strip(),470)
    basis=_utf16_cut((item.get('basis') or '依據未提供').strip(),110)
    summary=_utf16_cut(summary+'\n依據：'+basis,600)
    source=(item.get('url') or '').strip()
    try: parsed=urlparse(source)
    except ValueError: raise ValueError('來源網址無效')
    if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or len(source)>1000: raise ValueError('來源網址無法用於卡片')
    if not title: raise ValueError('缺少標題')
    tags=[_utf16_cut(t.strip(),40) for t in (item.get('tags') or []) if isinstance(t,str) and t.strip()][:8]
    card={'title':title,'summary':summary,'date':_utf16_cut(_display_date(item.get('published')),40),'tags':tags,'url':source}
    # Keep the full source; trim optional text to the gateway's encoded URI budget.
    share_title=title;share_summary=summary
    while True:
        share=share_title+('\n'+share_summary if share_summary else '')+'\n'+source
        encoded=quote(share,safe="~()*!.'-")
        if len(encoded)<=900 and len(share.encode('utf-16-le'))//2<=1000: break
        if share_summary:share_summary=share_summary[:-20] if len(share_summary)>20 else ''
        elif share_title:share_title=share_title[:-10] if len(share_title)>10 else ''
        else:share=None;break
    result={'eventId':event_id,'card':card,'feedback':{'reference':reference,'choices':[{'id':'like','label':'喜歡'},{'id':'dislike','label':'不喜歡'}]}}
    if share: result['shareText']=share
    return result
