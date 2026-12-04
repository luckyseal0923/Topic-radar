"""Single-process production entry point for Coolify."""
import os
import sys
import threading
import time
from psycopg import OperationalError

from waitress import serve
import app


def background():
    # During a rolling update both web processes can serve. Only the leader runs jobs.
    while True:
        try:
            leader = app.acquire_instance_lock()
            break
        except (RuntimeError, OperationalError):
            time.sleep(5)
    threading.Thread(target=app.scheduler, daemon=True).start()
    threading.Thread(target=app.feedback_poll_loop, daemon=True).start()
    while True:
        time.sleep(5)
        try:
            leader.execute('SELECT 1')
        except Exception:
            # Lose the worker process and let the supervisor reconnect and elect a leader.
            sys.stderr.write('Database scheduler session lost; restarting.\n')
            os._exit(1)


if __name__ == '__main__':
    if not app.PG_DSN or not app.PUBLIC_ORIGIN or not app.PASSWORD_HASH:
        raise RuntimeError('雲端服務需要 PostgreSQL、HTTPS 網址及管理密碼')
    network = os.environ.get('COOLIFY_RESOURCE_UUID')
    proxy = f'coolify-proxy.{network}' if network else 'coolify-proxy'
    os.environ.setdefault('SOCIAL_PROXY_HOST', proxy)
    threading.Thread(target=background, daemon=True).start()
    # app.access_control validates the actual TCP peer before accepting proxy headers.
    serve(app.app, host='0.0.0.0', port=3000, clear_untrusted_proxy_headers=False)
