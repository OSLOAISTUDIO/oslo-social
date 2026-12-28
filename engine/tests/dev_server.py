"""O app inteiro com fornecedores simulados e um banco que some ao fechar: python -m tests.dev_server
Não gasta crédito nem publica nada. Antes: npm run build em web/."""
import os
import tempfile
import threading
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="smp-dev-", dir="/tmp"))
(TMP / "flags").mkdir()
os.environ.update(STORAGE_DIR=str(TMP / "storage"), WORK_DIR=str(TMP / "work"))

from app import server  # noqa: E402
from tests import pg  # noqa: E402, F401
from worker import connections, main as w, storage  # noqa: E402

INFO = {"buffer": {"channels": [{"id": "instagram", "service": "instagram", "name": "@empresa", "ok": True}, {"id": "linkedin", "service": "linkedin", "name": "Empresa", "ok": True}]},
        "runway": {"credits": 1250}, "apify": {"used_usd": 1.8, "limit_usd": 5}}


class Public(storage.Local):
    def __init__(self, secret):
        super().__init__(str(TMP))
    put = lambda self, key, src: super(Public, self).put("internet", key, src)  # noqa: E731
    list = lambda self, prefix: super(Public, self).list("internet", prefix)  # noqa: E731
    delete = lambda self, keys: super(Public, self).delete("internet", keys)  # noqa: E731
    url_of = lambda self, key: f"https://cdn.test/{key}"  # noqa: E731


w.RUNNER, w.open_public = "tests.fake_run", Public
connections.run = lambda p, key: ("error", "A chave foi recusada.", {}) if "errada" in key else ("ok", None, INFO.get(p, {}))

if __name__ == "__main__":
    web = server.create("127.0.0.1")
    threading.Thread(target=web.serve_forever, daemon=True).start()
    print("Versão de teste em http://localhost:5195", flush=True)
    w.main()
