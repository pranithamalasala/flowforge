import os
import secrets
import time
from threading import Lock
from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader

header = APIKeyHeader(name='X-API-Key', auto_error=False)
lock = Lock()
window = -1
count = 0

def protect(key: str | None = Security(header)):
    global window, count
    expected = os.getenv('FLOWFORGE_API_KEY')
    if not expected:
        raise HTTPException(503, 'API key not configured')
    if not key or not secrets.compare_digest(key.encode(), expected.encode()):
        raise HTTPException(401, 'Invalid API key')
    limit = int(os.getenv('FLOWFORGE_RATE_LIMIT', '120'))
    with lock:
        current = int(time.monotonic() // 60)
        if current != window:
            window, count = current, 0
        if count >= limit:
            raise HTTPException(429, 'Rate limit exceeded', headers={'Retry-After': '60'})
        count += 1
