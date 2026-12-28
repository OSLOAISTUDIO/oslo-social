"""agent.run_job com os fornecedores simulados (o worker abre este módulo no teste de ponta a ponta)."""
import asyncio
import json
import os
import sys
import time
from pathlib import Path

import httpx

SECRETS = [k for k in os.environ if "SUPABASE" in k or k in ("ENGINE_DATABASE_URL", "STORAGE_DIR")]
assert not SECRETS, f"segredo do worker chegou ao motor: {SECRETS}"

from agent import llm, research, run_job  # noqa: E402
from agent.models import EditorialReview, LinkedInPiece, Notes, PostContent, ResearchResult, TopicProposal  # noqa: E402
from tests.samples import TOPIC, li_sample, sample  # noqa: E402

FLAGS = Path(os.environ["DATA_DIR"]).parent.parent.parent / "flags"


def flag(name: str) -> bool:
    return (FLAGS / name).exists()


async def structured(instructions, prompt, schema, **k):
    if schema is Notes:
        return schema(notes="Ideia central resumida.")
    if flag("devagar") and schema is EditorialReview:
        (FLAGS / "escrevendo").touch()
        from agent import costs
        costs.record_usd("openai", 0.5)
        await asyncio.sleep(60)
    if schema is PostContent:
        with (FLAGS / "escritas").open("a") as f:
            f.write(f"{'novo' if prompt.startswith('Crie o post completo') else 'correcao'}\n")
    if flag("sem-saldo"):
        import openai
        r = httpx.Response(429, request=httpx.Request("POST", "https://api.openai.com"))
        raise openai.RateLimitError("insufficient_quota sk-segredo", response=r, body=None)
    if schema is ResearchResult:
        return schema(landscape="", candidates=[TopicProposal(**{**TOPIC, "title": f"{os.environ['COMPANY_ID'][:4]} {i}"}) for i in range(2)])
    if schema is PostContent:
        return schema(**sample)
    if schema is LinkedInPiece:
        return schema(**li_sample)
    if schema is EditorialReview:
        return EditorialReview(scores=[{"criterion": "Capa", "score": 9, "note": "ok"}], issues=[], approved=True,
                               content=PostContent(**sample))
    if schema.__name__ == "BrandSuggestion":
        return schema(category="c", audience="a", tone="t", rules=[], pillars=[], subject="s", photo_mood="", paper="#FFFFFF", ink="#000000", accent="#112233")
    raise AssertionError(schema)


async def image(prompt, out, **k):
    out.write_bytes((Path(__file__).parent / "fixtures" / "diagram.png").read_bytes())


async def signals():
    return ""


def api(req: httpx.Request) -> httpx.Response:
    if req.url.host == "exemplo.com.br":
        return httpx.Response(200, html="<title>Exemplo</title><p>" + "Fisioterapia para dor nas costas. " * 20)
    assert req.url.host == "api.buffer.com", req.url
    assert req.headers["Authorization"] == f"Bearer buffer-{os.environ['COMPANY_ID']}", "chave de outra empresa"
    b = json.loads(req.content)
    q, log = b["query"], FLAGS / "buffer.log"
    made = log.read_text().splitlines() if log.exists() else []
    if "organizations" in q:
        d = {"account": {"organizations": [{"id": "o"}]}}
    elif "externalLink" in q:
        d = {"posts": {"edges": [{"node": {"id": x, "status": "sent", "externalLink": f"https://x/{x}", "error": None}} for x in made]}}
    elif "posts(" in q:
        d = {"posts": {"edges": []}}
    elif "channels(" in q:
        d = {"channels": [{"id": x, "service": x, "name": x, "isLocked": False, "isDisconnected": False} for x in ("instagram", "linkedin")]}
    else:
        if flag("cair") and len(made) >= 2:
            (FLAGS / "travou").touch()
            time.sleep(60)
        made.append(f"p{len(made)}")
        log.write_text("\n".join(made))
        d = {"createPost": {"post": {"id": made[-1], "dueAt": "x"}}}
    return httpx.Response(200, json={"data": d})


real = httpx.AsyncClient
httpx.AsyncClient = lambda **k: real(**{**k, "transport": httpx.MockTransport(api)})
llm.structured, llm.generate_image, research.collect_signals = structured, image, signals
sys.exit(asyncio.run(run_job.main()))
