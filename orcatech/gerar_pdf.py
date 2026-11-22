from datetime import datetime
import os
import re
import statistics
import unicodedata
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .paths import PDF_DIR

# ══════════════════════════════════════════════════════════
#  PALETA — mesma identidade visual usada nos HTMLs do sistema
# ══════════════════════════════════════════════════════════
NAVY    = colors.HexColor("#1e2a6e")
ROYAL   = colors.HexColor("#2d3a8c")
SKY     = colors.HexColor("#5b78e0")
ICE     = colors.HexColor("#dde5ff")
ICE2    = colors.HexColor("#f0f2fa")
TEAL    = colors.HexColor("#0a8a79")
TEAL2   = colors.HexColor("#d1fae5")
GOLD    = colors.HexColor("#e69500")
GOLD2   = colors.HexColor("#fef3c7")
PURPLE  = colors.HexColor("#7c3aed")
PURPLE2 = colors.HexColor("#ede9fe")
RED     = colors.HexColor("#dc2626")
RED2    = colors.HexColor("#fee2e2")
BORDER  = colors.HexColor("#d4d9ef")
MUTED   = colors.HexColor("#6070a8")
TEXT    = colors.HexColor("#1a2040")
TEXT2   = colors.HexColor("#374080")
WHITE   = colors.white

EMPRESA   = "ORÇATECH"
SLOGAN    = "Comparador Inteligente de Preços"
PASTA_PDF = str(PDF_DIR)
os.makedirs(PASTA_PDF, exist_ok=True)

W = A4[0] - 2.8 * cm   # largura útil da página (margens de 1.4cm cada lado)


def _slug_arquivo(texto, max_len=50):
    """Normaliza texto livre para um nome de arquivo seguro no Windows/Linux."""
    norm = unicodedata.normalize("NFD", str(texto or "produto").lower())
    sem_acento = "".join(c for c in norm if unicodedata.category(c) != "Mn")
    slug = re.sub(r"[^a-z0-9]+", "_", sem_acento).strip("_")
    return (slug[:max_len].strip("_")) or "produto"


def _fmt_brl(valor):
    return f"R$ {float(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _limpar_tipo(tipo_raw):
    texto = str(tipo_raw or "Custo Benefício")
    for em in ("💰", "🔥", "⭐"):
        texto = texto.replace(em, "")
    return texto.strip() or "Custo Benefício"


