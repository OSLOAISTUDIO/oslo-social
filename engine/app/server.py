"""O site, os dados e a porta do Claude num endereço só: http://localhost:5195.

Não tem login porque só atende este computador: a porta não abre para a rede, e pedidos que chegam com outro nome de
servidor (DNS rebinding) ou a partir de outro site (CSRF) são recusados."""
from __future__ import annotations

import json
import mimetypes
import os
import re
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import psycopg
from psycopg.types.json import Jsonb

from . import mcp
from worker import main as worker

PORT = 5195
HOSTS = {"localhost", "127.0.0.1", "[::1]"}
WEB = Path(__file__).resolve().parent.parent.parent / "web" / "dist"
MB = 1024 * 1024
for ext, kind in {".webp": "image/webp", ".woff2": "font/woff2", ".js": "text/javascript"}.items():
    mimetypes.add_type(kind, ext)  # nem todo sistema conhece estes, e o navegador recusa o tipo errado
IDENT = re.compile(r"[a-z_]+")
# o que a tela pode ler; a coluna com a chave cifrada não está aqui
# sem os textos longos (referência, rascunho, guia): a tela consulta a cada poucos segundos
TABLES = {"companies": "*", "assets": "*",
          "jobs": "id, company_id, kind, ref, payload - '{request,content,linkedin}'::text[] as payload, status, cancel, progress, "
                  "result - 'guide' as result, error, run_after, expires_at, created_at, finished_at",
          "topics": "id, company_id, status, title, payload, created_at", "posts": "*", "costs": "*",
          "connections": "provider, last4, status, message, info, checked_at"}
CALLS = {"create_company", "save_company", "finish_onboarding", "set_connection", "check_connection", "delete_connection",
         "add_asset", "delete_asset", "act"}
UPLOAD = re.compile(r"brand/[0-9a-f-]{36}/(logo_light|logo_dark|font_regular|font_medium|font_display|photo|style|document)/"
                    r"[0-9a-f-]{36}\.(svg|png|jpe?g|webp|otf|ttf|woff2|pdf|txt|md)")
