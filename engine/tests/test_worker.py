"""Ponta a ponta: pessoa no site → fila → worker → processo da empresa → Buffer (simulado). python -m tests.test_worker"""
import json
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="smp-w-", dir="/tmp"))
os.environ.update(STORAGE_DIR=str(TMP / "storage"), WORK_DIR=str(TMP / "work"))
(TMP / "flags").mkdir()

from tests import pg  # noqa: E402
from worker import connections, main as w, storage  # noqa: E402

db = pg.db
w.RUNNER = "tests.fake_run"
connections.run = lambda prov, key: ("ok", None, {"channels": [{"id": "instagram", "service": "instagram", "name": "x", "ok": True}]} if prov == "buffer" else {})
store = w.open_store()
FIX = Path(__file__).parent / "fixtures" / "diagram.png"


class Public:
    """No lugar do Supabase da empresa: uma pasta."""
    box = storage.Local(str(TMP / "internet"))

    def __init__(self, secret):
        assert secret.startswith("supabase-"), secret
    put = lambda self, key, src: self.box.put("m", key, src)  # noqa: E731
    list = lambda self, prefix: self.box.list("m", prefix)  # noqa: E731
    delete = lambda self, keys: self.box.delete("m", keys)  # noqa: E731
    url_of = lambda self, key: f"https://cdn.test/{key}"  # noqa: E731


w.open_public = Public


PROCS = []
_popen = w.subprocess.Popen
w.subprocess.Popen = lambda *a, **k: PROCS.append(_popen(*a, **k)) or PROCS[-1]


def drain():
    while w.work_once(db, store):
        pass


def last(cid):
    return db.execute("select * from public.jobs where company_id = %s and kind <> 'verify' order by id desc limit 1", (cid,)).fetchone()


class A:
    @staticmethod
    def q(sql, *a):
        return db.execute(sql, a).fetchall()


ca = str(A.q("select public.create_company('Empresa A') id")[0]["id"])
for prov in ("openai", "buffer", "supabase"):
    A.q("select public.set_connection(%s,%s,%s)", ca, prov, f"{prov}-{ca}")
act = lambda action, **a: A.q("select public.act(%s,%s,%s)", ca, action, json.dumps(a))  # noqa: E731


A.q("select public.save_company(%s,%s)", ca, json.dumps({
    "brand": {"voice": {"tone": "direto"}, "research": {"subject": "IA nas empresas"}, "pillars": [{"name": "Uso", "desc": "x"}],
              "visual": {"accent": "#112233", "ink": "red;}body{display:none", "font_family": "A\"; } * {"}, "instagram_layouts": ["tipografico", "split"], "linkedin_layouts": ["texto"]},
    "posting": {"networks": ["instagram"], "timezone": "America/Sao_Paulo", "channels": {"instagram": "instagram"}}}))
key = f"{ca}/photo/f.png"
store.put("brand", key, FIX)
A.q("select public.add_asset(%s,'photo',%s,'../../x.png',10)", ca, key)
drain()
assert {r["status"] for r in A.q("select status from public.connections")} == {"ok"}
act("preview_brand")
drain()
j = last(ca)
assert j["status"] == "done" and j["result"]["files"] and all((TMP / "storage/posts" / f).exists() for f in j["result"]["files"]), j
act("suggest_brand", text="Somos uma empresa de teste")
drain()
assert last(ca)["result"]["brand"]["accent"] == "#112233", last(ca)
A.q("select public.finish_onboarding(%s)", ca)
print("onboarding ok: chaves, prévia da marca e sugestão")

