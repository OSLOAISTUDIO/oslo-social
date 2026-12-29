"""IA escolhida, referência, modelos de post, chaves e Higgsfield, sem chamar fornecedor. python -m tests.test_melhorias"""
import asyncio
import json
import os
import shutil
from pathlib import Path

TMP = Path("/tmp/oslo-social-test-melhorias")
shutil.rmtree(TMP, ignore_errors=True)
os.environ.update(BRAND="exemplo", OPENAI_API_KEY="x", DATA_DIR=str(TMP), TEXT_PROVIDER="deepseek", TEXT_API_KEY="ds", TEXT_MODEL="deepseek-flash",
                  TEXT_BASE_URL="https://api.deepseek.com", DEEPSEEK_API_KEY="ds", HIGGSFIELD_API_KEY="id:segredo")
from tests import pg  # noqa: E402

pg.engine_env()
import httpx  # noqa: E402
from openai import AsyncOpenAI  # noqa: E402

from agent import content, costs, higgsfield, layouts, llm, research  # noqa: E402
from agent.config import brand, cfg  # noqa: E402
from agent.models import Notes  # noqa: E402
from worker import brandpkg, connections  # noqa: E402
from worker import main as w  # noqa: E402

SEEN: list[dict] = []


def reply(content=None, calls=None):
    msg = {"role": "assistant", "content": content, "reasoning_content": "penso", **({"tool_calls": calls} if calls else {})}
    return httpx.Response(200, json={"id": "1", "object": "chat.completion", "created": 1, "model": "m", "choices": [{"index": 0, "finish_reason": "stop", "message": msg}],
                                     "usage": {"prompt_tokens": 1_000_000, "completion_tokens": 0, "total_tokens": 1_000_000}})


def chat(req):
    if req.url.path == "/v1/tools/search":
        assert req.headers["Authorization"] == "Bearer ds"
        return httpx.Response(200, json={"results": [{"title": "Achado", "url": "https://a.b", "summary": "s"}]})
    SEEN.append(json.loads(req.content))
    n = len(SEEN)
    if n == 1:
        return reply(calls=[{"id": "c1", "type": "function", "function": {"name": "web_search", "arguments": '{"query": "x"}'}}])
    return reply("isso não é json") if n == 2 else reply('```json\n{"notes": "ok"}\n```')


async def ai():
    real = httpx.AsyncClient

    class fake(real):  # a biblioteca da OpenAI confere se é uma classe
        def __init__(self, **k):
            super().__init__(**{**k, "transport": httpx.MockTransport(chat)})
    llm._text = AsyncOpenAI(api_key="ds", base_url="https://api.deepseek.com", http_client=fake())
    httpx.AsyncClient = fake
    costs.current.set(costs.Meter())
    try:
        assert (await llm.structured("Regras", "Pedido", Notes, web=True)).notes == "ok"
    finally:
        httpx.AsyncClient = real
    tool = SEEN[1]["messages"]
    assert tool[-1]["role"] == "tool" and "Achado" in tool[-1]["content"] and tool[-2]["reasoning_content"] == "penso", tool
    assert "JSON Schema" in SEEN[0]["messages"][0]["content"] and "tools" not in SEEN[2] and "não segue o esquema" in SEEN[2]["messages"][-1]["content"]
    assert abs(costs.current.get().usd - 0.90075) < 1e-6, costs.current.get().usd
    print("outra IA ok: ferramenta, busca, resposta fora do formato corrigida, custo")


async def long_reference():
    asked = []

    async def fake(instructions, prompt, schema, **k):
        asked.append(len(prompt))
        return Notes(notes="resumo")
    real, llm.structured = llm.structured, fake
    try:
        out = await research.condense("palavra " * 12000)
    finally:
        llm.structured = real
    assert len(asked) == 4 and max(asked) < 40_000 and len(out) < 1000, (asked, len(out))
    assert research.split_request("Tema" + research.REF_MARK + "corpo") == ("Tema", "corpo") and research.is_reference("a" + research.REF_MARK + "b")
    print("vídeo longo ok: em partes, nenhuma chamada recebe o texto inteiro")


