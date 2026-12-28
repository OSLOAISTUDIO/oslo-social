"""Falhas no meio do caminho: publicação parcial, reenvio, fontes fora do ar, resultados. Sem APIs nem render.
Uso: python -m tests.test_fixes"""
import asyncio
import json
import os
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as NS
from zoneinfo import ZoneInfo

DATA = "/tmp/social-media-agent-test-fixes"
shutil.rmtree(DATA, ignore_errors=True)
os.environ.update(OPENAI_API_KEY="t", ANTHROPIC_API_KEY="", RUNWAY_API_KEY="", PEXELS_API_KEY="k", PUBLISHER="buffer",
                  BUFFER_API_KEY="b", BUFFER_QUEUE_LIMIT="10", STORY_FRAMES="0", PUBLISH_NETWORKS="instagram,linkedin",
                  POST_SLOTS="TUE 10:00,THU 10:00", DATA_DIR=DATA)

from tests import pg  # noqa: E402

pg.engine_env()
pg.fake_upload()

import httpx  # noqa: E402

from agent import content, costs, db, layouts, llm, metrics, photos, publisher, research, reviewer, runway, video, xarm  # noqa: E402
from agent.config import brand, cfg  # noqa: E402
from agent.models import LinkedInPiece, PostContent  # noqa: E402

here = Path(__file__).parent
sample = json.loads((here / "sample_post.json").read_text())
for k in ("pillar", "_nota"):
    sample.pop(k, None)
li_sample = json.loads((here / "sample_linkedin.json").read_text())
brand["instagram"] = {"rotation": ["foto-cheia", "tipografico"]}
brand["linkedin"] = {"rotation": ["documento"]}

REAL = httpx.AsyncClient
CREATED: list[dict] = []  # publicações pedidas ao Buffer
FAIL: set[int] = set()    # quais (1 = primeira) respondem 429
QUERIES: list[dict] = []


def buffer_api(req: httpx.Request) -> httpx.Response:
    if "/storage/" in req.url.path:
        return httpx.Response(200, json={})
    body = json.loads(req.content)
    q, v = body["query"], body["variables"]
    if "organizations" in q:
        return httpx.Response(200, json={"data": {"account": {"organizations": [{"id": "o"}]}}})
    if "channels(" in q:
        return httpx.Response(200, json={"data": {"channels": [
            {"id": x, "service": x, "name": x, "isLocked": False, "isDisconnected": False}
            for x in ("instagram", "linkedin", "twitter")]}})
    if "posts(" in q:
        QUERIES.append(v["i"])
        return httpx.Response(200, json={"data": {"posts": {"edges": []}}})
    CREATED.append(v["input"])
    if len(CREATED) in FAIL:
        return httpx.Response(429)
    return httpx.Response(200, json={"data": {"createPost": {"post": {"id": f"p{len(CREATED)}", "dueAt": "x"}}}})


def mock(handler):
    httpx.AsyncClient = lambda **k: REAL(transport=httpx.MockTransport(handler), **k)


def new_post(status="approved", stories=3, li=None) -> int:
    tid = db.add_topic(None, {"title": "T", "pillar": "P"}, "approved")
    d = Path(DATA) / "runs" / f"t{tid}"
    d.mkdir(parents=True, exist_ok=True)
    f = d / "a.png"
    shutil.copy(here / "fixtures" / "diagram.png", f)
    c = {**sample, "_layout": {"instagram": "tipografico", "linkedin": "documento"},
         "_render": {"feed": [str(f)] * stories, "story": [str(f)] * stories, "overflow": [], "pdf": None,
                     "linkedin": li or {"format": "text", "layout": "texto", "images": [], "pdf": None}}}
    pid = db.add_post(tid, c, str(d), [])
    db.update_post(pid, status=status)
    return pid


