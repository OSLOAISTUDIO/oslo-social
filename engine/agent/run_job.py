"""Executa UMA tarefa de UMA empresa e termina: python -m agent.run_job (tarefa em JSON na primeira linha do stdin).
É a trilha que no kit ficava no bot do Telegram: pesquisa → tema → criação → aprovação → publicação."""
from __future__ import annotations

import asyncio
import json
import logging
import signal
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import anthropic
import httpx
import openai

from . import bridge, claude, content, costs, db, layouts, llm, metrics, publisher, research, reviewer
from .config import BRAND_DIR, cfg

SAMPLE = Path(__file__).parent / "sample"
TZ = ZoneInfo(cfg.timezone)


class UserError(RuntimeError):
    """Mensagem pronta para a tela."""


def week_start() -> str:
    d = datetime.now(TZ).date()
    return (d - timedelta(days=d.weekday())).isoformat()


async def do_research(*, slots: int, week_id: int | None = None, direction: str | None = None,
                      request: str | None = None) -> dict:
    bridge.progress("Lendo suas referências" if request and research.is_reference(request) else "Pesquisando temas")
    brief = request or direction
    if request:
        request = request.removeprefix(research.BRIEF_MARK)
    if direction:
        direction = await reviewer.optimize_brief(direction, "direcionamento da pesquisa da semana")
    if request and not research.is_reference(brief):
        request = research.BRIEF_MARK + await reviewer.optimize_brief(request, "pedido de post")
    res, refs = await research.research(n=research.candidates_for(slots), direction=direction, request=request)
    if not res.candidates:
        raise UserError("A pesquisa não trouxe nenhum tema. Tente de novo ou mude o foco.")
    bridge.progress("Revisor conferindo os temas")
    res, notes = await reviewer.screen_topics(res, refs)
    if not res.candidates:
        raise UserError("O Revisor descartou todos os temas encontrados. Tente de novo ou mude o foco.")
    origin = "request" if request else "weekly"
    batch = f"{origin}-{uuid.uuid4().hex[:8]}"
    db.add_cost("research", batch, costs.current.get().as_dict())
    costs.current.set(costs.Meter())  # já registrado
    ids = []
    for i, cand in enumerate(res.candidates):
        payload = cand.model_dump()
        if refs:
            payload["_refs"] = refs[:12000]
        if notes[i]:
            payload["_review_topic"] = notes[i]
        ids.append(db.add_topic(week_id, payload, "proposed" if i < slots else "backlog", origin, batch, brief))
    if week_id:
        db.update_week(week_id, status="proposing")
    return {"topic_ids": ids[:slots], "notice": claude.notice()}


async def job_research(p: dict) -> dict:
    if p.get("request"):
        return await do_research(slots=1, request=p["request"])
    w = db.get_or_create_week(week_start())
    db.update_week(w["id"], n_posts=max(w["n_posts"] or 0, p["slots"]), direction=p.get("direction"), status="researching")
    return await do_research(slots=p["slots"], week_id=w["id"], direction=p.get("direction"))


async def job_replace(p: dict) -> dict:
    old = db.topic(p["topic_id"])
    if old["batch"] and (nxt := db.next_backlog(old["batch"])):
        db.set_topic_status(nxt["id"], "proposed")
        return {"topic_ids": [nxt["id"]]}
    req = old["origin"] == "request"
    return await do_research(slots=1, week_id=old["week_id"], direction=None if req else old["brief"],
                             request=old["brief"] if req else None)


async def job_direct(p: dict) -> dict:
    old = db.topic(p["topic_id"])
    if old["origin"] == "request":
        base = (old["brief"] or "").split(research.DIRECTION_MARK)[0]
        return await do_research(slots=1, request=base + research.DIRECTION_MARK + p["text"])
    return await do_research(slots=1, week_id=old["week_id"], direction=p["text"])


def done(post_id: int) -> dict:
    db.add_cost("post", post_id, costs.current.get().as_dict())
    costs.current.set(costs.Meter())
    # Guarda o tamanho de publicação de cada peça; os PNGs em 2× não saem desta tarefa
    r = db.post(post_id)["content"]["_render"]
    for f in r["feed"] + r["story"]:
        publisher.to_jpeg(Path(f))
    for f in (r.get("linkedin") or {}).get("images", []):
        publisher.to_jpeg(Path(f), None)
    return {"post_id": post_id, "notice": claude.notice()}


async def job_create(p: dict) -> dict:
    bridge.progress("Planejando o post")
    return done(await content.create(p["topic_id"], p.get("media", "free"), p.get("model"), p.get("draft")))