def _filtrar_outliers(validos, minimo_manter=3):
    """Remove extremos absurdos (ex.: acessório barato ou enterprise 10x) na curadoria."""
    if len(validos) < 5:
        return list(validos)
    precos = sorted(float(p["preco"]) for p in validos)
    mediana = statistics.median(precos)
    q1 = precos[len(precos) // 4]
    q3 = precos[(len(precos) * 3) // 4]
    iqr = max(q3 - q1, mediana * 0.15)
    piso = max(mediana * 0.25, q1 - 1.5 * iqr)
    teto = min(mediana * 3.5, q3 + 2.0 * iqr)
    filtrados = [p for p in validos if piso <= float(p["preco"]) <= teto]
    if len(filtrados) >= minimo_manter:
        return filtrados
    return list(validos)


def selecionar_ofertas_pdf(produtos, limite=6):
    """
    Seleciona uma shortlist executiva equilibrada (padrão: até 6 ofertas = 1 folha A4):
      - 1× Mais Barato (menor preço válido sem outliers extremos)
      - 1× Opção Premium (topo realista da amostra, ~p90)
      - Restante em Custo-Benefício próximos à mediana, priorizando variedade de lojas
    """
    limite = max(1, int(limite or 6))
    validos = [dict(p) for p in (produtos or []) if (p.get("preco") or 0) > 0]
    if not validos:
        return [dict(p) for p in (produtos or [])[:limite]]

    validos.sort(key=lambda x: float(x["preco"]))
    pool = _filtrar_outliers(validos, minimo_manter=min(3, limite))

    if len(pool) <= limite:
        escolhidos = list(pool)
    else:
        mediana = statistics.median(float(p["preco"]) for p in pool)
        barato = pool[0]
        escolhidos = [barato]
        usados = {id(barato)}
        contagem_loja = {barato.get("site", ""): 1}

        if limite >= 2:
            idx_premium = int(round((len(pool) - 1) * 0.9)) if len(pool) >= 6 else len(pool) - 1
            premium = pool[idx_premium]
            if id(premium) in usados:
                premium = pool[-1]
            if id(premium) not in usados:
                escolhidos.append(premium)
                usados.add(id(premium))
                site_p = premium.get("site", "")
                contagem_loja[site_p] = contagem_loja.get(site_p, 0) + 1

        candidatos = [p for p in pool if id(p) not in usados]
        candidatos.sort(
            key=lambda p: (
                abs(float(p["preco"]) - mediana) / max(mediana, 1.0)
                - 0.03 * min(len(p.get("specs") or []), 4)
            )
        )

        # Passadas com limite progressivo por loja para maximizar diversidade
        for max_por_loja in (1, 2, limite):
            if len(escolhidos) >= limite:
                break
            for cand in candidatos:
                if len(escolhidos) >= limite:
                    break
                if id(cand) in usados:
                    continue
                site = cand.get("site", "")
                if contagem_loja.get(site, 0) >= max_por_loja:
                    continue
                escolhidos.append(cand)
                usados.add(id(cand))
                contagem_loja[site] = contagem_loja.get(site, 0) + 1

    escolhidos.sort(key=lambda x: float(x["preco"]))
    menor_preco = float(escolhidos[0]["preco"])
    maior_preco = float(escolhidos[-1]["preco"])
    for idx, item in enumerate(escolhidos):
        preco = float(item["preco"])
        if idx == 0 or preco == menor_preco:
            item["tipo"] = "Mais Barato"
            item["_pdf_cat"] = "barato"
        elif len(escolhidos) >= 2 and (idx == len(escolhidos) - 1) and preco > menor_preco:
            item["tipo"] = "Premium"
            item["_pdf_cat"] = "premium"
        else:
            item["tipo"] = "Custo Benefício"
            item["_pdf_cat"] = "custo"
    return escolhidos


# ══════════════════════════════════════════════════════════
#  ESTILOS DE TEXTO
# ══════════════════════════════════════════════════════════
def _st():
    return {
        "marca": ParagraphStyle(
            "marca", fontSize=19, fontName="Helvetica-Bold",
            textColor=NAVY, spaceAfter=2, leading=22, tracking=0.5,
        ),
        "slogan": ParagraphStyle(
            "slogan", fontSize=8.5, fontName="Helvetica",
            textColor=MUTED, spaceAfter=0, leading=11,
        ),
        "doc_titulo": ParagraphStyle(
            "doc_titulo", fontSize=11, fontName="Helvetica-Bold",
            textColor=ROYAL, alignment=TA_RIGHT, spaceAfter=2, leading=14,
        ),
        "doc_num": ParagraphStyle(
            "doc_num", fontSize=8.5, fontName="Helvetica",
            textColor=MUTED, alignment=TA_RIGHT, leading=11,
        ),
        "secao": ParagraphStyle(
            "secao", fontSize=11.5, fontName="Helvetica-Bold",
            textColor=NAVY, spaceBefore=6, spaceAfter=4, leading=14,
        ),
        "subnota": ParagraphStyle(
            "subnota", fontSize=7.8, fontName="Helvetica-Oblique",
            textColor=MUTED, spaceAfter=6, leading=10,
        ),
        "cell": ParagraphStyle(
            "cell", fontSize=8, fontName="Helvetica",
            leading=10.5, textColor=TEXT,
        ),
        "cell_centro": ParagraphStyle(
            "cell_centro", fontSize=8, fontName="Helvetica",
            leading=10.5, textColor=TEXT, alignment=TA_CENTER,
        ),
        "num_centro": ParagraphStyle(
            "num_centro", fontSize=8, fontName="Helvetica",
            leading=10.5, textColor=TEXT, alignment=TA_CENTER, wordWrap=None,
        ),
        "cell_bold_centro": ParagraphStyle(
            "cell_bold_centro", fontSize=8.2, fontName="Helvetica-Bold",
            leading=10.5, textColor=TEXT, alignment=TA_CENTER,
        ),
        "preco_barato": ParagraphStyle(
            "preco_barato", fontSize=8.2, fontName="Helvetica-Bold",
            leading=10.5, textColor=TEAL, alignment=TA_CENTER,
        ),
        "preco_premium": ParagraphStyle(
            "preco_premium", fontSize=8.2, fontName="Helvetica-Bold",
            leading=10.5, textColor=PURPLE, alignment=TA_CENTER,
        ),
        "th": ParagraphStyle(
            "th", fontSize=8.2, fontName="Helvetica-Bold",
            textColor=WHITE, leading=10.5,
        ),
        "th_centro": ParagraphStyle(
            "th_centro", fontSize=8.2, fontName="Helvetica-Bold",
            textColor=WHITE, alignment=TA_CENTER, leading=10.5,
        ),
        "rodape": ParagraphStyle(
            "rodape", fontSize=7.5, fontName="Helvetica",
            textColor=MUTED, alignment=TA_CENTER, leading=10,
        ),
        "meta_k": ParagraphStyle(
            "meta_k", fontSize=8, fontName="Helvetica-Bold",
            textColor=NAVY, leading=10.5,
        ),
        "meta_v": ParagraphStyle(
            "meta_v", fontSize=8, fontName="Helvetica",
            textColor=TEXT, leading=10.5,
        ),
    }


# ══════════════════════════════════════════════════════════
#  CABEÇALHO
# ══════════════════════════════════════════════════════════
def _cabecalho(st, produto, solicitante):
    agora   = datetime.now().strftime("%d/%m/%Y às %H:%M")
    num_orc = f"ORC-{datetime.now().strftime('%Y%m%d%H%M')}"
    el = []

    marca_block = [
        Paragraph(EMPRESA, st["marca"]),
        Paragraph(SLOGAN, st["slogan"]),
    ]
    titulo_block = [
        Paragraph("ORÇAMENTO DE COMPRA", st["doc_titulo"]),
        Paragraph(f"Nº {escape(num_orc)}", st["doc_num"]),
    ]

    topo = Table([[marca_block, titulo_block]], colWidths=[W * 0.55, W * 0.45])
    topo.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 0),
    ]))
    el.append(topo)
    el.append(Spacer(1, 7))
    el.append(HRFlowable(width="100%", thickness=2, color=NAVY))
    el.append(Spacer(1, 9))

    meta = Table([
        [Paragraph("PRODUTO PESQUISADO", st["meta_k"]), Paragraph(escape(str(produto or "—")), st["meta_v"])],
        [Paragraph("DATA E HORA",        st["meta_k"]), Paragraph(escape(agora), st["meta_v"])],
        [Paragraph("SOLICITANTE",        st["meta_k"]), Paragraph(escape(str(solicitante or "Não informado")), st["meta_v"])],
    ], colWidths=[W * 0.27, W * 0.73])
    meta.setStyle(TableStyle([
        ("BACKGROUND",    (0, 0), (-1, -1), ICE2),
        ("GRID",          (0, 0), (-1, -1), 0, WHITE),
        ("LINEBELOW",     (0, 0), (-1, 1), 0.5, BORDER),
        ("TOPPADDING",    (0, 0), (-1, -1), 5.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5.5),
        ("LEFTPADDING",   (0, 0), (-1, -1), 10),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 10),
        ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
    ]))
    el.append(meta)
    el.append(Spacer(1, 10))
    return el


