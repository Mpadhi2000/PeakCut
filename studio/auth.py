"""The one owner everything belongs to (there is no sign-in), and limits on how often things may be asked for."""
import collections
import threading
import time

import sqlalchemy as sa

from . import config, db

_attempts = collections.defaultdict(collections.deque)
_lock = threading.Lock()


class AuthError(ValueError):
    pass


def throttle(key: str, limit: int, window: int):
    """Raise if `key` has been used more than `limit` times in the last `window` seconds."""
    now, key = time.time(), key[:200]
    with _lock:
        if len(_attempts) > 20000:     # never let the store of attempts grow without limit
            for k in [k for k, v in _attempts.items() if not v or v[-1] < now - 3600]:
                del _attempts[k]
        q = _attempts[key]
        while q and q[0] < now - window:
            q.popleft()
        if len(q) >= limit:
            raise AuthError("Too many attempts. Wait a few minutes and try again.")
        q.append(now)


LOCAL_ID = "u_local"
_local = None


def local_user():
    """Everything belongs to one owner. If this folder was used by a PeakCut with accounts before, the oldest one
    becomes the owner, so nothing they made is lost."""
    global _local
    if _local is None:
        with db.engine.begin() as c:
            u = c.execute(sa.select(db.users).order_by(db.users.c.created_at).limit(1)).first()
            if not u:
                c.execute(db.users.insert().values(id=LOCAL_ID, email="you@localhost", name="You", is_admin=True, created_at=time.time()))
                u = c.execute(sa.select(db.users)).first()
        config.user_dir(u.id).mkdir(parents=True, exist_ok=True)
        _local = u
    return _local


def user_ids() -> list:
    return [local_user().id]
