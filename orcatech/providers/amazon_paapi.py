"""
Cliente oficial da Amazon Product Advertising API 5.0 (PA-API 5.0)
com assinatura AWS Signature Version 4 em Python puro (sem SDK extra).

Configuração via .env:
  AMAZON_ACCESS_KEY=...
  AMAZON_SECRET_KEY=...
  AMAZON_PARTNER_TAG=seutag-20
"""

from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
import requests

from ..scrapers.errors import BloqueioLoja
from .base import normalizar_produto

_SERVICE = "ProductAdvertisingAPI"
_TARGET_SEARCH = "com.amazon.paapi5.v1.ProductAdvertisingAPIv1.SearchItems"
_PATH_SEARCH = "/paapi5/searchitems"


def configurado():
    """Retorna True se Access Key, Secret Key e Partner Tag estão presentes no ambiente."""
    return bool(
        os.environ.get("AMAZON_ACCESS_KEY", "").strip()
        and os.environ.get("AMAZON_SECRET_KEY", "").strip()
        and os.environ.get("AMAZON_PARTNER_TAG", "").strip()
    )


def _sign(chave, msg):
    return hmac.new(chave, msg.encode("utf-8"), hashlib.sha256).digest()


def _chave_assinatura(secret_key, datestamp, region, service):
    k_date = _sign(("AWS4" + secret_key).encode("utf-8"), datestamp)
    k_region = _sign(k_date, region)
    k_service = _sign(k_region, service)
    return _sign(k_service, "aws4_request")


def assinar_requisicao_aws4(
    access_key,
    secret_key,
    host,
    region,
    payload_str,
    path=_PATH_SEARCH,
    target=_TARGET_SEARCH,
    agora=None,
):
    """Gera os headers assinados (AWS Signature v4) exigidos pela Amazon PA-API 5.0."""
    dt = agora or datetime.now(timezone.utc)
    amz_date = dt.strftime("%Y%m%dT%H%M%SZ")
    datestamp = dt.strftime("%Y%m%d")

    payload_hash = hashlib.sha256(payload_str.encode("utf-8")).hexdigest()
    canonical_headers = (
        f"content-encoding:amz-1.0\n"
        f"content-type:application/json; charset=utf-8\n"
        f"host:{host}\n"
        f"x-amz-date:{amz_date}\n"
        f"x-amz-target:{target}\n"
    )
    signed_headers = "content-encoding;content-type;host;x-amz-date;x-amz-target"
    canonical_request = "\n".join([
        "POST",
        path,
        "",
        canonical_headers,
        signed_headers,
        payload_hash,
    ])
    credential_scope = f"{datestamp}/{region}/{_SERVICE}/aws4_request"
    string_to_sign = "\n".join([
        "AWS4-HMAC-SHA256",
        amz_date,
        credential_scope,
        hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
    ])
    signing_key = _chave_assinatura(secret_key, datestamp, region, _SERVICE)
    signature = hmac.new(
        signing_key, string_to_sign.encode("utf-8"), hashlib.sha256
    ).hexdigest()

    authorization = (
        f"AWS4-HMAC-SHA256 Credential={access_key}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )
    return {
        "Content-Encoding": "amz-1.0",
        "Content-Type": "application/json; charset=utf-8",
        "Host": host,
        "X-Amz-Date": amz_date,
        "X-Amz-Target": target,
        "Authorization": authorization,
    }


def buscar_amazon_paapi(produto, limite=10, session=None):
    """Consulta a Amazon PA-API 5.0 (SearchItems) para Amazon Brasil."""
    if not configurado():
        return []

    access_key = os.environ.get("AMAZON_ACCESS_KEY", "").strip()
    secret_key = os.environ.get("AMAZON_SECRET_KEY", "").strip()
    partner_tag = os.environ.get("AMAZON_PARTNER_TAG", "").strip()
    host = os.environ.get("AMAZON_HOST", "webservices.amazon.com.br").strip()
    region = os.environ.get("AMAZON_REGION", "us-east-1").strip()
    marketplace = os.environ.get("AMAZON_MARKETPLACE", "www.amazon.com.br").strip()

    body = {
        "Keywords": str(produto or "").strip(),
        "PartnerTag": partner_tag,
        "PartnerType": "Associates",
        "Marketplace": marketplace,
        "ItemCount": max(1, min(int(limite), 10)),
        "Resources": [
            "Images.Primary.Large",
            "ItemInfo.Title",
            "Offers.Listings.Price",
        ],
    }
    payload_str = json.dumps(body, separators=(",", ":"), ensure_ascii=False)
    headers = assinar_requisicao_aws4(
        access_key=access_key,
        secret_key=secret_key,
        host=host,
        region=region,
        payload_str=payload_str,
    )

    http = session or requests
    resp = http.post(
        f"https://{host}{_PATH_SEARCH}",
        data=payload_str.encode("utf-8"),
        headers=headers,
        timeout=15,
    )
    if resp.status_code == 429:
        raise BloqueioLoja("Amazon PA-API atingiu limite de taxa (HTTP 429).")
    if resp.status_code != 200:
        raise RuntimeError(f"Amazon PA-API respondeu HTTP {resp.status_code}.")

    dados = resp.json()
    itens = (dados.get("SearchResult") or {}).get("Items") or []
    produtos = []
    for item in itens[:limite]:
        titulo = (
            ((item.get("ItemInfo") or {}).get("Title") or {}).get("DisplayValue") or ""
        )
        ofertas = (item.get("Offers") or {}).get("Listings") or []
        preco = 0.0
        if ofertas:
            preco = ((ofertas[0].get("Price") or {}).get("Amount")) or 0.0
        imagem = (
            (((item.get("Images") or {}).get("Primary") or {}).get("Large") or {}).get("URL")
            or ""
        )
        link = item.get("DetailPageURL") or "https://www.amazon.com.br"
        normalizado = normalizar_produto(
            site="Amazon",
            nome=titulo,
            preco=preco,
            link=link,
            imagem=imagem,
            fonte="api_oficial",
        )
        if normalizado:
            produtos.append(normalizado)
    return produtos
