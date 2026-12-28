"""Rede interna, disco e texto hostil. python -m tests.test_security"""
import asyncio
import os
import socket
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="smp-s-")
from tests import pg  # noqa: E402

pg.engine_env()
import httpx  # noqa: E402

from agent import safe_http, sandbox  # noqa: E402
from worker import brandpkg  # noqa: E402

HITS = []


class H(BaseHTTPRequestHandler):
    def do_GET(self):
        HITS.append(self.path)
        self.send_response(200), self.end_headers(), self.wfile.write(b"interno")

    def log_message(self, *a):
        pass


async def main():
    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_port
    real = socket.getaddrinfo
    socket.getaddrinfo = lambda h, *a, **k: real("127.0.0.1" if h == "parece-publico.com" else h, *a, **k)
    async with safe_http.client() as c:
        for url in (f"http://127.0.0.1:{port}/", "http://localhost/", "http://169.254.169.254/latest/meta-data/", "http://[::1]/", "http://10.0.0.1/",
                    "http://0.0.0.0/", "http://2130706433/", "http://[::ffff:127.0.0.1]/", "http://100.64.0.1/", "http://parece-publico.com/", "http://1.1.1.1:22/"):
            try:
                await safe_http.get(c, url)
                raise AssertionError(url)
            except httpx.TransportError:
                pass
    print("rede interna bloqueada ok")

    from playwright.async_api import async_playwright
    secret = Path(tempfile.mkdtemp()) / "segredo.svg"
    secret.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"/>')
    page_file = Path(os.environ["DATA_DIR"]) / "p.html"
    (page_file.parent / "ok.svg").write_text(secret.read_text())
    page_file.write_text(f'<img id=a src="http://127.0.0.1:{port}/x"><img id=b src="{secret.as_uri()}"><img id=c src="ok.svg"><iframe src="file:///etc/passwd"></iframe>')
    async with async_playwright() as p:
        b = await p.chromium.launch()
        page = await b.new_page()
        await sandbox.guard(page)
        await page.goto(page_file.as_uri())
        sizes = await page.evaluate("['a','b','c'].map(i => document.getElementById(i).naturalWidth)")
        await b.close()
    assert sizes == [0, 0, 9] and not HITS, (sizes, HITS)
    assert not sandbox.allowed("file:///etc/passwd") and not sandbox.allowed(page_file.parent.as_uri() + "/../../etc/passwd")
    print("navegador do render só abre arquivos da tarefa ok")

    x = '"; } body { background: url(http://x) } </style><script>'
    b = brandpkg.brand({"name": "N", "sources": {}, "brand": {"visual": {"paper": x, "ink": "#12345", "accent": x, "font_family": x}, "instagram_layouts": [x], "pillars": "x"}},
                       [{"id": "1", "kind": "logo_dark", "name": "../../a.svg"}, {"id": "2", "kind": "photo", "name": "x.p/../ng"}])
    v = b["visual"]
    assert v["paper"] == "#F7F6F3" and v["ink"] == "#121212" and not set('";{}<>()') & set(v["font_family"]) and v["logo_dark"] == "logo/logo-dark.svg"
    assert "/.." not in brandpkg.asset_path({"id": "2", "kind": "photo", "name": "x.p/../ng"})
    print("marca com texto hostil ok")


asyncio.run(main())
