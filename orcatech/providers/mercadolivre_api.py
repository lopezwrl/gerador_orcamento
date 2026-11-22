"""
Cliente oficial da API do Mercado Livre Developers (OAuth2).

Configuração via .env:
  - Opção A (recomendada): ML_CLIENT_ID + ML_CLIENT_SECRET (gera e renova token via client_credentials)
  - Opção B: ML_ACCESS_TOKEN (token Bearer direto)
"""

import os
import threading
import time
import requests

from ..scrapers.errors import BloqueioLoja
from .base import normalizar_produto

_TOKEN_URL = "https://api.mercadolibre.com/oauth/token"
_SEARCH_URL = "https://api.mercadolibre.com/sites/MLB/search"

_token_lock = threading.Lock()
_token_cache = {"access_token": "", "expira_em": 0.0}


def configurado():
    """Retorna True se existem credenciais da API oficial do Mercado Livre no ambiente."""
    if os.environ.get("ML_ACCESS_TOKEN", "").strip():
        return True
    return bool(
        os.environ.get("ML_CLIENT_ID", "").strip()
        and os.environ.get("ML_CLIENT_SECRET", "").strip()
    )


def _limpar_cache_token():
    with _token_lock:
        _token_cache["access_token"] = ""
        _token_cache["expira_em"] = 0.0


def _obter_token(session=None, forcar_renovacao=False):
    direto = os.environ.get("ML_ACCESS_TOKEN", "").strip()
    if direto and not forcar_renovacao:
        return direto

    client_id = os.environ.get("ML_CLIENT_ID", "").strip()
    client_secret = os.environ.get("ML_CLIENT_SECRET", "").strip()
    if not (client_id and client_secret):
        return direto

    agora = time.time()
    with _token_lock:
        if (
            not forcar_renovacao
            and _token_cache["access_token"]
            and agora < _token_cache["expira_em"] - 60
        ):
            return _token_cache["access_token"]

        http = session or requests
        resp = http.post(
            _TOKEN_URL,
            data={
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": client_secret,
            },
            timeout=12,
        )
        if resp.status_code != 200:
            raise RuntimeError(
                f"Mercado Livre OAuth retornou HTTP {resp.status_code}."
            )
        payload = resp.json()
        token = payload.get("access_token", "")
        expires_in = int(payload.get("expires_in", 21600) or 21600)
        if not token:
            raise RuntimeError("Mercado Livre OAuth não retornou access_token.")
        _token_cache["access_token"] = token
        _token_cache["expira_em"] = agora + expires_in
        return token


def buscar_mercadolivre_api(produto, limite=12, session=None):
    """Consulta a API oficial de busca do Mercado Livre (site MLB)."""
    if not configurado():
        return []

    http = session or requests
    token = _obter_token(session=http)
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    params = {"q": str(produto or "").strip(), "limit": max(1, min(int(limite), 50))}

    resp = http.get(_SEARCH_URL, params=params, headers=headers, timeout=12)
    if resp.status_code == 401 and os.environ.get("ML_CLIENT_ID", "").strip():
        token = _obter_token(session=http, forcar_renovacao=True)
        headers["Authorization"] = f"Bearer {token}"
        resp = http.get(_SEARCH_URL, params=params, headers=headers, timeout=12)

    if resp.status_code in (403, 429):
        raise BloqueioLoja(f"Mercado Livre API respondeu HTTP {resp.status_code}.")
    if resp.status_code != 200:
        raise RuntimeError(f"Mercado Livre API respondeu HTTP {resp.status_code}.")

    dados = resp.json()
    itens = dados.get("results") or []
    produtos = []
    for item in itens[:limite]:
        thumb = item.get("thumbnail") or ""
        if thumb.endswith("-I.jpg"):
            thumb = thumb[:-6] + "-O.jpg"
        normalizado = normalizar_produto(
            site="Mercado Livre",
            nome=item.get("title", ""),
            preco=item.get("price", 0),
            link=item.get("permalink", ""),
            imagem=thumb,
            fonte="api_oficial",
        )
        if normalizado:
            produtos.append(normalizado)
    return produtos
