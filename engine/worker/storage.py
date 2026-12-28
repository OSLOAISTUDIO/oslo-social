"""Arquivos: tudo fica numa pasta deste computador. Só as peças em publicação passam pelo Supabase da empresa."""
from __future__ import annotations

import mimetypes
import re
import shutil
import time
from pathlib import Path
from urllib.parse import quote

import httpx


def split(secret: str) -> tuple[str, str]:
    """A conexão guarda endereço e chave juntos: "https://x.supabase.co chave"."""
    site, _, key = secret.partition(" ")
    if not re.fullmatch(r"https://[a-z0-9]+\.supabase\.co", site) or not key.strip():
        raise ValueError("endereço ou chave do Supabase fora do formato")
    return site, key.strip()


class Local:
    def __init__(self, root: str) -> None:
        self.root = Path(root)

    def get(self, bucket: str, key: str, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.root / bucket / key, dest)

    def put(self, bucket: str, key: str, src: Path) -> None:
        dest = self.root / bucket / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)

    def list(self, bucket: str, prefix: str) -> list[str]:
        base = self.root / bucket
        return [str(p.relative_to(base)) for p in (base / prefix).rglob("*") if p.is_file()]

    def delete(self, bucket: str, keys: list[str]) -> None:
        for k in keys:
            (self.root / bucket / k).unlink(missing_ok=True)


class Supabase:
    """Bucket público da própria empresa. Só recebe as peças em publicação: o Buffer baixa as imagens da internet."""
    BUCKET = "public-media"

    def __init__(self, secret: str) -> None:
        site, key = split(secret)
        self.url = site + "/storage/v1"
        self.http = httpx.Client(timeout=120, headers={"Authorization": f"Bearer {key}", "apikey": key})

    def _send(self, method: str, path: str, **k) -> httpx.Response:
        """Repete em falha passageira: perder um envio aqui jogaria fora um post já pago. Tudo aqui pode ser repetido (x-upsert)."""
        for wait in (1, 4, None):
            try:
                r = self.http.request(method, self.url + path, **k)
                if r.status_code < 500 and r.status_code != 429 or wait is None:
                    r.raise_for_status()
                    return r
            except httpx.TransportError:
                if wait is None:
                    raise
            time.sleep(wait)

    def put(self, key: str, src: Path) -> None:
        self._send("POST", f"/object/{self.BUCKET}/{quote(key)}", content=src.read_bytes(), headers={
            "Content-Type": mimetypes.guess_type(src.name)[0] or "application/octet-stream", "x-upsert": "true"})

    def list(self, prefix: str) -> list[str]:
        page = self._send("POST", f"/object/list/{self.BUCKET}", json={"prefix": prefix, "limit": 1000}).json()
        return [f"{prefix}/{x['name']}" for x in page]

    def delete(self, keys: list[str]) -> None:
        if keys:
            self._send("DELETE", f"/object/{self.BUCKET}", json={"prefixes": keys})

    def url_of(self, key: str) -> str:
        return f"{self.url}/object/public/{self.BUCKET}/{quote(key)}"
