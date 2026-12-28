"""Leitura de endereços enviados por usuários: só internet pública, inclusive depois de redirecionar."""
from __future__ import annotations

import asyncio
import ipaddress
import socket

import httpcore
import httpx

MAX_BYTES = 5_000_000


class _PublicOnly(httpcore.AsyncNetworkBackend):
    """Resolve o nome, recusa IP interno e conecta no IP conferido (o DNS não muda entre checar e usar)."""

    def __init__(self) -> None:
        self._real = httpcore.AnyIOBackend()

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        if port not in (80, 443):
            raise httpcore.ConnectError("porta não permitida")
        try:
            infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except OSError as ex:
            raise httpcore.ConnectError("endereço não encontrado") from ex
        ips = [i[4][0] for i in infos]
        for ip in ips:
            a = ipaddress.ip_address(ip)
            a = getattr(a, "ipv4_mapped", None) or a
            if not a.is_global or a.is_multicast:
                raise httpcore.ConnectError("endereço interno")
        return await self._real.connect_tcp(ips[0], port, timeout, local_address, socket_options)

    async def connect_unix_socket(self, *a, **k):
        raise httpcore.ConnectError("não permitido")

    async def sleep(self, seconds):
        await self._real.sleep(seconds)


def client(**kw) -> httpx.AsyncClient:
    t = httpx.AsyncHTTPTransport()
    t._pool._network_backend = _PublicOnly()  # httpx não expõe; a versão é fixa e o teste cobre
    return httpx.AsyncClient(transport=t, timeout=25, follow_redirects=True, trust_env=False, **kw)


async def get(c: httpx.AsyncClient, url: str) -> httpx.Response:
    async with c.stream("GET", url) as r:
        body = b""
        async for part in r.aiter_bytes():
            body += part
            if len(body) > MAX_BYTES:
                break
        headers = {k: v for k, v in r.headers.items() if k.lower() not in ("content-encoding", "content-length", "transfer-encoding")}
        return httpx.Response(r.status_code, headers=headers, content=body[:MAX_BYTES], request=r.request)