# pedido → tema → post
act("request", text="custos de nuvem")
drain()
t = A.q("select * from public.topics where status = 'proposed'")
assert len(t) == 1 and last(ca)["status"] == "done", last(ca)
act("approve_topic", topic_id=t[0]["id"], media="free")
drain()
p = A.q("select * from public.posts")[0]
assert p["status"] == "review" and last(ca)["status"] == "done", last(ca)
assert A.q("select sum(usd) is not null ok from public.costs")[0]["ok"] is not None
files = store.list("posts", f"{ca}/runs")
assert any(f.endswith("-1080.jpg") for f in files) and not any(f.endswith(".png") and "/feed/" in f for f in files), files
assert not (TMP / "work" / ca).exists(), "pasta da empresa limpa depois da tarefa"
act("layout", post_id=p["id"])
drain()
p = A.q("select * from public.posts order by id desc limit 1")[0]
assert p["version"] == 2 and p["status"] == "review", (p["status"], last(ca))
print("criação ok: pedido, tema, post em revisão, troca de layout com arquivos restaurados")

# pedido por referência: texto, e outro post da empresa
act("request", text="Quero falar disso", reference="Texto de referência. " * 3000, ref_post=p["id"])
drain()
assert last(ca)["status"] == "done", last(ca)
brief = A.q("select brief, id from public.topics where status = 'proposed' order by id desc limit 1")[0]
assert brief["brief"].startswith("Quero falar disso\n\nReferência enviada:\n") and "Outro post desta empresa" in brief["brief"]
pg.denied("select public.act(%s,'request','{}')", ca, match="mande uma referência")
print("referência ok: texto longo e outro post")


def halted(kind, **a):
    """Pede, espera o motor chegar na revisão e para."""
    (TMP / "flags/devagar").touch()
    act(kind, **a)
    th = threading.Thread(target=lambda: w.work_once(w.connect(), store))
    th.start()
    while not (TMP / "flags/escrevendo").exists():
        time.sleep(.1)
    act("stop", job_id=last(ca)["id"])
    t0 = time.time()
    th.join()
    assert time.time() - t0 < 12, "parar não espera a etapa terminar"
    (TMP / "flags/devagar").unlink(), (TMP / "flags/escrevendo").unlink()
    j = last(ca)
    assert j["status"] == "canceled" and j["expires_at"], j
    return j


wrote = lambda what="": (TMP / "flags/escritas").read_text().count(what or "\n")  # noqa: E731
j = halted("approve_topic", topic_id=brief["id"], model="Escuro")
assert j["draft"]["stage"] == "texto" and A.q("select usd from public.costs where kind = 'other' order by id desc limit 1")[0]["usd"] == 0.5
n = wrote("novo")
act("keep_draft", job_id=j["id"])
act("resume", job_id=j["id"])
drain()
assert last(ca)["status"] == "done" and wrote("novo") == n, "retomar não escreve de novo"
j = halted("revise", post_id=last(ca)["result"]["post_id"], text="mais curto")
assert A.q("select status from public.posts order by id desc limit 1")[0]["status"] == "review"
act("discard_draft", job_id=j["id"])
assert not A.q("select 1 from public.jobs where id = %s", j["id"])
act("request", text="tema para jogar fora")
act("stop", job_id=last(ca)["id"])  # ainda na fila: para na hora
db.execute("update public.jobs set expires_at = now() where status = 'canceled'")
w.purge(db)
assert not A.q("select 1 from public.jobs where status = 'canceled'")
print("parar ok: gasto registrado, rascunho retomado sem reescrever, excluído e vencido")

# escrita pela assinatura do Claude: guia, recusa com motivo e post pronto, sem IA de texto
A.q("select public.save_company(%s,%s)", ca, json.dumps({"ai": {"text": "claude_app"}}))
pg.denied("select public.act(%s,'request','{\"text\":\"x\"}')", ca, match="assinatura do Claude")
n = wrote()
act("writing_guide")
drain()
assert "JSON Schema" in last(ca)["result"]["guide"], last(ca)
good = {k: v for k, v in json.loads((Path(__file__).parent / "sample_post.json").read_text()).items() if k not in ("pillar", "_nota")}
act("submit", topic={"title": "Do Claude", "pillar": "Uso"}, content={"slides": []})
drain()
assert last(ca)["status"] == "failed" and "Corrija e envie de novo" in last(ca)["error"] and not A.q("select 1 from public.topics where title = 'Do Claude'"), last(ca)
act("submit", topic={"title": "Do Claude", "pillar": "Uso"}, content=good)
drain()
assert last(ca)["status"] == "done", last(ca)
act("submit", post_id=last(ca)["result"]["post_id"], content=good)
drain()
assert last(ca)["status"] == "done" and wrote() == n and A.q("select version from public.posts order by id desc limit 1")[0]["version"] == 2, last(ca)
A.q("select public.save_company(%s,%s)", ca, json.dumps({"ai": {"text": "openai"}}))
print("assinatura do Claude ok")