async def job_submit(p: dict) -> dict:
    topic_id = p.get("topic_id") or db.post(p["post_id"])["topic_id"]
    return done(await content.submit(topic_id, p["content"], p.get("linkedin"), p.get("media", "free"), p.get("model"), p.get("post_id")))


async def job_writing_guide(p: dict) -> dict:
    return {"guide": content.writing_guide(p.get("model"))}


async def job_revise(p: dict) -> dict:
    bridge.progress("Preparando a nova versão")
    return done(await content.revise(p["post_id"], p["text"]))


async def job_captions(p: dict) -> dict:
    bridge.progress("Escrevendo outra legenda")
    await content.new_captions(p["post_id"], p.get("text"))
    db.add_cost("post", p["post_id"], costs.current.get().as_dict())
    costs.current.set(costs.Meter())
    return {"post_id": p["post_id"]}


async def job_layout(p: dict) -> dict:
    bridge.progress("Trocando o layout")
    new = await content.switch_layout(p["post_id"], "free")
    if new == p["post_id"]:
        raise UserError("Só há um modelo de post. Cadastre outro em Marca.")
    return done(new)


async def job_photo(p: dict) -> dict:
    bridge.progress("Trocando a foto")
    new = await content.other_photo(p["post_id"])
    if new is None:
        raise UserError("Não há outra foto entre as opções. Em Pedir ajustes, diga como quer a foto.")
    return done(new)


async def job_own_photo(p: dict) -> dict:
    bridge.progress("Colocando a sua foto na capa")
    new = await content.own_photo(p["post_id"], BRAND_DIR / "assets" / p["file"])
    if new is None:
        raise UserError("Nenhum dos seus modelos de post usa foto na capa.")
    return done(new)


async def job_publish(p: dict) -> dict:
    bridge.progress("Enviando ao Buffer")
    mode = p["mode"]
    when = (datetime.fromisoformat(p["when"]).astimezone(TZ) if mode == "at"
            else publisher.asap() if mode == "now" else publisher.next_slot())
    out = await publisher.publish(p["post_id"], when, now=mode == "now")
    failed = [x["label"] for x in out["posts"] if x.get("error")]
    if failed:
        db.update_post(p["post_id"], status="failed")
    base = datetime.now(TZ) if mode == "now" else when
    return {"post_id": p["post_id"], "failed": failed,
            "check_at": (base + timedelta(minutes=out["stories"] + 4)).isoformat()}


async def job_verify(p: dict) -> dict:
    res = await publisher.verify(p["post_id"])
    out = db.post(p["post_id"])["metricool"]
    by = {r["label"]: r for r in res}
    for x in out["posts"]:
        r = by.get(x["label"], {})
        x.update(status=r.get("status"), link=r.get("link"))
        if r.get("status") == "error":
            x["error"] = r.get("error") or "O Buffer não informou o motivo."
    bad = any(r["status"] == "error" for r in res)
    out["verified"] = all(r["status"] == "sent" for r in res)
    db.update_post(p["post_id"], metricool=out, status="failed" if bad else "published")
    after = datetime.fromisoformat(out["when"]) + timedelta(minutes=out.get("stories", 0) + 4)
    return {"post_id": p["post_id"], "verified": out["verified"], "failed": bad,
            "next": max(after, datetime.now(TZ) + timedelta(minutes=5)).isoformat()}


async def job_retry(p: dict) -> dict:
    bridge.progress("Reenviando o que falhou")
    labels = [r["label"] for r in await publisher.verify(p["post_id"]) if r["status"] == "error"]
    new = await publisher.retry_failed(p["post_id"], labels) if labels else []
    failed = [x["label"] for x in new if x.get("error")]
    db.update_post(p["post_id"], status="failed" if failed else "published")
    out = db.post(p["post_id"])["metricool"]
    when = datetime.fromisoformat(out["when"])
    return {"post_id": p["post_id"], "failed": failed, "check_at": max(
        when + timedelta(minutes=out.get("stories", 0) + 4), datetime.now(TZ) + timedelta(minutes=4)).isoformat()}


async def job_metrics(p: dict) -> dict:
    return {"posts": await metrics.sync()}


async def job_suggest_brand(p: dict) -> dict:
    from . import suggest
    bridge.progress("Lendo seu site e seus arquivos")
    return {"brand": await suggest.brand_from(p.get("url") or "", p.get("text") or "")}


