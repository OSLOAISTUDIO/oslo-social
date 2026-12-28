"""Prepara o banco e a chave do cofre. Roda a cada início: o que já foi feito não se repete."""
from __future__ import annotations

import os
import secrets
import time
from pathlib import Path
from urllib.parse import quote

import psycopg

SQL = Path(__file__).resolve().parent.parent / "db"


def vault_key(data: Path) -> str:
    """Cifra as chaves dos serviços. Fica fora do banco: uma cópia do banco, sozinha, não abre nenhuma."""
    f = data / "cofre.key"
    if not f.exists():
        data.mkdir(parents=True, exist_ok=True)
        with open(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
            out.write(secrets.token_hex(32))
    return f.read_text().strip()


def prepare(socket: str, data: Path) -> None:
    """Aplica os arquivos de db/ que faltam e deixa os endereços do banco no ambiente do worker."""
    base = f"/postgres?host={quote(socket, safe='')}"
    os.environ["DATABASE_URL"] = f"postgresql://postgres@{base}&options={quote('-c app.key=' + vault_key(data))}"
    os.environ["ENGINE_DATABASE_URL"] = f"postgresql://engine@{base}"
    for wait in (*[1] * 60, 0):  # no primeiro início o banco leva alguns segundos
        try:
            db = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)
            break
        except psycopg.OperationalError:
            if not wait:
                raise
            time.sleep(wait)
    with db:
        db.execute("create table if not exists public.schema_files (name text primary key)")
        done = {r[0] for r in db.execute("select name from public.schema_files").fetchall()}
        for f in sorted(SQL.glob("*.sql")):
            if f.name not in done:
                with db.transaction():
                    db.execute(f.read_text())
                    db.execute("insert into public.schema_files values (%s)", (f.name,))
