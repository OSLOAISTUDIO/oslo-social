"""Uma instalação 1.0 com dados recebe a versão nova: nada se perde e tudo continua editável. python -m tests.test_atualizacao"""
import shutil
import tempfile
from pathlib import Path

from app import database

ALL = database.SQL
old = Path(tempfile.mkdtemp())
shutil.copy(ALL / "001_inicio.sql", old)
database.SQL = old
from tests import pg  # noqa: E402

db = pg.db
cid = str(db.execute("select public.create_company('Empresa antiga') as id").fetchone()["id"])
db.execute("select public.set_connection(%s, 'openai', 'chave-antiga')", (cid,))
db.execute("update public.companies set brand = '{\"instagram_layouts\": [\"split\"]}', onboarded_at = now() where id = %s", (cid,))
db.execute("insert into public.topics (company_id, title, payload, status, created_at) values (%s, 'Tema', '{}', 'proposed', '2026-01-01')", (cid,))
db.execute("insert into public.jobs (company_id, kind, status) values (%s, 'create', 'done')", (cid,))
before = db.execute("select * from public.connections where company_id = %s", (cid,)).fetchone()

database.SQL = ALL
for _ in range(2):  # a segunda vez não repete nada
    database.prepare(str(pg._dir), pg._dir / "data")

c = db.execute("select * from public.companies where id = %s", (cid,)).fetchone()
assert c["brand"] == {"instagram_layouts": ["split"]} and c["ai"] == {} and c["onboarded_at"]
assert db.execute("select * from public.connections where company_id = %s", (cid,)).fetchone() == before
assert db.execute("select count(*) as n from public.topics").fetchone()["n"] == 1
assert db.execute("select cancel, expires_at from public.jobs").fetchone() == {"cancel": False, "expires_at": None}
db.execute("select public.save_company(%s, '{\"ai\": {\"text\": \"deepseek\"}}')", (cid,))
db.execute("select public.set_connection(%s, 'deepseek', 'chave-nova')", (cid,))
print("TUDO OK: atualização")
