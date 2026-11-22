"""
Provedor de Feed de Afiliados / Catálogo Parceiro (CSV ou JSON).

Permite integrar catálogos oficiais de redes de afiliados (Awin, Lomadee,
Admitad, Magazine Você) ou planilhas/feeds de fornecedores parceiros sem
depender de scraping HTML.

Configuração via .env:
  AFFILIATE_FEED_PATH=instance/feeds/catalogo.csv   (ou .json)
  AFFILIATE_FEED_URL=https://...                    (opcional, remoto)
  AFFILIATE_FEED_TTL_MINUTOS=60
"""

import csv
import io
import json
import os
import re
import threading
import time
import unicodedata
import requests

from .base import normalizar_produto

_feed_lock = threading.Lock()
_feed_cache = {"chave": "", "carregado_em": 0.0, "itens": []}

_COL_NOME = ("nome", "name", "title", "product_name", "titulo", "produto")
_COL_PRECO = ("preco", "price", "sale_price", "search_price", "valor", "preco_por")
_COL_LOJA = ("site", "loja", "merchant_name", "advertiser", "store", "fornecedor")
_COL_LINK = ("link", "url", "aw_deep_link", "merchant_deep_link", "product_url")
_COL_IMG = ("imagem", "image", "merchant_image_url", "aw_image_url", "image_url", "thumbnail")


def _norm(texto):
    t = unicodedata.normalize("NFD", str(texto or "").lower().strip())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _tokens(texto):
    return set(re.findall(r"\b\w+\b", _norm(texto)))


def configurado():
    return bool(
        os.environ.get("AFFILIATE_FEED_PATH", "").strip()
        or os.environ.get("AFFILIATE_FEED_URL", "").strip()
    )


def _limpar_cache():
    with _feed_lock:
        _feed_cache["chave"] = ""
        _feed_cache["carregado_em"] = 0.0
        _feed_cache["itens"] = []


def _primeiro_campo(registro, candidatos, padrao=""):
    mapa = {str(k).strip().lower(): v for k, v in registro.items()}
    for chave in candidatos:
        val = mapa.get(chave)
        if val is not None and str(val).strip() != "":
            return val
    return padrao


def _parse_conteudo(texto, formato_json=False):
    brutos = []
    if formato_json or texto.lstrip().startswith(("[", "{")):
        dados = json.loads(texto)
        if isinstance(dados, dict):
            brutos = dados.get("products") or dados.get("items") or dados.get("data") or []
        elif isinstance(dados, list):
            brutos = dados
    else:
        amostra = texto[:2048]
        delimitador = ";" if amostra.count(";") > amostra.count(",") else ","
        leitor = csv.DictReader(io.StringIO(texto), delimiter=delimitador)
        brutos = list(leitor)

    itens = []
    for row in brutos:
        if not isinstance(row, dict):
            continue
        item = normalizar_produto(
            site=_primeiro_campo(row, _COL_LOJA, "Feed Parceiro"),
            nome=_primeiro_campo(row, _COL_NOME),
            preco=_primeiro_campo(row, _COL_PRECO),
            link=_primeiro_campo(row, _COL_LINK),
            imagem=_primeiro_campo(row, _COL_IMG),
            fonte="feed_afiliado",
        )
        if item:
            item["_tokens"] = _tokens(item["nome"])
            itens.append(item)
    return itens


def _carregar_itens(session=None):
    caminho = os.environ.get("AFFILIATE_FEED_PATH", "").strip()
    url = os.environ.get("AFFILIATE_FEED_URL", "").strip()
    chave = f"{caminho}|{url}"
    try:
        ttl_seg = max(60, int(os.environ.get("AFFILIATE_FEED_TTL_MINUTOS", "60")) * 60)
    except ValueError:
        ttl_seg = 3600

    agora = time.time()
    with _feed_lock:
        if (
            _feed_cache["chave"] == chave
            and _feed_cache["itens"]
            and (agora - _feed_cache["carregado_em"]) < ttl_seg
        ):
            return _feed_cache["itens"]

        itens = []
        if caminho and os.path.exists(caminho):
            with open(caminho, "r", encoding="utf-8-sig") as f:
                itens = _parse_conteudo(f.read(), formato_json=caminho.lower().endswith(".json"))
        elif url:
            http = session or requests
            resp = http.get(url, timeout=20)
            if resp.status_code == 200:
                eh_json = "json" in (resp.headers.get("Content-Type") or "").lower() or url.lower().endswith(".json")
                itens = _parse_conteudo(resp.text, formato_json=eh_json)

        _feed_cache["chave"] = chave
        _feed_cache["carregado_em"] = agora
        _feed_cache["itens"] = itens
        return itens


def buscar_feed_afiliados(produto, limite=12, loja_filtro=None, session=None):
    """Pesquisa ofertas relevantes no feed de afiliados configurado."""
    if not configurado():
        return []

    termos = {t for t in _tokens(produto) if len(t) > 1}
    if not termos:
        return []

    itens = _carregar_itens(session=session)
    alvo_loja = _norm(loja_filtro) if loja_filtro else None
    candidatos = []
    minimo_match = max(1, (len(termos) + 1) // 2)

    for item in itens:
        if alvo_loja and _norm(item["site"]) != alvo_loja:
            continue
        acertos = len(termos & item["_tokens"])
        if acertos >= minimo_match:
            copia = {k: v for k, v in item.items() if k != "_tokens"}
            candidatos.append((acertos, copia["preco"], copia))

    candidatos.sort(key=lambda x: (-x[0], x[1]))
    return [c[2] for c in candidatos[:limite]]