async def test_partial_publish():
    mock(buffer_api)
    pid = new_post()
    CREATED.clear(), FAIL.update({1})
    try:
        await publisher.publish(pid, publisher.next_slot())
        raise AssertionError("nada foi criado: a falha precisa subir")
    except RuntimeError:
        assert db.post(pid)["status"] == "approved"
    CREATED.clear(), FAIL.clear(), FAIL.add(3)  # a 2ª story falha depois do carrossel criado
    when = publisher.next_slot()
    await publisher.publish(pid, when)
    p = db.post(pid)
    assert p["status"] == "published" and len(CREATED) == 5, "o resto segue e o post não pode ser refeito inteiro"
    res = {r["label"]: r["status"] for r in await publisher.verify(pid)}
    assert res["Story 2"] == "error" and res["Instagram feed"] != "error"
    assert QUERIES[-1]["sort"][0]["direction"] == "desc", "sem ordem, canal com mais de 100 posts não acha os novos"
    CREATED.clear(), FAIL.clear()
    await publisher.retry_failed(pid, ["Story 2"])
    assert len(CREATED) == 1 and CREATED[0]["mode"] == "customScheduled", "ainda no futuro: mantém o horário"
    assert CREATED[0]["dueAt"][:16] == (when + timedelta(minutes=2)).astimezone(publisher.timezone.utc).strftime("%Y-%m-%dT%H:%M")
    # LinkedIn com peça própria: a nova tentativa leva a peça dele, não o carrossel do Instagram
    CREATED.clear()
    await publisher.retry_failed(pid, ["LinkedIn"])
    assert CREATED[0]["channelId"] == "linkedin" and CREATED[0]["assets"] == []
    # vaga ocupada não é oferecida de novo
    assert publisher.next_slot() != when and publisher.next_slot(taken=set()) == when
    # nunca cabe na fila: explica em vez de sugerir outro horário
    try:
        await publisher.publish(new_post(stories=10), when)
        raise AssertionError("11 publicações não cabem em 10")
    except publisher.QueueFull as ex:
        assert "STORY_FRAMES" in str(ex)
    print("publicação ok: falha parcial registrada, nova tentativa no horário, vaga livre, fila impossível")


async def test_content():
    asked: list[tuple[str, str]] = []

    async def fake(instructions, prompt, schema, **k):
        asked.append((schema.__name__, prompt))
        return schema(**(li_sample if schema is LinkedInPiece else sample))
    real_llm, llm.structured = llm.structured, fake
    used = []

    async def render(c, pillar, pics, out):
        used.append(layouts.of(c, "instagram")["id"])
        return {"feed": [], "story": [], "pdf": None, "overflow": ["slide-02"] if len(used) == 1 else []}
    real = content.renderer.render, content.renderer.render_linkedin, content.illustration.ensure

    async def same(c, cache):
        return c

    async def render_li(*a, **k):
        return {"format": "document", "layout": "documento", "images": [], "pdf": None, "overflow": []}
    content.renderer.render, content.renderer.render_linkedin, content.illustration.ensure = render, render_li, same
    pid = new_post("review")
    c = db.post(pid)["content"]
    nid = await content._save(db.post(pid)["topic_id"], "P", {**c, "slug": "Ação & Cia/2026 " + "x" * 90}, 2)
    assert used == ["tipografico"] * 2, f"encurtar o texto não troca o layout: {used}"
    n = db.post(nid)
    assert n["content"]["slug"].startswith("acao-cia-2026-x") and len(n["content"]["slug"]) <= 60
    assert n["content"]["slug"] in n["render_dir"]
    # ajuste só do LinkedIn recebe a peça atual
    asked.clear()
    assert content.linkedin_only("No LinkedIn, troque o título da capa") and not content.linkedin_only("troque a capa e o LinkedIn")
    await content.revise(nid, "No LinkedIn, troque o título da capa")
    assert [a for a, _ in asked] == ["LinkedInPiece"] and li_sample["headline"][:20] in asked[0][1]

    # ajuste que falha não some com o post
    async def boom(*a, **k):
        raise RuntimeError("fora do ar")
    llm.structured, pid = boom, new_post("review")
    try:
        await content.revise(pid, "mais curto")
        raise AssertionError
    except RuntimeError:
        assert db.post(pid)["status"] == "review"
    content.renderer.render, content.renderer.render_linkedin, content.illustration.ensure = real
    llm.structured = real_llm

    banned, content.BANNED[:] = content.BANNED[:], ["ia", "Sinergia"]
    assert content._banned("Um dia de sinergia") == ["Sinergia"] and content._banned("A IA chegou") == ["ia"]
    content.BANNED[:] = banned
    ten = {"slides": [{"layout": "cover"}] * 10}
    assert len(video.carry(ten, {"slides": [{"layout": "motion"}]})["slides"]) == 10, "carrossel do Instagram: até 10"
    print("criação ok: layout mantido, slug limpo, LinkedIn a partir da peça atual, falha não perde o post")


