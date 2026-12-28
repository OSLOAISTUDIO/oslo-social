"""Worker: pega tarefas da fila e abre um processo separado por tarefa.

O motor (agent.run_job) recebe um ambiente novo, só com a marca, as chaves de que precisa e um usuário do banco que
enxerga apenas as tabelas dele."""
from __future__ import annotations

import json
import os
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from . import brandpkg, connections
from .storage import Local, Supabase

ENGINE = Path(__file__).resolve().parent.parent
WORK = Path(os.getenv("WORK_DIR", "/data/work"))  # precisa ser fixo: os caminhos ficam gravados nos posts
PARALLEL = int(os.getenv("WORKER_PARALLEL", "2"))  # a segunda só confere chaves enquanto um post é criado
TIMEOUT_S = int(os.getenv("JOB_TIMEOUT_S", "2700"))
STALE = "3 minutes"
KEYS = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "buffer": "BUFFER_API_KEY",
        "apify": "APIFY_TOKEN", "pexels": "PEXELS_API_KEY", "runway": "RUNWAY_API_KEY", "higgsfield": "HIGGSFIELD_API_KEY",
        "deepseek": "DEEPSEEK_API_KEY"}
# IA dos textos: (nome na mensagem, endereço, modelo). custom traz endereço e modelo junto da chave.
WRITERS = {"openai": ("a OpenAI", "", ""), "anthropic": ("a Anthropic", "", "claude-sonnet-5-6"),
           "deepseek": ("a DeepSeek", "https://api.deepseek.com", "deepseek-flash"),
           "gemini": ("o Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-helium"),
           "custom": ("a sua IA", "", "")}
PIECES = {"feed", "storie", "linkedin"}  # nestas pastas só o JPEG é guardado
DAYS = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")
RUNNER = "agent.run_job"
stop = threading.Event()
running: dict[int, subprocess.Popen] = {}  # tarefa → processo, para quem recebe o pedido de parar


def open_store() -> Local:
    return Local(os.environ["STORAGE_DIR"])


open_public = Supabase


def connect() -> psycopg.Connection:
    return psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, row_factory=dict_row, prepare_threshold=None)


# ---------- fila ----------

def claim(db: psycopg.Connection) -> dict | None:
    """Conferir uma chave não espera: roda mesmo com um post sendo criado."""
    try:
        return db.execute("""
            update public.jobs set status = 'running', heartbeat = now(), attempts = attempts + 1, error = null
            where id = (
              select j.id from public.jobs j
              where j.status = 'queued' and j.run_after <= now()
                and (j.kind = 'check_connection' or not exists (select 1 from public.jobs r where r.company_id = j.company_id
                     and r.status = 'running' and r.kind <> 'check_connection'))
              order by j.kind = 'check_connection' desc, j.run_after, j.id limit 1 for update of j skip locked)
            returning *""").fetchone()
    except psycopg.errors.UniqueViolation:  # outra tarefa pesada começou no mesmo instante
        return None


def finish(db, job: dict, result: dict | None = None, error: str | None = None) -> None:
    db.execute("update public.jobs set draft = null, status = %s, result = %s, error = %s, progress = null, finished_at = now() where id = %s",
               ("failed" if error else "done", Jsonb(result or {}), error, job["id"]))
    if error:
        rollback(db, job)


def rollback(db, job: dict) -> None:
    """Devolve o tema ou o post à etapa em que a pessoa consegue agir de novo."""
    p, c = job["payload"], job["company_id"]
    if job["kind"] == "submit" and "topic_id" in p:  # quem escreveu corrige e envia de novo, com outro tema
        db.execute("""delete from public.topics t where id = %s and company_id = %s
                      and not exists (select 1 from public.posts p where p.topic_id = t.id)""", (p["topic_id"], c))
    if job["kind"] in ("create", "replace", "direct"):
        db.execute("""update public.topics t set status = 'proposed' where id = %s and company_id = %s
                      and not exists (select 1 from public.posts p where p.topic_id = t.id)""", (p["topic_id"], c))
    elif job["kind"] in ("publish", "retry"):
        # Algo já saiu para o Buffer: a pessoa vê o que falta. Nada saiu: o post continua aprovado.
        db.execute("""update public.posts set status = 'failed' where id = %s and company_id = %s
                      and metricool is not null and status in ('approved', 'published')""", (p["post_id"], c))


