"""Short local background operations. Never submit to a remote service."""
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi import HTTPException

_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="oakley-studio")
_lock = threading.Lock()
_pending = {}


def submit(function, *args):
    with _lock:
        now = time.monotonic()
        for key, (future, created) in list(_pending.items()):
            if future.done() and now - created > 300:
                del _pending[key]
        if len(_pending) >= 6:
            raise HTTPException(429, "Plusieurs opérations en cours. Réessayez dans quelques instants.")
        key = uuid.uuid4().hex
        _pending[key] = (_pool.submit(function, *args), now)
    return {"id": key}


def poll(key: str):
    with _lock:
        if key not in _pending:
            raise HTTPException(404, "Opération inconnue ou expirée.")
        future, _ = _pending[key]
        if not future.done():
            return {"done": False}
        del _pending[key]
    try:
        return {"done": True, "data": future.result()}
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError("Format des résultats incompatible.") from exc
