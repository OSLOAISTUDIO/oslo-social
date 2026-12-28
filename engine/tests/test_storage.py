"""Falha passageira do Storage não derruba a tarefa; recusa de verdade, sim. python -m tests.test_storage"""
import tempfile
from pathlib import Path

import httpx

from worker import storage  # noqa: E402

storage.time.sleep = lambda s: None
f = Path(tempfile.mkdtemp()) / "a.jpg"
f.write_bytes(b"x")


def run(*replies) -> int:
    left, s = list(replies), storage.Supabase("https://abc.supabase.co chave")

    def reply(req):
        x = left.pop(0)
        if x is None:
            raise httpx.ConnectError("caiu")
        return httpx.Response(x)
    s.http = httpx.Client(transport=httpx.MockTransport(reply))
    try:
        s.put("a.jpg", f)
        return len(left)
    except httpx.HTTPError:
        return -1 - len(left)


assert run(520, None, 200) == 0
assert run(520, 520, 520) == -1
assert run(400, 200) == -2  # recusa não se repete

# conferência da chave do Supabase: cria o bucket, recusa chave pública, bucket privado e endereço de fora
from worker import connections  # noqa: E402


def check(secret, *replies):
    left = list(replies)
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(left[0][0], json=left.pop(0)[1]))) as c:
        try:
            return connections.check("supabase", secret, c) or "ok"
        except connections.Refused as ex:
            return str(ex)


S = "https://abc.supabase.co sb_secret_x"
assert check(S, (200, []), (200, {})) == "ok" and check(S, (200, [{"id": "public-media", "public": True}])) == "ok"
assert "não a publishable" in check(S, (400, {})) and "não a publishable" in check(S, (200, []), (400, {}))
assert "privado" in check(S, (200, [{"id": "public-media", "public": False}]))
assert "endereço" in check("https://supabase.co.outro.com chave") and "endereço" in check("http://localhost/x chave")
print("TUDO OK: storage")