def halt(db, job: dict) -> None:
    """A pessoa parou: o que já foi escrito espera 30 minutos pela decisão dela."""
    db.execute("""update public.jobs set status = 'canceled', progress = null, error = null, finished_at = now(),
                  expires_at = now() + interval '30 minutes' where id = %s""", (job["id"],))


def undo(db, job: dict, last: int) -> None:
    """Tarefa que não terminou não deixa versão pela metade: sai o que ela criou e o post de origem volta à revisão."""
    p, c = job["payload"], job["company_id"]
    topic = p.get("topic_id") or (db.execute("select topic_id from public.posts where id = %s and company_id = %s", (p.get("post_id"), c)).fetchone() or {}).get("topic_id")
    if topic and db.execute("delete from public.posts where company_id = %s and topic_id = %s and id > %s", (c, topic, last)).rowcount and p.get("post_id"):
        db.execute("update public.posts set status = 'review' where id = %s and company_id = %s", (p["post_id"], c))


def purge(db) -> None:
    """Rascunho sem resposta, ou guardado, some do banco quando o prazo acaba."""
    db.execute("select private.drop_draft(id) from public.jobs where status = 'canceled' and expires_at < now()")


def recover(db) -> None:
    """Tarefa de um worker que caiu: volta para a fila uma vez, menos publicação, que poderia sair em dobro."""
    for job in db.execute(f"select * from public.jobs where status = 'running' and heartbeat < now() - interval '{STALE}'").fetchall():
        if job["cancel"]:
            halt(db, job)
        elif job["kind"] in ("publish", "retry"):
            finish(db, job, error="O envio foi interrompido. Confira no Buffer o que saiu antes de continuar.")
        elif job["attempts"] >= 2:
            finish(db, job, error="A tarefa foi interrompida duas vezes. Tente de novo.")
        else:
            db.execute("update public.jobs set status = 'queued' where id = %s and status = 'running'", (job["id"],))


def add_job(db, company, kind: str, ref: str | None, payload: dict, after=None) -> None:
    db.execute("""insert into public.jobs (company_id, kind, ref, payload, run_after) values (%s,%s,%s,%s,coalesce(%s, now()))
                  on conflict do nothing""", (company, kind, ref, Jsonb(payload), after))


# ---------- agenda ----------

def zone(posting: dict) -> ZoneInfo:
    try:
        return ZoneInfo(posting.get("timezone") or "America/Sao_Paulo")
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("America/Sao_Paulo")


def schedule(db) -> None:
    """Ciclo semanal (quando a empresa ligou) e métricas diárias."""
    for c in db.execute("select id, posting, ai from public.companies where onboarded_at is not null").fetchall():
        p = c["posting"] or {}
        now = datetime.now(zone(p))
        monday = now.date() - timedelta(days=now.weekday())
        if p.get("weekly") and c["ai"].get("text") != "claude_app":  # sem IA própria não há quem pesquise sozinho
            hour, minute = clock(p.get("weekly_time"), "09:00")
            due = datetime(monday.year, monday.month, monday.day, hour, minute, tzinfo=now.tzinfo) + timedelta(days=min(max(int(p.get("weekly_day") or 0), 0), 6))
            # só no próprio dia: ligar o ciclo na quinta não dispara a pesquisa de segunda
            # a marca é a própria tarefa: a linha em weeks também nasce de um pedido manual
            if due <= now < due + timedelta(hours=12) and not db.execute(
                    "select 1 from public.jobs where company_id = %s and kind = 'research' and payload->>'weekly' = %s",
                    (c["id"], monday.isoformat())).fetchone():
                add_job(db, c["id"], "research", "research", {"slots": min(max(int(p.get("per_week") or 1), 1), 5), "weekly": monday.isoformat()})
        if now.hour >= 6 and not db.execute("""select 1 from public.jobs where company_id = %s and kind = 'metrics'
                and created_at > now() - interval '23 hours'""", (c["id"],)).fetchone() and db.execute(
                "select 1 from public.posts where company_id = %s and status = 'published' limit 1", (c["id"],)).fetchone():
            add_job(db, c["id"], "metrics", "metrics", {})


