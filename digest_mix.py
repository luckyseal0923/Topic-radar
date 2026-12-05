"""Popularity signals and per-run composition for the AI development digest."""
from collections import defaultdict
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import re
from urllib.parse import parse_qs, urlparse

DEFAULT = {'total': 5, 'videos': 2, 'news_mode': 'balanced', 'video_mode': 'balanced'}
MODES = ('latest', 'balanced', 'popular')


def valid(config):
    return (isinstance(config, dict) and config.keys() == DEFAULT.keys()
            and type(config['total']) is int and 1 <= config['total'] <= 5
            and type(config['videos']) is int and 0 <= config['videos'] <= config['total']
            and all(config[k] in MODES for k in ('news_mode', 'video_mode')))


def video_id(url):
    p = urlparse(url)
    parts = p.path.strip('/').split('/')
    if p.hostname == 'youtu.be':
        ident = parts[0]
    elif p.hostname in ('www.youtube.com', 'youtube.com', 'm.youtube.com'):
        ident = (parse_qs(p.query).get('v', [''])[0] if parts == ['watch']
                 else parts[1] if len(parts) >= 2 and parts[0] in ('shorts','live','embed') else '')
    else:
        return ''
    return ident if re.fullmatch(r'[\w-]{11}', ident, re.ASCII) else ''


def timestamp(value):
    try:
        try:
            date = datetime.fromisoformat(value.replace('Z', '+00:00'))
        except ValueError:
            date = parsedate_to_datetime(value)
        return (date if date.tzinfo else date.replace(tzinfo=timezone.utc)).timestamp()
    except (ValueError, TypeError, OverflowError, AttributeError):
        return 0


def cluster_news(items, now):
    """Estimate coverage within the observed feed sample. Keep one story per cluster."""
    clusters = []
    result = []
    for item in items:
        publisher = item.pop('_publisher', '')
        published = timestamp(item.get('date', ''))
        if not publisher or video_id(item['url']) or not 0 <= now-published <= 48*3600:
            result.append(item)
            continue
        title = re.sub(r'\s+[-|｜–]\s+[^|｜]+$', '', item['title']).casefold()
        title = re.sub(r'[^\w]', '', title)
        grams = {title[i:i+3] for i in range(len(title)-2)}
        for example, original, publishers, headlines in clusters:
            similarity = len(grams & original) / max(1, len(grams | original))
            if (grams and grams == original) or (len(grams & original) >= 5 and similarity >= .38):
                # Near-identical headlines may be syndicated copies.
                duplicate = any(len(grams & prior)/max(1,len(grams | prior)) >= .88 for prior in headlines)
                if not duplicate:
                    publishers.add(publisher)
                headlines.append(grams)
                example['coverage'] = len(publishers)
                break
        else:
            clusters.append((item, grams, {publisher}, [grams]))
            item['coverage'] = 1
            result.append(item)
    return result


def signal_label(item):
    if video_id(item['url']):
        return f"YouTube 觀看 {item['views']:,} 次" if 'views' in item else '觀看數未取得'
    if 'coverage' in item:
        return f"近 48 小時樣本：{item['coverage']} 個媒體來源"
    if 'hn_points' in item:
        return f"Hacker News 討論得分 {item['hn_points']}"
    return '跨媒體報導數未取得'


def choose(candidates, items, config, priority=frozenset()):
    pools = defaultdict(list)
    for rank, candidate in enumerate(candidates):
        item = items[candidate['index']]
        kind = 'video' if video_id(item['url']) else 'news'
        pools[kind].append((rank, candidate, item))
    quotas = {'video':config['videos'], 'news':config['total']-config['videos']}
    if all(quotas.values()):
        for kind, other in [('video','news'), ('news','video')]:
            shortage = max(0, quotas[kind]-len(pools[kind]))
            quotas[kind] -= shortage
            quotas[other] += shortage
    chosen = []
    for kind, pool in pools.items():
        mode = config[kind+'_mode']
        dates = sorted({timestamp(i.get('date','')) for _,_,i in pool} - {0})
        metrics = ('views',) if kind=='video' else ('coverage','hn_points')
        heat = {metric:sorted({i[metric] for _,_,i in pool if metric in i}) for metric in metrics}
        def percentile(values, value):
            return values.index(value)/(len(values)-1) if len(values)>1 and value in values else .5
        def score(entry):
            rank, _, item = entry
            fresh = percentile(dates, timestamp(item.get('date','')))
            popularity = next((percentile(values,item[metric]) for metric,values in heat.items()
                               if metric in item), .5)
            relevance = 1-rank/max(1,len(candidates)-1)
            if mode == 'latest':
                return (.8*fresh+.2*relevance, -rank)
            weight = .65 if mode == 'popular' else .3
            return (weight*popularity+.25*fresh+(.75-weight)*relevance, -rank)
        pool.sort(key=score, reverse=True)
        chosen.extend(pool[:quotas[kind]])
    # Reserve exploration when an eligible alternative fits the same source quota.
    def prioritized(entry):
        return any(t.casefold() in priority for t in entry[1].get('tags',[]))
    if len(chosen)>=3 and priority and all(prioritized(entry) for entry in chosen):
        for pos in range(len(chosen)-1,-1,-1):
            kind = 'video' if video_id(chosen[pos][2]['url']) else 'news'
            alternative = next((entry for entry in pools[kind] if not prioritized(entry)), None)
            if alternative:
                chosen[pos] = alternative
                break
    # Keep each source's computed order, interleaving at its editorial positions.
    slots = sorted((r, bool(video_id(i['url']))) for r,_,i in chosen)
    queues = {video: iter([c for _,c,i in chosen if bool(video_id(i['url'])) == video]) for video in (False,True)}
    return [next(queues[video]) for _,video in slots]