async def job_preview_brand(p: dict) -> dict:
    """Peça de amostra com a marca aplicada: não chama nenhuma API paga."""
    from .render import renderer
    bridge.progress("Montando a prévia da marca")
    c = json.loads((SAMPLE / "post.json").read_text())
    c["_images"] = {str(i): str(SAMPLE / "diagram.png") for i, s in enumerate(c["slides"]) if s["layout"] == "illustration"}
    c["slides"] = [c["slides"][i] for i in (0, 1, 7, 8)]
    c["_images"] = {}
    out, files = cfg.runs_dir / "_preview", []
    looks = [layouts.apply(m) for m in layouts.models()] or [{"instagram": lid} for lid in layouts.rotation("instagram")]
    for i, look in enumerate(looks):
        photo = layouts.get("instagram", look["instagram"])["image"] == "photo"
        r = await renderer.render({**c, "_layout": look}, "", renderer.pick_photos([]) if photo else (None, None), out / str(i))
        files += [str(publisher.to_jpeg(Path(f))) for f in (r["feed"][:1] if files else r["feed"])]
    return {"files": files}


JOBS = {k.removeprefix("job_"): f for k, f in list(globals().items()) if k.startswith("job_")}


AI = {"openai": ("A OpenAI", "da OpenAI"), "deepseek": ("A DeepSeek", "da DeepSeek"), "gemini": ("O Gemini", "do Gemini"),
      "custom": ("A sua IA", "da sua IA")}


def explain(ex: Exception) -> dict:
    """Erro para a tela, sem trechos da resposta do fornecedor (podem trazer parte da chave)."""
    if isinstance(ex, (UserError, publisher.QueueFull, content.NeedsFix)):
        return {"error": str(ex)}
    if isinstance(ex, llm.NoWriter):
        return {"error": "A sua IA é a assinatura do Claude. Peça isso na conversa do Claude, ou escolha outra IA em Conexões."}
    if isinstance(ex, claude.Unavailable):
        if isinstance(ex.__cause__, anthropic.AuthenticationError):
            return {"error": "A Anthropic recusou a chave. Troque-a em Conexões.", "provider": "anthropic"}
        if (claude.problem() or {}).get("kind") == "credit":
            return {"error": "A conta da Anthropic está sem saldo. Recarregue e tente de novo.", "provider": "anthropic"}
        return {"error": "O Claude não respondeu agora. Tente de novo em alguns minutos."}
    prov = cfg.text_provider if cfg.text_provider in AI else "openai"
    name, its = AI[prov]
    if isinstance(ex, openai.AuthenticationError):
        return {"error": f"{name} recusou a chave. Troque-a em Conexões.", "provider": prov}
    if isinstance(ex, openai.APIStatusError) and ex.status_code == 402:
        return {"error": f"A conta {its} está sem saldo. Recarregue e tente de novo.", "provider": prov}
    if isinstance(ex, openai.RateLimitError):
        if "quota" in str(ex).lower() or "billing" in str(ex).lower():
            return {"error": f"A conta {its} está sem saldo. Recarregue e tente de novo.", "provider": prov}
        return {"error": f"{name} limitou os pedidos agora. Tente de novo em alguns minutos."}
    if isinstance(ex, openai.NotFoundError):
        return {"error": f"A conta {its} não tem acesso ao modelo usado."}
    if isinstance(ex, PermissionError) and str(ex) == "buffer":
        return {"error": "O Buffer recusou a chave. Troque-a em Conexões.", "provider": "buffer"}
    if isinstance(ex, RuntimeError) and str(ex).startswith(("Buffer", "Canal não conectado")):
        return {"error": str(ex)[:300]}
    if isinstance(ex, (openai.APIConnectionError, anthropic.APIConnectionError, httpx.TransportError)):
        return {"error": "Um dos serviços não respondeu. Tente de novo."}
    return {"error": "Algo falhou nesta etapa. Tente de novo; se repetir, veja os registros como o README explica."}


async def main() -> int:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    job = json.loads(sys.stdin.readline())
    costs.current.set(costs.Meter())
    # a pessoa parou: cancela o que está em voo e ainda registra o que já foi gasto
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, asyncio.current_task().cancel)
    try:
        result = await JOBS[job["kind"]](job["payload"])
    except asyncio.CancelledError:
        return 1
    except Exception as ex:
        logging.exception("tarefa %s falhou", job["kind"])
        bridge.send(**explain(ex))
        return 1
    finally:
        m = costs.current.get()
        if m.usd:  # gasto que ainda não foi registrado: tarefa que falhou no meio também custou
            db.add_cost("other", job["id"], m.as_dict())
    bridge.send(result=result)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
