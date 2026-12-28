"""Porta local: quem pode falar com ela, arquivos e o Claude (MCP). python -m tests.test_server"""
import http.client
import json
import os
import tempfile
import threading
import uuid
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="smp-s-", dir="/tmp"))
os.environ.update(STORAGE_DIR=str(TMP / "storage"), WORK_DIR=str(TMP / "work"))
from app import server  # noqa: E402
from tests import pg  # noqa: E402

(TMP / "web").mkdir()
(TMP / "web" / "index.html").write_text("<p>site</p>")
(TMP / "segredo.txt").write_text("x")
server.WEB, server.PORT = TMP / "web", 0
web = server.create("127.0.0.1")
threading.Thread(target=web.serve_forever, daemon=True).start()
PORT = web.server_address[1]
JSON = {"Content-Type": "application/json"}


def ask(method, path, body=None, host=None, **headers):
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
    data = json.dumps(body).encode() if isinstance(body, dict) else body
    c.request(method, path, data, {"Host": host or f"localhost:{PORT}", **(JSON if isinstance(body, dict) else {}), **{k.replace("_", "-"): v for k, v in headers.items()}})
    r = c.getresponse()
    raw = r.read()
    return r.status, json.loads(raw) if r.headers["Content-Type"] == "application/json" and raw else raw, r.headers


assert ask("GET", "/")[1] == ask("GET", "/posts/3")[1] == b"<p>site</p>"
assert ask("GET", "/../segredo.txt")[1] == ask("GET", "/%2e%2e/segredo.txt")[1] == b"<p>site</p>"
# outro nome apontando para cá, outro site e formulário comum
assert ask("GET", "/api/rows/companies", host="atacante.com")[0] == 403 and ask("GET", "/", host=f"localhost.atacante.com:{PORT}")[0] == 403
call = "/api/call/create_company"
assert ask("POST", call, {"company_name": "X"}, Origin="https://atacante.com")[0] == 403
assert ask("POST", call, {"company_name": "X"}, Origin="null")[0] == 403 and ask("POST", call, {"company_name": "X"}, Origin="http://localhost:9")[0] == 403
assert ask("GET", "/api/rows/companies", Sec_Fetch_Site="cross-site")[0] == 403
assert ask("POST", call, b'{"company_name":"X"}', Content_Type="text/plain")[0] == 415
assert pg.db.execute("select count(*) n from public.companies").fetchone()["n"] == 0
print("porta fechada para fora ok")

code, cid, _ = ask("POST", call, {"company_name": "Empresa"}, Origin=f"http://localhost:{PORT}")
assert code == 200 and ask("GET", "/api/rows/companies")[1][0]["id"] == cid
ask("POST", "/api/call/set_connection", {"company": cid, "provider": "openai", "secret": "sk-muito-secreta"})
rows = ask("GET", "/api/rows/connections?company_id=" + cid)
assert rows[1][0]["last4"] == "reta" and "secret" not in rows[1][0], rows
for bad in ("/api/rows/schema_files", "/api/rows/posts?id;drop=1", "/api/rows/posts?_order=id;x", "/api/rows/posts?_limit=1;x"):
    assert ask("GET", bad)[0] == 400, bad
assert ask("POST", "/api/call/pgp_sym_decrypt", {"a": 1})[0] == 404
code, out, _ = ask("POST", "/api/call/act", {"company": cid, "action": "request", "args": {"text": "x"}})
assert code == 400 and "configuração inicial" in out["message"]

key = f"/api/files/brand/{cid}/logo_dark/{uuid.uuid4()}.svg"
assert ask("PUT", key, b"<svg/>")[0] == 200
code, body, h = ask("GET", key)
assert body == b"<svg/>" and "sandbox" in h["Content-Security-Policy"] and h["Content-Type"] == "image/svg+xml"
code, body, h = ask("GET", key, Range="bytes=1-3")
assert (code, body, h["Content-Range"]) == (206, b"svg", "bytes 1-3/6")
for bad in (f"/api/files/posts/{cid}/x.jpg", f"/api/files/brand/{cid}/photo/../../../x.jpg", f"/api/files/brand/{cid}/photo/{uuid.uuid4()}.html"):
    assert ask("PUT", bad, b"x")[0] == 404, bad
assert ask("GET", "/api/files/..%2fsegredo.txt")[0] == 404
assert ask("DELETE", key)[0] == 200 and ask("GET", key)[0] == 404
print("dados e arquivos ok")


def rpc(method, **params):
    return ask("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})[1]


def tool(name, **a):
    r = rpc("tools/call", name=name, arguments=a)["result"]
    return r.get("isError", False), r["content"][0]["text"]


assert rpc("initialize", protocolVersion="2025-06-18")["result"]["protocolVersion"] == "2025-06-18"
assert ask("POST", "/mcp", {"jsonrpc": "2.0", "method": "notifications/initialized"})[0] == 202 and ask("GET", "/mcp")[0] == 405
assert ask("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "ping"}, Origin="https://atacante.com")[0] == 403
assert len(rpc("tools/list")["result"]["tools"]) == 16 and rpc("nada")["error"]["code"] == -32601
db = pg.db
db.execute("update public.companies set onboarded_at = now()")
t = db.execute("insert into public.topics (company_id, status, title, payload, created_at) values (%s,'proposed','Tema','{}','2026') returning id", (cid,)).fetchone()["id"]
content = {"slides": [{"title": "Olá\nmundo"}], "_render": {"feed": [f"/data/work/{cid}/data/runs/1/feed/a.png"]}}
for status in ("superseded", "review"):
    p = db.execute("insert into public.posts (company_id, topic_id, status, content, created_at) values (%s,%s,%s,%s,'2026') returning id", (cid, t, status, json.dumps(content))).fetchone()["id"]
r = json.loads(tool("resumo")[1])
assert r["temas_para_decidir"][0]["titulo"] == "Tema" and r["posts_para_aprovar"][0]["titulo"] == "Olá mundo", r
assert [x["post_id"] for x in json.loads(tool("listar_posts")[1])] == [p]
assert json.loads(tool("ver_post", post_id=p)[1])["imagens"]["instagram"] == [f"http://localhost:5195/api/files/posts/{cid}/runs/1/feed/a-1080.jpg"]
assert tool("publicar_post", post_id=p, quando="agora") == (True, "Este post já mudou de etapa. Atualize a página.")
assert tool("decidir_post", post_id=p, decisao="aprovar") == (False, '{\n "feito": true\n}')
assert tool("decidir_post", post_id=p, decisao="apagar")[0] and tool("ver_post")[0] and tool("ver_post", post_id=True)[0] and tool("publicar_post", post_id=p, quando="data", data_hora="amanhã")[0]
assert not tool("publicar_post", post_id=p, quando="data", data_hora="2099-01-01T10:00")[0]
assert db.execute("select (payload->>'when')::timestamptz = '2099-01-01T13:00Z' ok from public.jobs where kind = 'publish'").fetchone()["ok"]
assert "tarefa_id" in tool("pesquisar_temas")[1] and "sk-muito" not in tool("ver_marca")[1]
print("TUDO OK: servidor")
