"""Durable local mappings for verified gateway feedback; no public callback endpoint."""
import hashlib, re, secrets
from datetime import datetime, timezone

def ensure_schema(c):
    c.execute("CREATE TABLE IF NOT EXISTS social_flex_cards (reference TEXT PRIMARY KEY, bot_id INTEGER NOT NULL, item_id INTEGER NOT NULL, target_hash TEXT NOT NULL, event_key TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(bot_id,item_id,target_hash))")
    c.execute("CREATE TABLE IF NOT EXISTS social_flex_outbox (reference TEXT PRIMARY KEY, payload TEXT NOT NULL, status TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS social_flex_events (event_id TEXT NOT NULL, target_hash TEXT NOT NULL, reference TEXT NOT NULL, item_id INTEGER NOT NULL, choice TEXT NOT NULL, occurred_at TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY(event_id,target_hash))")
    cols={r[1] for r in c.execute('PRAGMA table_info(items)')}
    if 'review_changed_at' not in cols: c.execute("ALTER TABLE items ADD COLUMN review_changed_at TEXT NOT NULL DEFAULT ''")

def target_hash(url): return hashlib.sha256(url.encode('utf-8')).hexdigest()

def create_reference(c,bot_id,item_id,hash_value):
    if not re.fullmatch(r'[0-9a-f]{64}',hash_value): raise ValueError('invalid destination')
    existing=c.execute('SELECT reference,event_key FROM social_flex_cards WHERE bot_id=? AND item_id=? AND target_hash=?',(bot_id,item_id,hash_value)).fetchone()
    if existing: return existing[0],existing[1]
    row=c.execute('SELECT id FROM items WHERE id=? AND bot_id=?',(item_id,bot_id)).fetchone()
    if not row: raise ValueError('unknown candidate')
    ref='sn:'+secrets.token_urlsafe(24);event='social-flex-'+secrets.token_hex(16)
    c.execute('INSERT INTO social_flex_cards VALUES(?,?,?,?,?,?)',(ref,bot_id,item_id,hash_value,event,datetime.now(timezone.utc).isoformat()))
    return ref,event

def _time(value):
    if not isinstance(value,str): raise ValueError('invalid time')
    dt=datetime.fromisoformat(value.replace('Z','+00:00'))
    if dt.tzinfo is None: raise ValueError('missing timezone')
    return dt.astimezone(timezone.utc)

def apply_verified_event(c,hash_value,event):
    """Only call with an event fetched from the authenticated, verifying gateway."""
    if not isinstance(event,dict) or not re.fullmatch(r'[0-9a-fA-F-]{36}',str(event.get('id',''))): return 'invalid'
    event_id=event['id'].lower();ref=event.get('reference');choice=event.get('choice')
    if not isinstance(ref,str) or not re.fullmatch(r'sn:[A-Za-z0-9_-]{32}',ref) or choice not in ('like','dislike'): return 'invalid'
    try: timestamp=_time(event.get('occurredAt'))
    except (ValueError,TypeError,OverflowError): return 'invalid'
    if c.execute('SELECT 1 FROM social_flex_events WHERE event_id=? AND target_hash=?',(event_id,hash_value)).fetchone(): return 'duplicate'
    card=c.execute('SELECT bot_id,item_id FROM social_flex_cards WHERE reference=? AND target_hash=?',(ref,hash_value)).fetchone()
    if not card:return 'unknown'
    row=c.execute('SELECT review_changed_at FROM items WHERE id=? AND bot_id=?',(card[1],card[0])).fetchone()
    if not row:return 'unknown'
    previous=row[0]; result='applied'
    if previous:
        try:
            if timestamp<=_time(previous): result='stale'
        except (ValueError,TypeError,OverflowError): return 'invalid'
    if result=='applied':
        c.execute('UPDATE items SET status=?,review_changed_at=? WHERE id=? AND bot_id=?',('approved' if choice=='like' else 'rejected',timestamp.isoformat(),card[1],card[0]))
    c.execute('INSERT INTO social_flex_events VALUES(?,?,?,?,?,?,?)',(event_id,hash_value,ref,card[1],choice,timestamp.isoformat(),result))
    return result