# falta de saldo: mensagem clara, sem vazar resposta do fornecedor, e o post continua em revisão
(TMP / "flags/sem-saldo").touch()
act("revise", post_id=p["id"], text="mais curto")
drain()
j = last(ca)
assert j["status"] == "failed" and "sem saldo" in j["error"] and "sk-" not in j["error"], j
assert A.q("select status from public.posts where id=%s", p["id"])[0]["status"] == "review"
(TMP / "flags/sem-saldo").unlink()


def post(pid):
    r = A.q("select * from public.posts where id=%s", pid)[0]
    return r | {"metricool": json.loads(r["metricool"] or "null")}


# publicação interrompida no meio: registra o que saiu e continua só o que falta
act("approve_post", post_id=p["id"])
act("publish", post_id=p["id"], mode="now")
(TMP / "flags/cair").touch()
job = w.claim(db)
th = threading.Thread(target=lambda: w.run_engine(w.connect(), store, job))
th.start()
while not (TMP / "flags/travou").exists():
    time.sleep(.1)
w.kill(PROCS[-1])
th.join()
db.execute("update public.jobs set heartbeat = now() - interval '1 hour' where id = %s", (job["id"],))
w.recover(db)
q = post(p["id"])
made = (TMP / "flags/buffer.log").read_text().split()
assert q["status"] == "failed" and len(made) == 2 and [bool(x["id"]) for x in q["metricool"]["posts"]] == [True, True, False, False, False], q["metricool"]
(TMP / "flags/cair").unlink()
assert [f for f in (TMP / "internet").rglob("*.jpg")]
act("retry", post_id=p["id"])
drain()
q = post(p["id"])
assert q["status"] == "published" and len((TMP / "flags/buffer.log").read_text().split()) == 5, (q["metricool"], last(ca))
assert len({x["id"] for x in q["metricool"]["posts"]}) == 5
db.execute("update public.jobs set run_after = now() where kind = 'verify'")
drain()
q = post(p["id"])
assert not [f for f in (TMP / "internet").rglob("*") if f.is_file()] and store.list("posts", f"{ca}/runs"), "no ar: as cópias públicas saem, os originais ficam"
assert q["metricool"]["verified"] and q["metricool"]["posts"][0]["link"], q["metricool"]
print("publicação ok: queda no meio não duplica, reenvio só do que faltou, links conferidos, cópias públicas apagadas")

# ciclo semanal: uma vez por semana, no dia
from datetime import datetime, timedelta  # noqa: E402

now = datetime.now(w.zone({}))
if now.hour < 23:
    db.execute("update public.companies set posting = %s where id = %s", (json.dumps(
        {"weekly": True, "weekly_day": now.weekday(), "weekly_time": f"{now.hour:02d}:00", "per_week": 2}), ca))
    # uma pesquisa manual já abriu a semana: a automática roda do mesmo jeito
    pg.db.execute("insert into public.weeks (company_id, week_start) values (%s, %s) on conflict do nothing", (ca, (now.date() - timedelta(days=now.weekday())).isoformat()))
    w.schedule(db), w.schedule(db)
    assert db.execute("select count(*) n from public.jobs where company_id=%s and kind='research' and payload ? 'weekly'", (ca,)).fetchone()["n"] == 1
    print("ciclo semanal ok")
shutil.rmtree(TMP, ignore_errors=True)
print("TUDO OK: worker")