# ══════════════════════════════════════════════════════════
#  TABELA COMPARATIVA
# ══════════════════════════════════════════════════════════
def _marcador(cor):
    """Pequeno quadrado colorido — substitui emojis que não renderizam no ReportLab."""
    return f'<font color="{cor.hexval()}">■</font>'


def _tabela_resultados(st, produtos, total_original=None, curado=False):
    el = []
    el.append(Paragraph("Comparativo de Preços", st["secao"]))
    if total_original and total_original > len(produtos):
        if curado:
            nota = (
                f"Exibindo as {len(produtos)} ofertas mais representativas de "
                f"{total_original} encontradas (curadoria automática por faixa de preço e variedade de lojas)."
            )
        else:
            nota = f"Exibindo {len(produtos)} oferta(s) selecionada(s) manualmente pelo usuário."
        el.append(Paragraph(escape(nota), st["subnota"]))

    cab = [
        Paragraph("#",             st["th_centro"]),
        Paragraph("Loja",          st["th"]),
        Paragraph("Produto",       st["th"]),
        Paragraph("Preço",         st["th_centro"]),
        Paragraph("Classificação", st["th_centro"]),
    ]
    linhas = [cab]

    precos = [float(p.get("preco", 0)) for p in produtos if (p.get("preco") or 0) > 0]
    menor  = min(precos) if precos else None
    maior  = max(precos) if precos else None

    cores_linha = []
    for i, p in enumerate(produtos, 1):
        preco = float(p.get("preco", 0) or 0)
        nome = str(p.get("nome", "—") or "—")
        if len(nome) > 74:
            nome = nome[:71] + "..."

        cat = p.get("_pdf_cat")
        tipo_limpo = _limpar_tipo(p.get("tipo", "Custo Benefício"))

        if cat == "barato" or (cat is None and menor is not None and preco == menor):
            cor_tipo = TEAL
            estilo_preco = st["preco_barato"]
            cores_linha.append((i, "menor"))
        elif cat == "premium" or (cat is None and maior is not None and menor != maior and preco == maior):
            cor_tipo = PURPLE
            estilo_preco = st["preco_premium"]
            cores_linha.append((i, "maior"))
        else:
            cor_tipo = GOLD
            estilo_preco = st["cell_bold_centro"]

        tipo_html = f'{_marcador(cor_tipo)} {escape(tipo_limpo)}'
        preco_txt = p.get("preco_texto") or (_fmt_brl(preco) if preco > 0 else "—")

        linhas.append([
            Paragraph(str(i), st["num_centro"]),
            Paragraph(escape(str(p.get("site", "—"))), st["cell"]),
            Paragraph(escape(nome), st["cell"]),
            Paragraph(escape(str(preco_txt)), estilo_preco),
            Paragraph(tipo_html, st["cell_centro"]),
        ])

    t = Table(
        linhas,
        colWidths=[W * 0.055, W * 0.165, W * 0.44, W * 0.145, W * 0.195],
        repeatRows=1,
    )

    ts = TableStyle([
        ("BACKGROUND",     (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, ICE2]),
        ("LINEBELOW",      (0, 0), (-1, -2), 0.5, BORDER),
        ("LINEBELOW",      (0, -1), (-1, -1), 0.5, BORDER),
        ("TOPPADDING",     (0, 0), (-1, 0), 7),
        ("BOTTOMPADDING",  (0, 0), (-1, 0), 7),
        ("TOPPADDING",     (0, 1), (-1, -1), 5.5),
        ("BOTTOMPADDING",  (0, 1), (-1, -1), 5.5),
        ("LEFTPADDING",    (0, 0), (-1, -1), 7),
        ("RIGHTPADDING",   (0, 0), (-1, -1), 7),
        ("VALIGN",         (0, 0), (-1, -1), "MIDDLE"),
    ])
    for row_i, tipo in cores_linha:
        if tipo == "menor":
            ts.add("BACKGROUND", (3, row_i), (3, row_i), TEAL2)
        else:
            ts.add("BACKGROUND", (3, row_i), (3, row_i), PURPLE2)

    t.setStyle(ts)
    el.append(t)
    el.append(Spacer(1, 12))
    return el


