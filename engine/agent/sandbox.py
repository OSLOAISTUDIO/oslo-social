"""O HTML das peças leva texto de usuários e animação escrita por modelo: o navegador só abre
arquivos da tarefa e da marca, nunca a rede nem o resto do disco."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import unquote, urlparse

from .config import BRAND_DIR, cfg

ROOTS = [cfg.data_dir.resolve(), BRAND_DIR.resolve(), (Path(__file__).parent / "render").resolve(),
         (Path(__file__).parent / "sample").resolve()]


def allowed(url: str) -> bool:
    if url.startswith("data:"):
        return True
    u = urlparse(url)
    if u.scheme != "file" or u.netloc:
        return False
    p = Path(unquote(u.path)).resolve()
    return any(p.is_relative_to(r) for r in ROOTS)


async def guard(page) -> None:
    async def check(route):
        await (route.continue_() if allowed(route.request.url) else route.abort())
    await page.route("**/*", check)