PAGE_CSP = ("default-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data: blob:; "
            "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
FILE_CSP = "default-src 'none'; style-src 'unsafe-inline'; sandbox"  # um SVG enviado não roda script nem aberto direto


class Refused(Exception):
    def __init__(self, code: int, message: str) -> None:
        self.code, self.message = code, message


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a) -> None:
        pass

    def answer(self, code: int, body: bytes = b"", ctype: str = "application/json", **headers: str) -> None:
        self.send_response(code)
        for k, v in {"Content-Type": ctype, "Content-Length": str(len(body)), "X-Content-Type-Options": "nosniff",
                     "Referrer-Policy": "no-referrer", "Cache-Control": "no-store", **{k.replace("_", "-"): v for k, v in headers.items()}}.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, value, code: int = 200) -> None:
        self.answer(code, json.dumps(value, ensure_ascii=False, default=lambda o: o.isoformat() if hasattr(o, "isoformat") else str(o)).encode())

    def handle_any(self) -> None:
        self.read = False
        try:
            self.guard()
            self.route(unquote(urlparse(self.path).path))
        except Refused as ex:
            self.fail(ex.code, {"message": ex.message})
        except psycopg.Error as ex:
            known = ex.sqlstate in ("P0001", "42501")  # mensagens escritas para a pessoa
            if not known:
                traceback.print_exc()
            self.fail(400, {"code": ex.sqlstate, "message": ex.diag.message_primary if known else ""})
        except (BrokenPipeError, ConnectionResetError):  # a aba fechou no meio
            self.close_connection = True
        except Exception:
            traceback.print_exc()
            self.fail(500, {"message": ""})

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = handle_any

    def fail(self, code: int, body: dict) -> None:
        if not self.read:
            self.close_connection = True  # sobrou corpo sem ler: a conexão não serve para outro pedido
        self.json(body, code)

    def guard(self) -> None:
        host = self.headers.get("Host", "")
        if re.sub(r":\d+$", "", host) not in HOSTS:
            raise Refused(403, "Abra por http://localhost:5195.")
        origin = self.headers.get("Origin")
        if origin and origin != f"http://{host}" or self.headers.get("Sec-Fetch-Site") == "cross-site" and self.path.startswith(("/api/", "/mcp")):
            raise Refused(403, "Pedido vindo de outro site.")

    def body(self, limit: int) -> bytes:
        try:
            size = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise Refused(400, "Pedido inválido.") from None
        if not 0 <= size <= limit:
            raise Refused(413, "Arquivo grande demais.")
        data = self.rfile.read(size)
        self.read = True
        return data

    def data(self) -> dict:
        if not (self.headers.get("Content-Type") or "").startswith("application/json"):
            raise Refused(415, "Envie JSON.")
        try:
            return json.loads(self.body(2 * MB))
        except ValueError:
            raise Refused(400, "JSON inválido.") from None

    def route(self, path: str) -> None:
        reading = self.command in ("GET", "HEAD")
        if path == "/mcp":
            if self.command != "POST":
                return self.fail(405, {"message": "Use POST."})
            reply = mcp.handle(self.data())
            return self.json(reply) if reply is not None else self.answer(202)
        if path.startswith("/api/rows/") and reading:
            return self.rows(path[10:])
        if path.startswith("/api/call/") and self.command == "POST":
            return self.call(path[10:])
        if path.startswith("/api/files/"):
            return self.file(path[11:], reading)
        if path.startswith("/api/") or not reading:
            raise Refused(404, "Endereço desconhecido.")
        f = (WEB / path.lstrip("/")).resolve()
        found = f.is_relative_to(WEB) and f.is_file()
        page = f if found else WEB / "index.html"  # as rotas do site são resolvidas no navegador
        self.answer(200, page.read_bytes(), mimetypes.guess_type(page.name)[0] or "application/octet-stream", Content_Security_Policy=PAGE_CSP,
                    **({"Cache_Control": "max-age=31536000, immutable"} if found and path.startswith("/assets/") else {}))

    def rows(self, table: str) -> None:
        q = parse_qs(urlparse(self.path).query)
        order, limit = q.pop("_order", ["" if table != "companies" else "id"])[0], q.pop("_limit", ["200"])[0]
        if table not in TABLES or not all(IDENT.fullmatch(k) for k in (*q, order or "id")) or not limit.isdigit():
            raise Refused(400, "Consulta inválida.")
        where = " and ".join(["true", *(f"{k}::text = any(%s)" for k in q)])
        with worker.connect() as db:
            self.json(db.execute(f"select {TABLES[table]} from public.{table} where {where}"
                                 + (f" order by {order} desc" if order else "") + f" limit {min(int(limit), 1000)}", list(q.values())).fetchall())

    def call(self, fn: str) -> None:
        args = self.data()
        if fn not in CALLS or not all(IDENT.fullmatch(k) for k in args):
            raise Refused(404, "Ação desconhecida.")
        vals = [Jsonb(v) if isinstance(v, (dict, list)) else v for v in args.values()]
        with worker.connect() as db:
            self.json(next(iter(db.execute(f"select public.{fn}({', '.join(f'{k} => %s' for k in args)})", vals).fetchone().values())) or None)

    def file(self, key: str, reading: bool) -> None:
        root = worker.open_store().root.resolve()
        f = (root / key).resolve()
        if not f.is_relative_to(root):
            raise Refused(404, "Arquivo não encontrado.")
        if self.command == "PUT" and UPLOAD.fullmatch(key):
            data = self.body(20 * MB)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
            return self.json(None)
        if self.command == "DELETE" and UPLOAD.fullmatch(key):
            f.unlink(missing_ok=True)
            return self.json(None)
        if not reading or not f.is_file():
            raise Refused(404, "Arquivo não encontrado.")
        data, ctype = f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        part = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range") or "")  # o Safari só toca vídeo assim
        if part and int(part[1]) < len(data):
            a, b = int(part[1]), min(int(part[2] or len(data) - 1), len(data) - 1)
            return self.answer(206, data[a:b + 1], ctype, Content_Security_Policy=FILE_CSP, Content_Range=f"bytes {a}-{b}/{len(data)}")
        self.answer(200, data, ctype, Content_Security_Policy=FILE_CSP, Accept_Ranges="bytes")


def create(bind: str) -> ThreadingHTTPServer:
    if not (WEB / "index.html").exists():
        raise SystemExit("Falta montar o site: rode npm run build em web/.")
    return ThreadingHTTPServer((bind, PORT), Handler)
