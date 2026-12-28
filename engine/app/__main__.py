"""OSLO. Social neste computador: python -m app"""
import os
import threading
from pathlib import Path

from . import database, server

data = Path(os.getenv("DATA_DIR", "/data"))
os.environ.setdefault("STORAGE_DIR", str(data / "files"))
os.environ.setdefault("WORK_DIR", str(data / "work"))
database.prepare(os.getenv("DB_SOCKET", "/var/run/postgresql"), data)

from worker import main as worker  # noqa: E402  (lê WORK_DIR ao abrir)

web = server.create(os.getenv("BIND", "127.0.0.1"))
threading.Thread(target=web.serve_forever, daemon=True).start()
print("Pronto. Abra http://localhost:5195", flush=True)
worker.main()
