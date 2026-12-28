"""Postgres temporário, preparado do mesmo jeito que o do app. Precisa de initdb e pg_ctl no PATH."""
import atexit
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import psycopg

from app import database

HERE = Path(__file__).parent
ENV = {**os.environ, "LC_ALL": "C"}  # sem locale válido o Postgres não sobe no macOS
_dir = Path(tempfile.mkdtemp(prefix="smp-", dir="/tmp"))  # caminho curto: o socket do Postgres tem limite de tamanho
subprocess.run(["initdb", "-D", _dir / "db", "-U", "postgres", "-A", "trust", "--locale=C", "-E", "UTF8"], check=True, capture_output=True, env=ENV)
subprocess.run(["pg_ctl", "-D", _dir / "db", "-w", "-l", _dir / "log", "-o", f"-c listen_addresses='' -k {_dir} -F", "start"],
               check=True, capture_output=True, env=ENV)


@atexit.register
def _stop():
    subprocess.run(["pg_ctl", "-D", _dir / "db", "-m", "immediate", "stop"], capture_output=True)
    shutil.rmtree(_dir, ignore_errors=True)


database.prepare(str(_dir), _dir / "data")
from worker import main as worker  # noqa: E402

db = worker.connect()
ENGINE_URL = os.environ["ENGINE_DATABASE_URL"]


def denied(sql, *a, match: str = "", on=db) -> None:
    try:
        on.execute(sql, a)
    except psycopg.Error as ex:
        assert match in str(ex), str(ex)
        return
    raise AssertionError(f"deveria ser recusado: {sql} {a}")


def engine_env(name="Empresa de teste") -> str:
    """Prepara este processo para importar `agent` direto, como o processo de uma empresa."""
    cid = str(db.execute("select public.create_company(%s) as id", (name,)).fetchone()["id"])
    os.environ.update(DATABASE_URL=ENGINE_URL, COMPANY_ID=cid)
    return cid


UPLOADS: list[str] = []


def fake_upload() -> None:
    """No lugar do worker: responde ao pedido de envio com um endereço público de mentira."""
    from agent import bridge

    async def call(op, path, key):
        assert op == "upload" and Path(path).is_file(), path
        UPLOADS.append(key)
        return f"https://cdn.test/{key}"
    bridge.call = call
