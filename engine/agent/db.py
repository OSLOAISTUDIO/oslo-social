"""Estado no Postgres: semanas, temas, posts e custos da empresa desta tarefa (esquema em supabase/migrations)."""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any

import psycopg
from psycopg.rows import dict_row

_conn: psycopg.Connection | None = None


def conn() -> psycopg.Connection:
    """Uma conexão por processo, com a empresa fixada: o RLS limita cada consulta às linhas dela."""
    global _conn
    if _conn is None or _conn.closed:
        _conn = psycopg.connect(os.environ["DATABASE_URL"], autocommit=True, row_factory=dict_row, prepare_threshold=None)
        _conn.execute("SELECT set_config('app.company_id', %s, false)", (os.environ["COMPANY_ID"],))
    return _conn


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def row(sql: str, *args: Any) -> dict | None:
    return conn().execute(sql.replace("?", "%s"), args).fetchone()


def rows(sql: str, *args: Any) -> list[dict]:
    return conn().execute(sql.replace("?", "%s"), args).fetchall()


def execute(sql: str, *args: Any) -> None:
    conn().execute(sql.replace("?", "%s"), args)


def insert(sql: str, *args: Any) -> int:
    return row(sql + " RETURNING id", *args)["id"]


# ---------- semanas ----------

def get_or_create_week(week_start: str) -> dict:
    w = row("SELECT * FROM weeks WHERE week_start = ?", week_start)
    if w:
        return w
    execute("INSERT INTO weeks (week_start) VALUES (?)", week_start)
    return row("SELECT * FROM weeks WHERE week_start = ?", week_start)


def update_week(week_id: int, **fields: Any) -> None:
    sets = ", ".join(f"{k} = ?" for k in fields)
    execute(f"UPDATE weeks SET {sets} WHERE id = ?", *fields.values(), week_id)


# ---------- temas ----------

def add_topic(week_id: int | None, payload: dict, status: str, origin: str = "weekly",
              batch: str | None = None, brief: str | None = None) -> int:
    return insert(
        "INSERT INTO topics (week_id, origin, batch, brief, status, title, payload, created_at) VALUES (?,?,?,?,?,?,?,?)",
        week_id, origin, batch, brief, status, payload["title"], json.dumps(payload, ensure_ascii=False), now(),
    )


def next_backlog(batch: str) -> dict | None:
    r = row("SELECT id FROM topics WHERE batch = ? AND status = 'backlog' ORDER BY id LIMIT 1", batch)
    return topic(r["id"]) if r else None


def topic(topic_id: int) -> dict:
    t = row("SELECT * FROM topics WHERE id = ?", topic_id)
    t["payload"] = json.loads(t["payload"])
    return t


def set_topic_status(topic_id: int, status: str) -> None:
    execute("UPDATE topics SET status = ? WHERE id = ?", status, topic_id)


def week_topics(week_id: int, status: str | None = None) -> list[dict]:
    if status:
        rs = rows("SELECT * FROM topics WHERE week_id = ? AND status = ? ORDER BY id", week_id, status)
    else:
        rs = rows("SELECT * FROM topics WHERE week_id = ? ORDER BY id", week_id)
    for r in rs:
        r["payload"] = json.loads(r["payload"])
    return rs


def recent_titles(limit: int = 40) -> list[str]:
    """Temas já aprovados ou propostos recentemente, para evitar repetição."""
    rs = rows("SELECT title, status FROM topics ORDER BY id DESC LIMIT ?", limit)
    return [f"{r['title']} ({r['status']})" for r in rs]


# ---------- posts ----------

def add_post(topic_id: int, content: dict, render_dir: str, photos: list[str], version: int = 1) -> int:
    return insert(
        "INSERT INTO posts (topic_id, version, status, content, render_dir, photos, created_at) VALUES (?,?,?,?,?,?,?)",
        topic_id, version, "review", json.dumps(content, ensure_ascii=False), render_dir, json.dumps(photos), now(),
    )


def post(post_id: int) -> dict:
    p = row("SELECT * FROM posts WHERE id = ?", post_id)
    p["content"] = json.loads(p["content"])
    p["photos"] = json.loads(p["photos"] or "[]")
    p["metricool"] = json.loads(p["metricool"]) if p.get("metricool") else {}  # registro da publicação
    return p


def update_post(post_id: int, **fields: Any) -> None:
    for k, v in fields.items():
        if isinstance(v, (dict, list)):
            fields[k] = json.dumps(v, ensure_ascii=False)
    sets = ", ".join(f"{k} = ?" for k in fields)
    execute(f"UPDATE posts SET {sets} WHERE id = ?", *fields.values(), post_id)


def recent_photos(limit: int = 6) -> list[str]:
    out: list[str] = []
    for r in rows("SELECT photos FROM posts ORDER BY id DESC LIMIT ?", limit):
        out += json.loads(r["photos"] or "[]")
    return out