def clock(v, default: str) -> tuple[int, int]:
    try:
        t = datetime.strptime(str(v or default), "%H:%M")
    except ValueError:
        t = datetime.strptime(default, "%H:%M")
    return t.hour, t.minute


# ---------- execução ----------

def child_env(company: dict, keys: dict[str, str], root: Path) -> dict[str, str]:
    p = company["posting"] or {}
    nets = [n for n in (p.get("networks") or []) if n in ("instagram", "linkedin")] or ["instagram"]
    slots = [f"{d} {h:02d}:{m:02d}" for s in (p.get("slots") or [])[:14] if isinstance(s, dict) and (d := s.get("day")) in DAYS
             for h, m in [clock(s.get("time"), "10:00")]] or ["TUE 10:00", "THU 10:00"]
    chans = p.get("channels") or {}
    ai = company["ai"].get("text") or "openai"
    _, url, model = WRITERS.get(ai, ("", "", ""))
    secret = keys.get(ai, "")
    if ai == "custom" and secret:
        url, model, secret = connections.custom(secret)
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "PLAYWRIGHT_BROWSERS_PATH", "SSL_CERT_FILE") if k in os.environ}
    return env | {
        "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1", "DATABASE_URL": os.environ["ENGINE_DATABASE_URL"], "COMPANY_ID": str(company["id"]),
        "BRAND": "empresa", "BRAND_DIR": str(root / "brand"), "DATA_DIR": str(root / "data"), "TZ": str(zone(p)), "TIMEZONE": str(zone(p)),
        "PUBLISH_NETWORKS": ",".join(nets), "POST_SLOTS": ",".join(slots), "PUBLISH_STORIES": "false" if p.get("stories") is False else "true",
        "BUFFER_QUEUE_LIMIT": "0" if p.get("buffer_paid") else "10",
        "BUFFER_INSTAGRAM_CHANNEL_ID": str(chans.get("instagram") or ""), "BUFFER_LINKEDIN_CHANNEL_ID": str(chans.get("linkedin") or ""),
        "TEXT_PROVIDER": ai, "TEXT_BASE_URL": url, "TEXT_MODEL": model, "TEXT_API_KEY": secret,
        **{KEYS[k]: v for k, v in keys.items() if k in KEYS},
    }


def load_keys(db, company_id) -> dict[str, str]:
    return {r["provider"]: r["secret"] for r in db.execute(
        """select provider, public.pgp_sym_decrypt(secret, current_setting('app.key')) as secret from public.connections
           where company_id = %s and status <> 'error'""", (company_id,)).fetchall()}


def inside(path: Path, root: Path) -> bool:
    return path.resolve().is_relative_to(root.resolve())


def restore(db, store, job: dict, data: Path) -> None:
    """Traz os arquivos do tema do post: uma revisão reaproveita fotos e ilustração; a publicação usa as peças."""
    pid = job["payload"].get("post_id")
    if not pid or job["kind"] in ("verify", "captions"):
        return
    r = db.execute("select render_dir from public.posts where id = %s and company_id = %s", (pid, job["company_id"])).fetchone()
    folder = Path(r["render_dir"]).parent.relative_to(data)
    for key in store.list("posts", f"{job['company_id']}/{folder}"):
        store.get("posts", key, data / key.split("/", 1)[1])


def save(store, job: dict, data: Path, since: float) -> None:
    for f in (data / "runs").rglob("*"):
        rel = f.relative_to(data)
        if not f.is_file() or f.is_symlink() or f.stat().st_mtime < since or f.suffix == ".html" or "photo-candidates" in rel.parts:
            continue
        if f.suffix == ".png" and f.parent.name in PIECES:
            continue
        store.put("posts", f"{job['company_id']}/{rel}", f)


