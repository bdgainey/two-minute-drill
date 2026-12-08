"""Container readiness probe for both local and production Host validation."""

import os
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

target = f"http://127.0.0.1:{int(os.getenv('PORT', '8080'))}/api/ready"
hostname = urlsplit(os.getenv("PUBLIC_URL", "")).hostname or "localhost"
with urlopen(Request(target, headers={"Host": hostname}), timeout=3) as response:
    if response.status != 200:
        raise SystemExit(1)
