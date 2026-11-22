"""Utilitários compartilhados entre provedores oficiais e feeds de afiliados."""

import re


def formatar_brl(valor):
    """Formata um número positivo como moeda brasileira (R$ 1.234,56)."""
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return "R$ --"
    if numero <= 0:
        return "R$ --"
    return f"R$ {numero:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def parse_preco(valor):
    """Converte string/float/int de preço para float positivo (ou 0.0)."""
    if isinstance(valor, (int, float)):
        return float(valor) if valor > 0 else 0.0
    texto = re.sub(r"[^\d,.]", "", str(valor or "").strip())
    if not texto:
        return 0.0
    if "," in texto and "." in texto:
        if texto.rfind(",") > texto.rfind("."):
            texto = texto.replace(".", "").replace(",", ".")
        else:
            texto = texto.replace(",", "")
    elif "," in texto:
        texto = texto.replace(",", ".")
    try:
        numero = float(texto)
    except ValueError:
        return 0.0
    return numero if numero > 0 else 0.0


def normalizar_produto(
    site,
    nome,
    preco,
    link="",
    imagem="",
    specs=None,
    fonte="api_oficial",
):
    """Padroniza um item no formato esperado pelo comparador do OrçaTech."""
    titulo = str(nome or "").strip()
    valor = parse_preco(preco)
    if not titulo or valor <= 0:
        return None
    img = str(imagem or "").strip()
    if img.startswith("http://"):
        img = "https://" + img[len("http://"):]
    return {
        "site": str(site or "Parceiro").strip(),
        "nome": titulo[:140],
        "preco_texto": formatar_brl(valor),
        "preco": round(valor, 2),
        "imagem": img,
        "link": str(link or "").strip(),
        "specs": list(specs or []),
        "fonte": fonte,
    }