async def paid():
    calls = []

    def api(req):
        calls.append(f"{req.method} {req.url.path}")
        if req.url.host == "api.higgsfield.ai":
            assert req.headers["Authorization"] == "Key id:segredo"
        if req.url.path.startswith("/estimate/"):
            return httpx.Response(200, json={"usd": "0.094"})
        if req.url.path.endswith("/status"):
            return httpx.Response(200, json={"status": "completed", "images": [{"url": "https://cdn.test/i.png"}]})
        if req.url.host == "cdn.test":
            return httpx.Response(200, content=(Path(__file__).parent / "fixtures" / "diagram.png").read_bytes())
        return httpx.Response(200, json={"request_id": "r1", "status": "queued"})
    real, higgsfield.POLL_S = httpx.AsyncClient, 0
    httpx.AsyncClient = lambda **k: real(transport=httpx.MockTransport(api), **k)
    costs.current.set(costs.Meter())
    try:
        path, usd = await higgsfield.image({"slides": [{"title": "T"}], "photo_queries": ["office"]}, TMP / "h.png", "Opening shot")
    finally:
        httpx.AsyncClient = real
    assert path.exists() and usd == 0.094 and abs(costs.current.get().usd - 0.094) < 1e-9, calls
    print("Higgsfield ok: foto gerada, gasto registrado")


asyncio.run(ai())
asyncio.run(long_reference())
asyncio.run(paid())

refs = "[https://youtu.be/x] A Galaria explicada · canal Fulano Tech\ntexto"
bad = {"slides": [{"title": "Segundo o vídeo, dá certo", "body": "O Fulano Tech testou"}], "caption_instagram": "Neste artigo eu mostro", "caption_linkedin": ""}
assert len(content.reference_mentions(bad, refs)) == 3, content.reference_mentions(bad, refs)
assert not content.reference_mentions({"slides": [{"title": "Como criar um vídeo com IA"}], "caption_instagram": "", "caption_linkedin": ""}, refs) and not content.reference_mentions(bad, None)
print("referência ok: o post não cita o material nem o canal")

ms = brandpkg.models([{"name": f"M{i}", "instagram": "split", "linkedin": "x", "colors": {"ink": "#101010", "paper": "red;}"}} for i in range(7)])
assert len(ms) == 5 and ms[0]["linkedin"] == "infografico-doc" and ms[0]["colors"] == {"ink": "#101010"}, ms
brand["models"] = ms
assert layouts.assign()["model"] == "M0" and layouts.assign("M3")["model"] == "M3" and layouts.next_model("M4")["name"] == "M0"
print("modelos de post ok: até 5, rodízio e escolha")

pg.denied("select public.save_company(id, %s) from public.companies", json.dumps({"brand": {"models": ms + ms}}), match="até 5 modelos")
pg.denied("select public.save_company(id, %s) from public.companies", json.dumps({"ai": {"text": "x"}}), match="IAs da lista")
assert connections.custom("http://host.docker.internal:11434/v1/ llama") == ("http://host.docker.internal:11434/v1", "llama", "sem-chave")


def keys(req):
    if req.url.path == "/user/balance":
        return httpx.Response(200, json={"is_available": True, "balance_infos": [{"currency": "USD", "total_balance": "9.50"}]})
    if req.url.host == "minha.ia":
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
    return httpx.Response(400 if "google" in req.url.host else 401, json={})


with httpx.Client(transport=httpx.MockTransport(keys)) as c:
    assert connections.check("deepseek", "k", c)["balances"][0]["total"] == "9.50" and connections.check("custom", "https://minha.ia/v1 m k", c) == {"model": "m"}
    for prov, key in (("gemini", "k"), ("higgsfield", "id:s"), ("higgsfield", "sem-divisao"), ("custom", "so-chave")):
        try:
            connections.check(prov, key, c)
        except connections.Refused:
            continue
        raise AssertionError(prov)
os.environ.setdefault("ENGINE_DATABASE_URL", "x")
env = w.child_env({"id": "1", "posting": {}, "ai": {"text": "gemini"}}, {"gemini": "g", "custom": "https://a b c"}, TMP)
assert env["TEXT_PROVIDER"] == "gemini" and env["TEXT_API_KEY"] == "g" and "a b c" not in str(env)
print("TUDO OK: melhorias")