# ══════════════════════════════════════════════════════════
#  RESUMO DA PESQUISA
# ══════════════════════════════════════════════════════════
def _resumo(st, selecionados, todos_validos):
    validos_sel = [p for p in selecionados if (p.get("preco") or 0) > 0]
    if not validos_sel:
        return []

    base_mercado = todos_validos or validos_sel
    barato   = min(validos_sel, key=lambda x: float(x["preco"]))
    premium  = max(validos_sel, key=lambda x: float(x["preco"]))
    mediana  = statistics.median(float(p["preco"]) for p in base_mercado)
    economia = max(0.0, mediana - float(barato["preco"]))
    pct_econ = (economia / mediana * 100.0) if mediana > 0 else 0.0
    lojas    = len({p.get("site", "") for p in base_mercado if p.get("site")})

    def linha_resumo(cor, label, nome, loja, valor, cor_val):
        return [
            Paragraph(f"{_marcador(cor)} {escape(label)}", ParagraphStyle(
                "rl", fontSize=8.3, fontName="Helvetica-Bold", textColor=NAVY, leading=10.5)),
            Paragraph(escape(str(nome)[:58]), ParagraphStyle(
                "rn", fontSize=8, leading=10.5, textColor=TEXT)),
            Paragraph(escape(str(loja)), st["cell_centro"]),
            Paragraph(escape(str(valor)), ParagraphStyle(
                "rv", fontSize=8.8, fontName="Helvetica-Bold",
                textColor=cor_val, alignment=TA_CENTER, leading=10.5)),
        ]

    cab = [
        Paragraph("Indicador", st["th"]),
        Paragraph("Referência", st["th"]),
        Paragraph("Loja / Base", st["th_centro"]),
        Paragraph("Valor", st["th_centro"]),
    ]

    desc_econ = (
        f"Economia de {pct_econ:.0f}% em relação à mediana de mercado"
        if economia > 0 else "Menor preço alinhado à mediana de mercado"
    )
    dados = [
        cab,
        linha_resumo(TEAL,   "Mais Barato",          barato["nome"],  barato.get("site", "—"),  barato.get("preco_texto") or _fmt_brl(barato["preco"]),  TEAL),
        linha_resumo(NAVY,   "Mediana de Mercado",   f"Mediana entre {len(base_mercado)} ofertas analisadas", f"{lojas} loja(s)", _fmt_brl(mediana), TEXT),
        linha_resumo(PURPLE, "Opção Premium",        premium["nome"], premium.get("site", "—"), premium.get("preco_texto") or _fmt_brl(premium["preco"]), PURPLE),
        linha_resumo(GOLD,   "Economia vs. Mediana", desc_econ, "", _fmt_brl(economia), GOLD),
    ]

    t = Table(dados, colWidths=[W * 0.24, W * 0.44, W * 0.16, W * 0.16])
    t.setStyle(TableStyle([
        ("BACKGROUND",     (0, 0), (-1, 0), ROYAL),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, ICE2]),
        ("BACKGROUND",     (0, 4), (-1, 4), GOLD2),
        ("LINEBELOW",      (0, 0), (-1, -2), 0.5, BORDER),
        ("LINEBELOW",      (0, -1), (-1, -1), 0.5, BORDER),
        ("TOPPADDING",     (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING",  (0, 0), (-1, -1), 6),
        ("LEFTPADDING",    (0, 0), (-1, -1), 9),
        ("RIGHTPADDING",   (0, 0), (-1, -1), 9),
        ("VALIGN",         (0, 0), (-1, -1), "MIDDLE"),
    ]))

    bloco = KeepTogether([Paragraph("Resumo da Pesquisa", st["secao"]), t])
    return [bloco, Spacer(1, 12)]


