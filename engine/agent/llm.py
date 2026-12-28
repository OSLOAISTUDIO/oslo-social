"""Texto com a IA que a empresa escolheu: OpenAI (Responses API), Claude ou qualquer uma compatível com o formato da
OpenAI (DeepSeek, Gemini, outras). Imagens são sempre da OpenAI."""
from __future__ import annotations

import json
import logging
from typing import TypeVar

from openai import AsyncOpenAI, BadRequestError
from pydantic import BaseModel, ValidationError

from . import claude, costs, knowledge, websearch
from .config import cfg

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

_client: AsyncOpenAI | None = None
_text: AsyncOpenAI | None = None


def client() -> AsyncOpenAI:
    """Criado no primeiro uso, para o processo subir mesmo antes de a chave estar configurada."""
    global _client
    if _client is None:
        _client = AsyncOpenAI(api_key=cfg.openai_api_key, timeout=300, max_retries=2)
    return _client


class NoWriter(RuntimeError):
    """A empresa escreve pela assinatura do Claude: aqui não há IA de texto para chamar."""


def enabled() -> bool:
    return cfg.text_provider != "claude_app"


def _json(text: str) -> str:
    """Só o objeto: há modelo que embrulha o JSON em cerca de código ou comenta antes."""
    return text[max(text.find("{"), 0):text.rfind("}") + 1]


async def _chat(instructions: str, prompt: str, schema: type[T], *, web: bool, brand_files: bool, fast: bool, effort: str | None,
                max_tool_rounds: int) -> T:
    """Chat Completions: o formato que os outros fornecedores aceitam. O esquema vai no texto e a resposta é conferida aqui."""
    global _text
    if _text is None:
        _text = AsyncOpenAI(api_key=cfg.text_api_key, base_url=cfg.text_base_url, timeout=300, max_retries=2)
    tools = (websearch.TOOLS if web else []) + (knowledge.TOOLS if brand_files else [])
    handlers = knowledge.HANDLERS | websearch.HANDLERS
    chat_tools = [{"type": "function", "function": {k: t[k] for k in ("name", "description", "parameters")}} for t in tools]
    messages: list = [
        {"role": "system", "content": f"{instructions}\n\n# Formato da resposta\nResponda só com um objeto JSON válido, sem texto em "
                                      f"volta, que siga este JSON Schema:\n{json.dumps(schema.model_json_schema(), ensure_ascii=False)}"},
        {"role": "user", "content": prompt}]
    extra: dict = {}
    if cfg.text_provider == "deepseek":
        extra = {"extra_body": {"thinking": {"type": "disabled" if fast else "enabled"}}}
    elif cfg.text_provider == "gemini":
        extra = {"reasoning_effort": "low" if fast else effort or cfg.reasoning_effort}
    rounds = failures = 0
    while True:
        asking = bool(chat_tools) and rounds < max_tool_rounds and not failures
        kwargs = extra | ({"tools": chat_tools} if asking else {"response_format": {"type": "json_object"}})
        try:
            r = await _text.chat.completions.create(model=cfg.text_model, messages=messages, **kwargs)
        except BadRequestError:
            if asking or cfg.text_provider != "custom":
                raise
            r = await _text.chat.completions.create(model=cfg.text_model, messages=messages)  # servidor sem response_format
        costs.record_chat(cfg.text_provider, cfg.text_model, r.usage)
        msg = r.choices[0].message
        # devolvida inteira: raciocínio e assinaturas do fornecedor precisam voltar junto das ferramentas
        messages.append(msg.model_dump(exclude_none=True))
        if msg.tool_calls and asking:
            rounds += 1
            for call in msg.tool_calls:
                try:
                    out = handlers[call.function.name](json.loads(call.function.arguments))
                    out = out if isinstance(out, str) else await out
                except Exception as e:  # a ferramenta nunca derruba a geração
                    out = f"Erro: {type(e).__name__}"
                log.info("tool %s(%s)", call.function.name, call.function.arguments[:120])
                messages.append({"role": "tool", "tool_call_id": call.id, "content": out})
            if rounds == max_tool_rounds:
                messages.append({"role": "user", "content": "Chega de consultas. Responda agora com o JSON."})
            continue
        try:
            return schema.model_validate_json(_json(msg.content or ""))
        except ValidationError as ex:
            failures += 1
            if failures == 3:
                raise RuntimeError(f"{cfg.text_model} não devolveu o formato pedido: {ex.error_count()} erros") from ex
            errors = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in ex.errors()[:8])
            messages.append({"role": "user", "content": f"O JSON não segue o esquema ({errors}). Devolva o JSON completo corrigido."})