def save_metrics(post_id: int, data: dict) -> None:
    execute("INSERT INTO metrics (post_id, data, updated_at) VALUES (?,?,?) "
            "ON CONFLICT (post_id) DO UPDATE SET data = excluded.data, updated_at = excluded.updated_at",
            post_id, json.dumps(data, ensure_ascii=False), now())


def week_published_count(week_id: int) -> int:
    r = row(
        "SELECT COUNT(*) AS n FROM posts p JOIN topics t ON t.id = p.topic_id "
        "WHERE t.week_id = ? AND p.status IN ('approved','published')", week_id,
    )
    return r["n"] if r else 0


# ---------- custos da OpenAI ----------

def add_cost(kind: str, ref, detail: dict) -> None:
    execute("INSERT INTO costs (kind, ref, usd, detail, created_at) VALUES (?,?,?,?,?)",
            kind, str(ref), detail["usd"], json.dumps(detail), now())


def cost(kind: str, ref) -> float:
    r = row("SELECT COALESCE(SUM(usd), 0) AS v FROM costs WHERE kind = ? AND ref = ?", kind, str(ref))
    return r["v"] if r else 0.0


def topic_posts_cost(topic_id: int) -> float:
    r = row("SELECT COALESCE(SUM(c.usd), 0) AS v FROM costs c JOIN posts p ON c.kind = 'post' AND c.ref = CAST(p.id AS TEXT) "
            "WHERE p.topic_id = ?", topic_id)
    return r["v"] if r else 0.0


def cost_since(iso_date: str) -> float:
    r = row("SELECT COALESCE(SUM(usd), 0) AS v FROM costs WHERE created_at >= ?", iso_date)
    return r["v"] if r else 0.0


def _split(sql: str, *args) -> dict[str, float]:
    """Soma o custo por agente (openai, reviewer, video) das linhas de custo selecionadas.
    Registros antigos, sem a divisão, contam como OpenAI."""
    out: dict[str, float] = {}
    for r in rows(sql, *args):
        det = json.loads(r["detail"] or "{}")
        agents = det.get("agents") or {"openai": r["usd"]}
        for k, v in agents.items():
            out[k] = out.get(k, 0.0) + v
    return out


def cost_split(kind: str, ref) -> dict[str, float]:
    return _split("SELECT usd, detail FROM costs WHERE kind = ? AND ref = ?", kind, str(ref))


def topic_posts_split(topic_id: int) -> dict[str, float]:
    return _split("SELECT c.usd, c.detail FROM costs c JOIN posts p ON c.kind = 'post' AND c.ref = CAST(p.id AS TEXT) "
                  "WHERE p.topic_id = ?", topic_id)


def split_since(iso_date: str) -> dict[str, float]:
    return _split("SELECT usd, detail FROM costs WHERE created_at >= ?", iso_date)


def merge(*splits: dict[str, float]) -> dict[str, float]:
    out: dict[str, float] = {}
    for sp in splits:
        for k, v in sp.items():
            out[k] = out.get(k, 0.0) + v
    return out


# ---------- frente X ----------

def add_tweet(week_start: str, text: str, payload: dict, post_id: int | None = None) -> int:
    return insert("INSERT INTO tweets (week_start, post_id, status, text, payload, created_at) VALUES (?,?,?,?,?,?)",
                   week_start, post_id, "review", text, json.dumps(payload, ensure_ascii=False), now())


def tweet(tweet_id: int) -> dict:
    t = row("SELECT * FROM tweets WHERE id = ?", tweet_id)
    t["payload"] = json.loads(t["payload"] or "{}")
    t["buffer"] = json.loads(t["buffer"]) if t.get("buffer") else {}
    return t


def update_tweet(tweet_id: int, **fields: Any) -> None:
    for k, v in fields.items():
        if isinstance(v, (dict, list)):
            fields[k] = json.dumps(v, ensure_ascii=False)
    sets = ", ".join(f"{k} = ?" for k in fields)
    execute(f"UPDATE tweets SET {sets} WHERE id = ?", *fields.values(), tweet_id)


def week_tweets(week_start: str) -> list[dict]:
    """Tweets da semana que contam na cota (descartados não contam)."""
    return rows("SELECT id, status, post_id, text FROM tweets WHERE week_start = ? AND status != 'discarded' "
                "ORDER BY id", week_start)


def recent_tweets(limit: int = 30) -> list[str]:
    return [r["text"] for r in rows("SELECT text FROM tweets WHERE status != 'discarded' ORDER BY id DESC LIMIT ?", limit)]


def get_setting(key: str, default: str | None = None) -> str | None:
    r = row("SELECT value FROM settings WHERE key = ?", key)
    return r["value"] if r else default


def set_setting(key: str, value: str) -> None:
    execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT (company_id, key) DO UPDATE SET value = excluded.value",
            key, str(value))