def run_engine(db, store, job: dict) -> tuple[dict | None, str | None]:
    company = db.execute("select * from public.companies where id = %s", (job["company_id"],)).fetchone()
    assets = db.execute("select id::text, kind, path, name from public.assets where company_id = %s", (company["id"],)).fetchall()
    keys = load_keys(db, company["id"])
    ai = company["ai"].get("text") or "openai"
    need = {"publish": "buffer", "retry": "buffer", "verify": "buffer", "metrics": "buffer", "preview_brand": None, "submit": None,
            "writing_guide": None}.get(job["kind"], ai if ai in WRITERS else None)
    if need and need not in keys:
        return None, f"Conecte {'o Buffer' if need == 'buffer' else WRITERS[need][0]} em Conexões para continuar."
    if job["kind"] in ("publish", "retry") and "supabase" not in keys:
        return None, "Conecte o Supabase em Conexões para continuar. O Buffer busca as imagens lá."
    root = WORK / str(company["id"])
    shutil.rmtree(root, ignore_errors=True)
    data = root / "data"
    (data / "runs").mkdir(parents=True)
    proc = None
    last = db.execute("select coalesce(max(id), 0) as id from public.posts where company_id = %s", (company["id"],)).fetchone()["id"]
    try:
        brandpkg.write(company, assets, root / "brand", lambda key, dest: store.get("brand", key, dest))
        restore(db, store, job, data)
        payload = dict(job["payload"])
        if payload.get("asset_id"):
            a = next((a for a in assets if a["id"] == payload["asset_id"]), None)
            if not a:
                return None, "Essa foto foi removida."
            payload["file"] = brandpkg.asset_path(a)
        if job["kind"] == "create" and job["draft"]:
            payload["draft"] = job["draft"]
        since = time.time() - 1
        proc = subprocess.Popen([sys.executable, "-m", RUNNER], cwd=ENGINE, env=child_env(company, keys, root), text=True,
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, start_new_session=True)
        running[job["id"]] = proc
        proc.stdin.write(json.dumps({"id": job["id"], "kind": job["kind"], "payload": payload}, default=str) + "\n")
        proc.stdin.flush()
        timed_out = threading.Event()
        timer = threading.Timer(TIMEOUT_S, lambda: (timed_out.set(), kill(proc)))
        timer.start()
        result = error = None
        token = secrets.token_hex(8)
        for line in proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:  # print solto de alguma biblioteca
                continue
            if "progress" in msg:
                db.execute("update public.jobs set progress = %s where id = %s", (msg["progress"], job["id"]))
            elif "draft" in msg:
                db.execute("update public.jobs set draft = %s where id = %s", (Jsonb(msg["draft"]), job["id"]))
            elif msg.get("op") == "upload":
                reply = {}
                try:
                    src = Path(msg["path"])
                    if not inside(src, data):
                        raise ValueError("fora da pasta da tarefa")
                    key = f"{company['id']}/{token}/{Path(msg['key']).name}"
                    if "/storie/" in msg["key"]:
                        key = f"{company['id']}/{token}/s-{Path(msg['key']).name}"
                    # antes de enviar: é por aqui que as cópias públicas são achadas para apagar depois
                    db.execute("update public.jobs set payload = payload || %s where id = %s", (Jsonb({"media": token}), job["id"]))
                    public = open_public(keys["supabase"])
                    public.put(key, src)
                    reply["result"] = public.url_of(key)
                except Exception:
                    traceback.print_exc()
                    reply["error"] = "Não foi possível enviar um arquivo."
                proc.stdin.write(json.dumps(reply) + "\n")
                proc.stdin.flush()
            elif "error" in msg:
                error = msg["error"]
                if msg.get("provider"):
                    db.execute("update public.connections set status = 'error', message = %s where company_id = %s and provider = %s",
                               (error, company["id"], msg["provider"]))
            elif "result" in msg:
                result = msg["result"]
        proc.wait()
        timer.cancel()
        if result is None and job["kind"] in ("create", "submit", "revise", "layout", "photo", "own_photo"):
            undo(db, job, last)
        if timed_out.is_set():
            return None, "A tarefa passou do tempo limite. Tente de novo."
        if result is None:
            return None, error or "A tarefa parou antes de terminar. Tente de novo."
        save(store, job, data, since)
        if "files" in result:
            result["files"] = [f"{company['id']}/{Path(f).relative_to(data)}" for f in result["files"]]
        return result, None
    finally:
        running.pop(job["id"], None)
        if proc:
            kill(proc)
        shutil.rmtree(root, ignore_errors=True)