async def test_sources():
    async def bad(*a):
        raise TypeError("feed sem data")

    async def good(*a):
        return ["notícia"]
    real = research.references.collect, research._hacker_news, research._news, research.apify.collect
    research.references.collect, research._hacker_news, research._news, research.apify.collect = bad, good, good, good
    assert "notícia" in await research.collect_signals(), "uma fonte com defeito não derruba a pesquisa"
    research.references.collect, research._hacker_news, research._news, research.apify.collect = real
    # direcionar um pedido avulso mantém o pedido e não o transforma em "texto de referência"
    req = f"custos de nuvem{research.DIRECTION_MARK}{'fala com CFO ' * 30}"
    assert not research.is_reference(req) and research.is_reference("https://a.com/b" + research.DIRECTION_MARK + "x")

    # foto que não baixa: vai a próxima candidata
    cands = [{"key": f"k{i}", "source": "Pexels", "author": "", "author_url": "", "page_url": "",
              "download": f"https://p/{i}"} for i in range(4)]

    async def found(*a):
        return list(cands)

    async def ranked(c, *a):
        return c, ""
    photos.search, photos.rank = found, ranked
    photos.CONF["source"] = "search"
    mock(lambda r: httpx.Response(404 if r.url.path == "/0" else 200, content=b"jpg"))
    (cover, cta), info = await photos.for_layout(sample, {"image": "photo"}, Path(DATA) / "fotos")
    assert (cover.stem, cta.stem, len(info["pool"])) == ("k1", "k2", 1)
    mock(lambda r: httpx.Response(500))
    try:
        await runway._download("https://p/x", Path(DATA) / "o.png")
        raise AssertionError
    except runway.RunwayError:
        pass
    assert costs._price("claude-sonnet-9") == costs.PRICES["claude-sonnet-5-6"]
    object.__setattr__(reviewer.cfg, "reviewer_model", "claude-sonnet-5-6")
    assert reviewer.label() == "Revisor (Claude Sonnet 5.6)"

    # modelo que só pede ferramenta: a última rodada obriga a responder
    seen = []

    class Responses:
        async def parse(self, **k):
            seen.append(k.get("tool_choice"))
            done = k.get("tool_choice") == "none"
            call = NS(type="function_call", name="x", arguments="{}", call_id="1")
            return NS(id="r", usage=None, output=[] if done else [call], output_parsed="ok" if done else None, output_text="")
    llm._client = NS(responses=Responses())
    assert await llm.structured("", "", PostContent, brand_files=True, max_tool_rounds=3) == "ok" and len(seen) == 4
    llm._client = None
    print("fontes ok: sinais, fotos, Runway e ferramentas toleram falha")


async def test_metrics():
    past = (datetime.now(ZoneInfo(cfg.timezone)) - timedelta(days=10)).isoformat()
    nodes = []
    for i, likes in enumerate((10, 50, 20, 0)):
        tid = db.add_topic(None, {"title": f"Tema {i}", "pillar": "P", "angle": "Novidade"}, "approved")
        pid = db.add_post(tid, {**sample, "_layout": {"instagram": "tipografico"}}, "", [])
        db.update_post(pid, status="published", metricool={"when": past, "posts": [{"id": f"m{i}", "label": "Instagram feed"},
                                                                                {"id": f"s{i}", "label": "Story 1"}]})
        nodes.append({"id": f"m{i}", "metrics": [{"type": "reactions", "value": likes, "unit": "count"}]})
    young = db.add_post(tid, dict(sample), "", [])
    db.update_post(young, status="published", metricool={"when": datetime.now(ZoneInfo(cfg.timezone)).isoformat(), "posts": [
        {"id": "novo", "label": "LinkedIn"}]})
    nodes.append({"id": "novo", "metrics": [{"type": "reactions", "value": 999, "unit": "count"}]})
    pages = [nodes[:2], nodes[2:]]

    def api(req):
        body = json.loads(req.content)
        if "metrics" not in body["query"]:
            return buffer_api(req)
        k = int(body["variables"]["a"] or 0)
        return httpx.Response(200, json={"data": {"posts": {"edges": [{"node": n} for n in pages[k]], "pageInfo": {
            "endCursor": str(k + 1), "hasNextPage": k == 0}}}})
    mock(api)
    assert await metrics.sync() == 5
    rk = metrics.ranking()
    assert [x["title"] for x in rk] == ["Tema 1", "Tema 2", "Tema 0", "Tema 3"] and rk[0]["score"] == 2.5, rk
    prompts_seen = []

    async def fake(instructions, prompt, schema, **k):
        prompts_seen.append(prompt)
        return schema(landscape="", candidates=[])
    real = llm.structured, research.collect_signals

    async def none():
        return ""
    llm.structured, research.collect_signals = fake, none
    await research.research()
    await research.research(request="custos de nuvem")
    llm.structured, research.collect_signals = real
    assert "Tema 1" in prompts_seen[0].split("O que funcionou com")[1] and "O que funcionou com" not in prompts_seen[1]
    print("resultados ok: páginas do Buffer, post novo fora da conta, pesquisa orientada")


async def main():
    await test_partial_publish()
    await test_content()
    await test_sources()
    await test_metrics()


asyncio.run(main())
