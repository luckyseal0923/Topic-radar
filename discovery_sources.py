"""Public, opt-out article sources for the AI development bot."""
import json
import re
from urllib.parse import urlparse

import feedparser
from bs4 import BeautifulSoup


SOURCES = {
    'openai': ('OpenAI 官方消息', 'https://openai.com/news/rss.xml'),
    'vscode': ('VS Code 版本發布', 'https://github.com/microsoft/vscode/releases.atom'),
    'papers': ('Hugging Face 每日論文', 'https://huggingface.co/api/daily_papers?limit=8'),
}


def valid(ids):
    return (isinstance(ids,list) and len(ids)<=len(SOURCES)
            and all(isinstance(i,str) and i in SOURCES for i in ids) and len(set(ids))==len(ids))


def collect(source, fetch):
    name, url = SOURCES[source]
    raw, _ = fetch(url)
    items = []
    if source=='papers':
        entries=json.loads(raw)
        if not isinstance(entries,list):
            raise ValueError('無法辨識每日論文格式')
        for entry in entries[:8]:
            paper=entry['paper']
            ident=paper.get('id','')
            if not re.fullmatch(r'\d{4}\.\d{4,5}(?:v\d+)?',ident) or not paper.get('title'):
                continue
            text=(paper.get('summary') or '').strip()
            items.append({'url':'https://huggingface.co/papers/'+ident,'title':paper['title'],
                          'date':paper.get('publishedAt') or '日期未提供','text':text[:1600],
                          'basis':name+('：論文標題與作者摘要' if text else '：僅標題（未取得原文）')})
    else:
        entries=feedparser.parse(raw).entries
        seen_links=set()
        for entry in entries[:8]:
            link=entry.get('link','')
            if urlparse(link).scheme not in ('http','https') or not entry.get('title'):
                continue
            snippet=BeautifulSoup(entry.get('summary',''),'html.parser')
            text=snippet.get_text(' ',strip=True)
            title=entry.title if source=='openai' else 'VS Code '+entry.title
            basis='RSS 標題與官方簡介' if source=='openai' else '官方版本發布頁提供的說明'
            if source=='vscode':
                notes=snippet.find('a',href=re.compile(r'^https://code\.visualstudio\.com/updates/v[\w.\-]+/?$'))
                if notes:
                    link=notes['href']
                    basis='RSS 標題與官方版本說明連結（未取得原文）'
                    if text==notes.get_text(strip=True): text=''
            if link in seen_links: continue
            seen_links.add(link)
            items.append({'url':link,'title':title,'date':entry.get('published') or entry.get('updated') or '日期未提供',
                          'text':text[:1600],'basis':name+'：'+(basis if text or '版本說明連結' in basis else '僅標題（未取得原文）')})
    if not items:
        raise ValueError('此來源本次未提供可辨識的項目')
    return items