async def structured(
    instructions: str,
    prompt: str,
    schema: type[T],
    *,
    web: bool = False,
    brand_files: bool = False,
    fast: bool = False,
    effort: str | None = None,
    max_tool_rounds: int = 8,
) -> T:
    """Chama o modelo e devolve `schema` preenchido.

    web:        habilita a ferramenta nativa de busca na web (pesquisa de temas e fontes)
    brand_files: habilita busca/leitura dos arquivos da base da marca
    """
    if not enabled():
        raise NoWriter
    if cfg.text_provider == "anthropic":
        return await claude.structured(instructions, prompt, schema, model=cfg.text_model, agent="writer", max_tokens=32000,
                                       effort="low" if fast else effort or cfg.reasoning_effort, search=8 if web else 0,
                                       brand_files=brand_files)
    if cfg.text_provider != "openai":
        return await _chat(instructions, prompt, schema, web=web, brand_files=brand_files, fast=fast, effort=effort,
                           max_tool_rounds=max_tool_rounds)
    tools: list[dict] = []
    if web:
        tools.append({"type": "web_search"})
    if brand_files:
        tools += knowledge.TOOLS

    kwargs: dict = dict(
        model=cfg.model_fast if fast else cfg.model,
        instructions=instructions,
        text_format=schema,
    )
    if tools:
        kwargs["tools"] = tools
    if (effort or cfg.reasoning_effort) and not fast:
        kwargs["reasoning"] = {"effort": effort or cfg.reasoning_effort}

    def meter(r) -> None:
        costs.record(kwargs["model"], r.usage, searches=sum(1 for o in r.output if o.type == "web_search_call"))

    resp = await client().responses.parse(input=prompt, **kwargs)
    meter(resp)
    for k in range(max_tool_rounds):
        calls = [o for o in resp.output if o.type == "function_call"]
        if not calls:
            break
        outputs = []
        for call in calls:
            handler = knowledge.HANDLERS.get(call.name)
            try:
                result = handler(json.loads(call.arguments)) if handler else "Ferramenta desconhecida."
            except Exception as e:  # a ferramenta nunca derruba a geração
                result = f"Erro: {e}"
            log.info("tool %s(%s)", call.name, call.arguments[:120])
            outputs.append({"type": "function_call_output", "call_id": call.call_id, "output": result})
        if k == max_tool_rounds - 1:  # última rodada: sem mais consultas, precisa responder
            kwargs["tool_choice"] = "none"
        resp = await client().responses.parse(input=outputs, previous_response_id=resp.id, **kwargs)
        meter(resp)

    if resp.output_parsed is None:
        raise RuntimeError(f"Modelo não devolveu saída estruturada: {resp.output_text[:500]}")
    return resp.output_parsed


TRANSCRIBE_USD_MIN = 0.0045  # gpt-transcribe, conferido em 2026-12-22


async def transcribe(audio: bytes, filename: str, seconds: int) -> str:
    """Texto de uma mensagem de voz. O nome precisa da extensão: é por ela que a API sabe o formato."""
    # gpt-transcribe usa `languages`; os modelos antigos, `language`
    hint = {"languages": ["pt"]} if cfg.transcribe_model == "gpt-transcribe" else {"language": "pt"}
    r = await client().audio.transcriptions.create(model=cfg.transcribe_model, file=(filename, audio), **hint)
    costs.record_usd("openai", seconds / 60 * TRANSCRIBE_USD_MIN)
    return r.text.strip()


async def generate_image(prompt: str, out_path, *, model: str | None = None, size: str = "1024x1536",
                         quality: str | None = None, reference=None) -> None:
    """Gera imagem com a Images API (fotos com PHOTO_SOURCE=generate; ilustrações com gpt-image-2).

    reference: imagem de estilo enviada junto (endpoint de edição), para o resultado seguir o mesmo
    nível visual; se a API recusar, gera só pelo texto.
    """
    import base64

    kwargs = {"quality": quality} if quality else {}
    model = model or cfg.image_model
    r = None
    if reference is not None:
        try:
            with open(reference, "rb") as ref:
                r = await client().images.edit(model=model, image=ref, prompt=prompt, size=size, **kwargs)
        except Exception as e:
            log.warning("geração com referência de estilo falhou (%s); gerando só pelo texto", e)
            r = None
    if r is None:
        r = await client().images.generate(model=model, prompt=prompt, size=size, **kwargs)
    costs.record(model, getattr(r, "usage", None), image=True)
    out_path.write_bytes(base64.b64decode(r.data[0].b64_json))
