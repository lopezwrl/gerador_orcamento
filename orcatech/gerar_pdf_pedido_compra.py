from datetime import datetime
import os
from xml.sax.saxutils import escape

from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .gerar_pdf import (
    BORDER,
    EMPRESA,
    ICE2,
    NAVY,
    PASTA_PDF,
    SLOGAN,
    TEAL2,
    W,
    WHITE,
    _st,
)


def _brl(valor):
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def gerar_pdf_pedido_compra(pedido, caminho_saida=None):
    caminho = caminho_saida or os.path.join(
        PASTA_PDF, f"pedido_compra_{pedido.numero}.pdf"
    )
    os.makedirs(os.path.dirname(caminho) or ".", exist_ok=True)
    documento = SimpleDocTemplate(
        caminho,
        pagesize=A4,
        leftMargin=1.4 * cm,
        rightMargin=1.4 * cm,
        topMargin=1.2 * cm,
        bottomMargin=1.2 * cm,
    )
    st = _st()
    cell_dir = ParagraphStyle(
        "cell_dir",
        parent=st["cell"],
        alignment=TA_RIGHT,
    )
    th_dir = ParagraphStyle(
        "th_dir",
        parent=st["th"],
        alignment=TA_RIGHT,
    )
    total_style = ParagraphStyle(
        "total_pedido",
        fontSize=12.5,
        fontName="Helvetica-Bold",
        textColor=NAVY,
        alignment=TA_RIGHT,
        leading=15,
    )

    cabecalho = Table(
        [[
            [
                Paragraph(EMPRESA, st["marca"]),
                Paragraph(escape(SLOGAN), st["slogan"]),
            ],
            [
                Paragraph("PEDIDO DE COMPRA", st["doc_titulo"]),
                Paragraph(f"Nº {escape(pedido.numero)}", st["doc_num"]),
            ],
        ]],
        colWidths=[W * 0.55, W * 0.45],
    )
    cabecalho.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 0),
    ]))

    metadados = [
        ("ORÇAMENTO", escape(pedido.orcamento.numero)),
        ("FORNECEDOR", escape(pedido.snapshot_fornecedor_nome)),
        ("STATUS", escape(pedido.status.replace("_", " ").title())),
        ("EMITIDO EM", pedido.criado_em.strftime("%d/%m/%Y %H:%M")),
        (
            "ENTREGA PREVISTA",
            pedido.data_entrega.strftime("%d/%m/%Y") if pedido.data_entrega else "Não definida",
        ),
        ("NOTA FISCAL", escape(pedido.nota_fiscal or "Não informada")),
    ]
    tabela_meta = Table(
        [[Paragraph(k, st["meta_k"]), Paragraph(v, st["meta_v"])] for k, v in metadados],
        colWidths=[W * 0.27, W * 0.73],
        style=TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), ICE2),
            ("LINEBELOW", (0, 0), (-1, -2), 0.5, BORDER),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]),
    )

    linhas = [[
        Paragraph("Produto", st["th"]),
        Paragraph("Qtd.", st["th_centro"]),
        Paragraph("Unitário", th_dir),
        Paragraph("Frete", th_dir),
        Paragraph("Subtotal", th_dir),
    ]]
    for item in pedido.itens:
        linhas.append([
            Paragraph(escape(item.nome_produto[:95]), st["cell"]),
            Paragraph(str(item.quantidade), st["cell_centro"]),
            Paragraph(_brl(item.preco_unitario), cell_dir),
            Paragraph(_brl(item.frete), cell_dir),
            Paragraph(_brl(item.subtotal), cell_dir),
        ])

    tabela_itens = Table(
        linhas,
        colWidths=[W * 0.44, W * 0.08, W * 0.16, W * 0.14, W * 0.18],
        repeatRows=1,
        style=TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, ICE2]),
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 6.5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6.5),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ]),
    )

    tabela_total = Table(
        [["", Paragraph(f"TOTAL DO PEDIDO: {_brl(pedido.total)}", total_style)]],
        colWidths=[W * 0.45, W * 0.55],
        style=TableStyle([
            ("BACKGROUND", (1, 0), (1, 0), TEAL2),
            ("TOPPADDING", (0, 0), (-1, -1), 9),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
            ("RIGHTPADDING", (1, 0), (1, 0), 12),
            ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ]),
    )

    elementos = [
        cabecalho,
        Spacer(1, 7),
        HRFlowable(width="100%", thickness=2, color=NAVY),
        Spacer(1, 9),
        tabela_meta,
        Spacer(1, 12),
        Paragraph("Itens do pedido", st["secao"]),
        tabela_itens,
        Spacer(1, 10),
        tabela_total,
    ]
    if pedido.condicoes_comerciais:
        elementos.extend([
            Spacer(1, 10),
            Paragraph(
                "<b>Condições comerciais:</b> " + escape(pedido.condicoes_comerciais),
                st["meta_v"],
            ),
        ])
    elementos.extend([
        Spacer(1, 16),
        HRFlowable(width="100%", thickness=0.7, color=BORDER),
        Spacer(1, 5),
        Paragraph(
            f"Documento gerado automaticamente pelo {EMPRESA}  ·  "
            f"{datetime.now().strftime('%d/%m/%Y às %H:%M')}",
            st["rodape"],
        ),
    ])
    documento.build(elementos)
    return caminho