def kill(proc) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)  # leva junto o Chromium e o ffmpeg
    except (ProcessLookupError, PermissionError):  # o grupo já acabou (o macOS responde com o segundo)
        pass


def clean_public(db, job: dict) -> None:
    """Post no ar: as cópias na internet já cumpriram o papel. Os originais continuam neste computador."""
    try:
        public = open_public(load_keys(db, job["company_id"])["supabase"])
        for r in db.execute("select distinct payload->>'media' as m from public.jobs where company_id = %s and ref = %s and payload ? 'media'",
                            (job["company_id"], job["ref"])).fetchall():
            public.delete(public.list(f"{job['company_id']}/{r['m']}"))
    except Exception:  # sobra um arquivo no bucket; o post está certo
        traceback.print_exc()


def execute(db, store, job: dict) -> None:
    kind = job["kind"]
    if kind == "check_connection":
        prov = job["payload"]["provider"]
        r = db.execute("""select public.pgp_sym_decrypt(secret, current_setting('app.key')) as secret from public.connections
                          where company_id = %s and provider = %s""", (job["company_id"], prov)).fetchone()
        if r:
            status, message, info = connections.run(prov, r["secret"])
            db.execute("""update public.connections set status = %s, message = %s, info = %s, checked_at = now()
                          where company_id = %s and provider = %s""", (status, message, Jsonb(info), job["company_id"], prov))
        return finish(db, job, {})
    result, error = run_engine(db, store, job)
    # terminou antes de o pedido de parar chegar: vale o que ficou pronto
    if result is None and db.execute("select cancel from public.jobs where id = %s", (job["id"],)).fetchone()["cancel"]:
        return halt(db, job)
    finish(db, job, result, error)
    if result and result.get("check_at"):
        add_job(db, job["company_id"], "verify", f"post:{job['payload']['post_id']}",
                {"post_id": job["payload"]["post_id"], "try": 1}, result["check_at"])
    tries = job["payload"].get("try", 0)  # conferência pedida na tela não conta como tentativa
    if kind == "verify" and result and not result["verified"] and not result["failed"] and tries < 6:
        add_job(db, job["company_id"], "verify", job["ref"], {**job["payload"], "try": tries + 1}, result["next"])
    if kind == "verify" and result and result["verified"]:
        clean_public(db, job)


def beat(job_id: int, done: threading.Event) -> None:
    """Sinal de vida da tarefa e ouvido do botão Parar."""
    db, asked = connect(), 0.0
    while not done.wait(2):
        try:
            j = db.execute("update public.jobs set heartbeat = now() where id = %s returning cancel", (job_id,)).fetchone()
            proc = running.get(job_id)
            if j and j["cancel"] and proc:
                if not asked:
                    asked = time.monotonic()
                    proc.terminate()  # o motor cancela o que está em voo e registra o gasto
                elif time.monotonic() - asked > 10:
                    kill(proc)
        except psycopg.Error:
            try:
                db = connect()
            except psycopg.Error:
                pass
    db.close()


def work_once(db, store) -> bool:
    job = claim(db)
    if not job:
        return False
    print(f"tarefa {job['id']} {job['kind']}", flush=True)
    done = threading.Event()
    threading.Thread(target=beat, args=(job["id"], done), daemon=True).start()
    try:
        execute(db, store, job)
    except Exception:
        traceback.print_exc()
        finish(db, job, error="Algo falhou nesta etapa. Tente de novo.")
    finally:
        done.set()
    return True


def loop() -> None:
    while not stop.is_set():
        try:
            with connect() as db:
                store = open_store()
                while not stop.is_set():
                    if not work_once(db, store):
                        stop.wait(3)
        except Exception:  # banco fora do ar: espera e volta
            traceback.print_exc()
            stop.wait(10)


def main() -> None:
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_: stop.set())
    threads = [threading.Thread(target=loop) for _ in range(PARALLEL)]
    for t in threads:
        t.start()
    while not stop.is_set():
        try:
            with connect() as db:
                while not stop.is_set():
                    recover(db)
                    purge(db)
                    schedule(db)
                    stop.wait(60)
        except Exception:
            traceback.print_exc()
            stop.wait(10)
    for t in threads:
        t.join()
