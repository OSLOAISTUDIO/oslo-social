import json
from pathlib import Path

from agent.models import TopicProposal

sample = json.loads((Path(__file__).parent / "sample_post.json").read_text())
sample = {k: v for k, v in sample.items() if k not in ("pillar", "_nota")}
sample["slides"] = [sample["slides"][i] for i in (0, 1, 3, 8)]  # menos quadros: teste mais rápido
li_sample = json.loads((Path(__file__).parent / "sample_linkedin.json").read_text())
TOPIC = TopicProposal(
    title="Tema", headline="Título", why_now="Teste.", angle="Novidade", practical_uses=["A", "B"], narrative="N",
    data_points=[{"fact": "Dado", "source_url": "https://example.com"}], synopsis="S", outline=["capa", "cta"], pillar="P",
    scores={"momentum": 8, "novelty": 9, "relevance": 9, "ownability": 9},
    sources=[{"name": "Ex", "url": "https://example.com", "date": None}]).model_dump()
