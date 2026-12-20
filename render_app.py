"""Container entry point. Keep the local api:app defaults unchanged."""

import os
from pathlib import Path

from api import create_app

if os.getenv("RENDER") and not os.getenv("API_AUTH_TOKEN", "").strip():
    raise RuntimeError("Atur API_AUTH_TOKEN di Render sebelum membuka akses ke /jobs.")

app = create_app(Path(os.environ.get("DATA_DIR", "/tmp/transkrip-id")), workers=1)
