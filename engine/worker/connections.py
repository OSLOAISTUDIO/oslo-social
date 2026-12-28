"""Confere a chave de cada fornecedor e lê saldo ou limite quando ele informa. Nunca devolve a resposta crua."""
from __future__ import annotations

import httpx

from .storage import Supabase, split

OPENAI_MODELS = ("gpt-6-luna", "gpt-image-2")


class Refused(Exception):
    pass


def _ok(r: httpx.Response, name: str) -> httpx.Response:
    if r.status_code in (401, 403):
        raise Refused(f"{name} recusou a chave.")
    if r.status_code == 429:
        raise Refused(f"{name} limitou os pedidos agora. Teste de novo em alguns minutos.")
    if r.status_code >= 400:
        raise Refused(f"{name} respondeu com erro {r.status_code}.")
    return r


def _gql(c: httpx.Client, key: str, query: str, variables: dict | None = None) -> dict:
    d = _ok(c.post("https://api.buffer.com", json={"query": query, "variables": variables or {}},
                   headers={"Authorization": f"Bearer {key}"}), "O Buffer").json()
    if d.get("errors"):
        raise Refused("O Buffer recusou a consulta. Confira as permissões da chave.")
    return d["data"]


def check(provider: str, key: str, c: httpx.Client) -> dict:
    bearer = {"Authorization": f"Bearer {key}"}
    if provider == "openai":
        for m in OPENAI_MODELS:
            r = c.get(f"https://api.openai.com/v1/models/{m}", headers=bearer)
            if r.status_code == 404:
                raise Refused(f"A conta da OpenAI não tem acesso ao modelo {m}.")
            _ok(r, "A OpenAI")
        return {}
    if provider == "anthropic":
        _ok(c.get("https://api.anthropic.com/v1/models?limit=1",
                  headers={"x-api-key": key, "anthropic-version": "2023-06-01"}), "A Anthropic")
        return {}
    if provider == "buffer":
        chans = []
        for org in _gql(c, key, "{ account { organizations { id name } } }")["account"]["organizations"]:
            for ch in _gql(c, key, "query($i: ChannelsInput!) { channels(input: $i) { id service name isLocked isDisconnected } }",
                           {"i": {"organizationId": org["id"]}})["channels"]:
                chans.append({"id": ch["id"], "service": ch["service"], "name": ch["name"],
                              "ok": not (ch["isLocked"] or ch["isDisconnected"])})
        if not any(x["ok"] and x["service"] in ("instagram", "linkedin") for x in chans):
            raise Refused("A chave funciona, mas não há Instagram nem LinkedIn ativo nesse Buffer.")
        return {"channels": chans}
    if provider == "supabase":
        try:
            site, secret = split(key)
        except ValueError:
            raise Refused("Confira o endereço do projeto: ele tem o formato https://abc.supabase.co.") from None
        head = {"apikey": secret, "Authorization": f"Bearer {secret}"}
        r = c.get(f"{site}/storage/v1/bucket", headers=head)
        if r.status_code == 400:  # é assim que o Storage responde a uma chave inválida
            raise Refused("O Supabase recusou a chave. Use a secret key, não a publishable.")
        bucket = next((b for b in _ok(r, "O Supabase").json() if b["id"] == Supabase.BUCKET), None)
        if bucket is None:
            r = c.post(f"{site}/storage/v1/bucket", headers=head, json={"id": Supabase.BUCKET, "name": Supabase.BUCKET, "public": True})
            if r.status_code in (400, 401, 403):  # a publishable lista (vazio), mas não cria
                raise Refused("Essa chave não pode criar a pasta das imagens. Use a secret key, não a publishable.")
            _ok(r, "O Supabase")
        elif not bucket["public"]:
            raise Refused(f"O bucket {Supabase.BUCKET} existe, mas é privado. Marque como público no Supabase.")
        return {}
    if provider == "apify":
        d = _ok(c.get("https://api.apify.com/v2/users/me/limits", headers=bearer), "O Apify").json()["data"]
        return {"used_usd": d["current"].get("monthlyUsageUsd"), "limit_usd": d["limits"].get("maxMonthlyUsageUsd")}
    if provider == "pexels":
        _ok(c.get("https://api.pexels.com/v1/search", params={"query": "office", "per_page": 1},
                  headers={"Authorization": key}), "O Pexels")
        return {}
    if provider == "runway":
        d = _ok(c.get("https://api.dev.runwayml.com/v1/organization",
                      headers={**bearer, "X-Runway-Version": "2024-11-06"}), "O Runway").json()
        return {"credits": d.get("creditBalance")}
    raise Refused("Fornecedor desconhecido.")


def run(provider: str, key: str) -> tuple[str, str | None, dict]:
    """(status, mensagem, informações)."""
    try:
        with httpx.Client(timeout=30) as c:
            return "ok", None, check(provider, key, c)
    except Refused as ex:
        return "error", str(ex), {}
    except (httpx.HTTPError, KeyError, ValueError):
        return "error", "Não foi possível falar com o serviço. Teste de novo.", {}
