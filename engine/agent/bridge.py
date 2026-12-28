"""Conversa com o worker (stdin/stdout, uma linha JSON por mensagem): progresso e envio de arquivos.
O processo do motor não fala com o Supabase; quando precisa de um endereço público, pede ao worker."""
from __future__ import annotations

import asyncio
import json
import sys

_out = sys.stdout
_lock = asyncio.Lock()


def send(**msg) -> None:
    _out.write(json.dumps(msg, ensure_ascii=False) + "\n")
    _out.flush()


def progress(text: str) -> None:
    send(progress=text)


async def call(op: str, **args):
    async with _lock:
        send(op=op, **args)
        line = await asyncio.to_thread(sys.stdin.readline)
    if not line:
        raise RuntimeError("o worker encerrou a tarefa")
    r = json.loads(line)
    if r.get("error"):
        raise RuntimeError(r["error"])
    return r["result"]
