"""Regras do banco: uma empresa, chaves cifradas, limites do motor e do Claude, trilha. python -m tests.test_db"""
import json

import psycopg

from app import database
from tests import pg
from tests.pg import db, denied

one = lambda sql, *a: next(iter(db.execute(sql, a).fetchone().values()))  # noqa: E731
c = str(one("select public.create_company('Empresa A')"))
denied("select public.create_company('Outra')", match="já tem uma empresa")
database.prepare(str(pg._dir), pg._dir / "data")  # reiniciar não refaz nem apaga nada
assert one("select count(*) from public.companies") == 1 and (pg._dir / "data" / "cofre.key").stat().st_mode & 0o777 == 0o600
print("empresa ok")

# a chave não aparece no banco e só abre com o arquivo do cofre
db.execute("select public.set_connection(%s,'openai','sk-segredo-da-empresa')", (c,))
raw = db.execute("select secret, last4 from public.connections").fetchone()
assert b"segredo" not in raw["secret"] and raw["last4"] == "resa"
assert one("select public.pgp_sym_decrypt(secret, current_setting('app.key')) from public.connections") == "sk-segredo-da-empresa"
denied("select public.pgp_sym_decrypt(secret, 'outra') from public.connections", match="Wrong key")
denied("select public.set_connection(%s,'openai','curta')", c, match="não parece completa")
db.execute("select public.set_connection(%s,'openai','sk-outra-chave-qualquer')", (c,))
assert one("select count(*) from public.connections") == 1
print("cofre ok")

# o motor grava nas tabelas dele e não chega às chaves
eng = psycopg.connect(pg.ENGINE_URL, autocommit=True)
eng.execute("select set_config('app.company_id', %s, false)", (c,))
t = eng.execute("insert into public.topics (status, title, payload, created_at) values ('proposed','B','{}','2026') returning id").fetchone()[0]
p = eng.execute("insert into public.posts (topic_id, status, content, created_at) values (%s,'review','{}','2026') returning id", (t,)).fetchone()[0]
for sql in ("select * from public.connections", "select * from public.companies", "select * from public.jobs", "delete from public.posts",
            f"select public.set_connection('{c}','openai','sk-123456789')"):
    denied(sql, match="permission denied", on=eng)
print("limites do motor ok")

# arquivos: caminho preso à empresa e ao tipo
denied("select public.add_asset(%s,'photo',%s,'f',1)", c, f"{c}/photo/../../x/1.jpg", match="violates check")
denied("select public.add_asset(%s,'photo',%s,'f',1)", c, f"outra/photo/1.jpg", match="violates check")

# trilha: configuração obrigatória, etapa certa, sem tarefa em dobro
act = lambda a, **k: ("select public.act(%s,%s,%s)", c, a, json.dumps(k))  # noqa: E731
denied(*act("request", text="x"), match="configuração inicial")
denied("select public.finish_onboarding(%s)", c, match="o Buffer e o Supabase")
db.execute("update public.companies set onboarded_at = now()")
denied(*act("publish", post_id=p, mode="now"), match="mudou de etapa")
one(*act("revise", post_id=p, text="mais curto"))
denied(*act("approve_post", post_id=p), match="em andamento")
db.execute("update public.jobs set status='done'")
one(*act("approve_post", post_id=p))
denied(*act("publish", post_id=p, mode="at", when="2020-01-01T00:00:00Z"), match="futuro")
one(*act("publish", post_id=p, mode="now"))
denied(*act("publish", post_id=p, mode="now"), match="em andamento")
one(*act("approve_topic", topic_id=t))
denied(*act("approve_topic", topic_id=t), match="já foi decidido")
print("trilha ok")

# pelo Claude: segue a trilha, mas não mexe em chaves nem marca
db.execute("select set_config('app.via', 'mcp', false)")
for sql in ("select public.set_connection(%s,'openai','sk-outra-chave-qualquer')", "select public.delete_connection(%s,'openai')",
            "select public.save_company(%s,'{\"name\":\"Outro\"}')", "select public.act(%s,'preview_brand')"):
    denied(sql, c, match="no site")
one(*act("request", text="pelo Claude"))
db.execute("select set_config('app.via', '', false)")
print("limites do Claude ok")

db.execute("select public.delete_connection(%s,'openai')", (c,))
assert one("select count(*) from public.connections") == 0
print("TUDO OK: banco")
