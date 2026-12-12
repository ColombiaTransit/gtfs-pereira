"""Private Overpass client using the organization API_OVERPASS variable."""
import json
import os
import time
from urllib.parse import urlsplit

class PrivateOverpassAccessError(RuntimeError):
    """Configuration or authorization failure; do not retry elsewhere."""

def interpreter_url():
    base=os.environ.get("API_OVERPASS","").strip().rstrip("/")
    parts=urlsplit(base)
    if parts.scheme!="https" or not parts.hostname or parts.query or parts.fragment:
        raise PrivateOverpassAccessError("API_OVERPASS must be configured as an HTTPS endpoint")
    return base if base.endswith("/interpreter") else base+"/interpreter"

def query_overpass(query, *, allow_empty=False, rounds=4):
    # Lazy import: offline audit and unrelated unit-test workflows require no HTTP client.
    import requests
    url=interpreter_url()
    headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36","Accept":"application/json","Content-Type":"application/x-www-form-urlencoded"}
    for attempt in range(rounds):
        method="GET" if attempt%2 else "POST"
        try:
            kwargs={"params" if method=="GET" else "data":{"data":query}}
            r=requests.request(method,url,headers=headers,timeout=(15,210),allow_redirects=False,**kwargs)
            print(f"Private Overpass {method} attempt {attempt+1}: HTTP {r.status_code}",flush=True)
            if r.status_code in (401,403) or 300<=r.status_code<400:
                raise PrivateOverpassAccessError("Private Overpass access failure; no public fallback")
            if r.status_code==200:
                try:d=r.json()
                except ValueError:d=None
                if isinstance(d,dict) and isinstance(d.get("elements"),list) and (allow_empty or d["elements"]) and not d.get("remark"):
                    return r.content,d
        except requests.RequestException as e:
            print("Private Overpass request failed:",type(e).__name__,flush=True)
        if attempt+1<rounds:time.sleep(2**attempt)
    raise RuntimeError("Private Overpass returned no complete JSON; no public fallback")
