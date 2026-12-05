"""Bot-scoped editorial notes, stored alongside the existing platform settings."""
import datetime
import json
import re


PILOT_ID = 1
TAIPEI = datetime.timezone(datetime.timedelta(hours=8))
CONTEXT_LIMIT = 8


def eligible(bot):
    return (bot is not None and bot['id'] == PILOT_ID and
            bot['name'] in ('測試｜AI 應用與開發', 'AI 應用與開發'))


def now():
    return datetime.datetime.now(TAIPEI).isoformat(timespec='microseconds')


def record_key(bid, message_id):
    return f'dialogue.{bid}.{message_id}'


def history(conn, bot):
    if not eligible(bot):
        return []
    rows = conn.execute('SELECT value FROM settings WHERE key LIKE ?',
                        (record_key(bot['id'], '%'),))
    return sorted((json.loads(row[0]) for row in rows), key=lambda m: (m['created'], m['id']), reverse=True)


def topic_terms(text):
    words = re.findall(r'[a-z0-9]+|[\u3400-\u9fff]+', text.casefold())
    return {term for word in words for term in
            ([word] if word.isascii() or len(word) == 1 else [word[i:i+2] for i in range(len(word)-1)])}


def select_messages(messages, direction, today):
    """Input newest first. Send chronological context so later corrections are clear."""
    active = [m for m in messages if m['active'] and (m['scope'] == 'ongoing' or m['created'][:10] == today)]
    recent = active[:4]
    terms = topic_terms(' '.join([direction, *(m['text'] for m in recent)]))
    older = sorted(active[4:], key=lambda m: len(terms & topic_terms(m['text'])), reverse=True)
    return sorted(recent + older[:CONTEXT_LIMIT-len(recent)], key=lambda m: (m['created'], m['id']))