# ══════════════════════════════════════════════════════════
#  ÁREA DE APROVAÇÃO
# ══════════════════════════════════════════════════════════
def _aprovacao(st, solicitante):
    obs_style = ParagraphStyle(
        "obs", fontSize=8.2, fontName="Helvetica-Bold", textColor=NAVY, leading=11,
    )
    linha_style = ParagraphStyle("linha", fontSize=9, alignment=TA_CENTER, textColor=BORDER)
    nome_style  = ParagraphStyle("nomeassin", fontSize=8, alignment=TA_CENTER, textColor=MUTED, leading=10.5)

    t = Table([
        [Paragraph("Observações / Recomendação:", obs_style), ""],
        ["", ""],
        [Paragraph("_" * 36, linha_style), Paragraph("_" * 36, linha_style)],
        [
            Paragraph(escape(str(solicitante or "Responsável pela Pesquisa")), nome_style),
            Paragraph("Aprovador", nome_style),
        ],
    ], colWidths=[W * 0.5, W * 0.5])

    t.setStyle(TableStyle([
        ("SPAN",          (0, 0), (1, 0)),
        ("BACKGROUND",    (0, 0), (-1, 0), ICE2),
        ("TOPPADDING",    (0, 0), (-1, 0), 6),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 6),
        ("TOPPADDING",    (0, 1), (-1, 1), 16),
        ("TOPPADDING",    (0, 2), (-1, 2), 4),
        ("BOTTOMPADDING", (0, 3), (-1, 3), 6),
        ("TOPPADDING",    (0, 3), (-1, 3), 2),
        ("LEFTPADDING",   (0, 0), (-1, -1), 10),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 10),
        ("LINEBELOW",     (0, 0), (-1, 0), 0.5, BORDER),
        ("BOX",           (0, 0), (-1, -1), 0.5, BORDER),
    ]))

    bloco_aprov = KeepTogether([
        Paragraph("Aprovação do Orçamento", st["secao"]),
        t,
        Spacer(1, 12),
        HRFlowable(width="100%", thickness=0.7, color=BORDER),
        Spacer(1, 5),
        Paragraph(
            f"Documento gerado automaticamente pelo {EMPRESA}  ·  "
            f"{datetime.now().strftime('%d/%m/%Y às %H:%M')}",
            st["rodape"],
        ),
    ])
    return [bloco_aprov]


# ══════════════════════════════════════════════════════════
#  MONTAGEM FINAL DO PDF
# ══════════════════════════════════════════════════════════
def gerar_pdf(produto, produtos, solicitante="", limite=6, curar=True):
    slug = _slug_arquivo(produto)
    nome_arquivo = f"orcamento_{slug}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.pdf"
    os.makedirs(PASTA_PDF, exist_ok=True)
    caminho = os.path.join(PASTA_PDF, nome_arquivo)

    todos = list(produtos or [])
    todos_validos = [p for p in todos if (p.get("preco") or 0) > 0]
    if curar:
        selecionados = selecionar_ofertas_pdf(todos, limite=limite)
    else:
        selecionados = sorted(
            [dict(p) for p in todos[:max(1, int(limite or 6))]],
            key=lambda p: (float(p.get("preco") or 0) == 0, float(p.get("preco") or 0)),
        )

    doc = SimpleDocTemplate(
        caminho, pagesize=A4,
        leftMargin=1.4 * cm, rightMargin=1.4 * cm,
        topMargin=1.2 * cm, bottomMargin=1.2 * cm,
    )

    st = _st()
    conteudo = []
    conteudo += _cabecalho(st, produto, solicitante)
    conteudo += _tabela_resultados(st, selecionados, total_original=len(todos), curado=curar)
    conteudo += _resumo(st, selecionados, todos_validos)
    conteudo += _aprovacao(st, solicitante)

    doc.build(conteudo)
    print(f"[PDF] Gerado: {caminho}")
    return caminho
