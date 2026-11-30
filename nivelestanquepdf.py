import io
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Flowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

CONFIG_TANQUES_PDF = [
    {"tanque": "STK-MOVIL", "altura": 50, "capacidad": 650},
    {"tanque": "MUECAS", "altura": 201, "capacidad": 5000},
    {"tanque": "STK- 03 Chook", "altura": 178, "capacidad": 4564},
    {"tanque": "stk-04 pelayo", "altura": 150, "capacidad": 2300},
    {"tanque": "STK- 05 GBA (S/A)", "altura": 191, "capacidad": 1700},
    {"tanque": "STK- 06", "altura": 191, "capacidad": 5000},
    {"tanque": "STK-07 PASCUA", "altura": 196, "capacidad": 5500},
    {"tanque": "STK- 08 GBA (Leche)", "altura": 109, "capacidad": 1700},
    {"tanque": "STK- 09 Sollish", "altura": 109, "capacidad": 1700},
    {"tanque": "STK- 10 Grageado", "altura": 90, "capacidad": 1000},
    {"tanque": "blanco", "altura": 0, "capacidad": 1000},
    {"tanque": "Tanque de licor", "altura": 115, "capacidad": 2000},
    {"tanque": "Tanque de illexao", "altura": 0, "capacidad": 0},
    {"tanque": "laurico", "altura": 94, "capacidad": 3000},
]

CAPACIDAD_CONCA_DEFAULT = 3000.0


def _to_float(valor: Any) -> Optional[float]:
    if valor is None:
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor).strip()
    if not texto or texto == "-":
        return None
    texto = (
        texto.replace(".", "").replace(",", ".")
        if texto.count(",") == 1 and texto.count(".") > 1
        else texto.replace(",", ".")
    )
    try:
        return float(texto)
    except ValueError:
        return None


def _formato_entero_ar(numero: Optional[float]) -> str:
    if numero is None:
        return "-"
    entero = int(round(numero))
    return f"{entero:,}".replace(",", ".")


def _formatear_fecha_pdf(valor: Any) -> str:
    if not valor:
        return "-"
    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y %H:%M")
    texto = str(valor).strip()
    try:
        dt = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        return dt.strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return texto


def _tiene_conca_con_chocolate(det: Dict[str, Any]) -> bool:
    if not det:
        return False
    nro_conca = det.get("nro_conca")
    kg_manual = _to_float(det.get("kg_manual")) or 0.0
    desc = str(det.get("descripcion") or "").strip().lower()

    hay_nro = nro_conca is not None and str(nro_conca).strip() not in ("", "-", "0")
    hay_kg = kg_manual > 0
    return (hay_nro or hay_kg) and ("chocolate" in desc)


class TarjetaCilindroFlowable(Flowable):
    """Dibuja una tarjeta vertical con cilindro, badge de porcentaje, kilos y producto (tanque o conca)."""

    def __init__(
        self,
        nombre: str,
        porcentaje: int,
        kilos: float,
        descripcion: str,
        es_conca: bool = False,
        width: float = 25.5 * mm,
        height: float = 64 * mm,
    ):
        super().__init__()
        self.nombre = nombre
        self.porcentaje = max(0, min(100, int(round(porcentaje))))
        self.kilos = kilos
        self.descripcion = (descripcion or "").strip() or "Sin producto"
        self.es_conca = es_conca
        self.width = width
        self.height = height

    def _partir_lineas(self, texto: str, max_chars: int = 16, max_lineas: int = 3) -> List[str]:
        palabras = texto.split()
        lineas: List[str] = []
        actual = ""
        for p in palabras:
            candidato = f"{actual} {p}".strip()
            if len(candidato) <= max_chars:
                actual = candidato
            else:
                if actual:
                    lineas.append(actual)
                actual = p[:max_chars]
                if len(lineas) == max_lineas:
                    break
        if actual and len(lineas) < max_lineas:
            lineas.append(actual)
        return lineas[:max_lineas]

    def draw(self):
        c = self.canv
        w = self.width
        h = self.height
        c.saveState()

        # Tarjeta contenedora
        borde_card = colors.HexColor("#d97706") if self.es_conca else colors.HexColor("#cbd5e1")
        fondo_card = colors.HexColor("#fffbeb") if self.es_conca else colors.HexColor("#f8fafc")
        c.setFillColor(fondo_card)
        c.setStrokeColor(borde_card)
        c.setLineWidth(0.8)
        c.roundRect(0.6 * mm, 0.6 * mm, w - 1.2 * mm, h - 1.2 * mm, 2 * mm, stroke=1, fill=1)

        # Badge superior de porcentaje
        badge_w = 11 * mm
        badge_h = 4.2 * mm
        badge_x = (w - badge_w) / 2
        badge_y = h - 6.2 * mm
        activo = self.porcentaje > 0 or self.kilos > 0
        c.setFillColor(colors.HexColor("#fef3c7") if activo else colors.HexColor("#e2e8f0"))
        c.setStrokeColor(colors.HexColor("#f59e0b") if activo else colors.HexColor("#cbd5e1"))
        c.setLineWidth(0.6)
        c.roundRect(badge_x, badge_y, badge_w, badge_h, 1.8 * mm, stroke=1, fill=1)

        c.setFont("Helvetica-Bold", 6.5)
        c.setFillColor(colors.HexColor("#b45309") if activo else colors.HexColor("#64748b"))
        c.drawCentredString(w / 2, badge_y + 1.2 * mm, f"{self.porcentaje}%")

        # Cilindro vertical
        cil_w = 15.5 * mm
        cil_h = 31 * mm
        cil_x = (w - cil_w) / 2
        cil_y = badge_y - cil_h - 2.2 * mm

        c.setFillColor(colors.HexColor("#dbe4ee"))
        c.setStrokeColor(colors.HexColor("#94a3b8"))
        c.setLineWidth(0.8)
        c.roundRect(cil_x, cil_y, cil_w, cil_h, 1.8 * mm, stroke=1, fill=1)

        # Relleno marrón chocolate
        if self.porcentaje > 0:
            relleno_h = max(3.5 * mm, (cil_h - 1.2 * mm) * (self.porcentaje / 100.0))
            c.setFillColor(colors.HexColor("#4a200c"))
            c.setStrokeColor(colors.HexColor("#3a1808"))
            c.setLineWidth(0.4)
            c.roundRect(
                cil_x + 0.5 * mm,
                cil_y + 0.5 * mm,
                cil_w - 1.0 * mm,
                relleno_h,
                1.4 * mm,
                stroke=1,
                fill=1,
            )

        # Etiqueta negra con kg adentro del cilindro
        if self.kilos > 0:
            tag_w = cil_w - 2.2 * mm
            tag_h = 4.0 * mm
            tag_x = cil_x + 1.1 * mm
            tag_y = cil_y + (cil_h * (self.porcentaje / 100.0) / 2) - (tag_h / 2)
            tag_y = max(cil_y + 1.5 * mm, min(cil_y + cil_h - tag_h - 1.5 * mm, tag_y))
            c.setFillColor(colors.HexColor("#1e1b18"))
            c.roundRect(tag_x, tag_y, tag_w, tag_h, 1 * mm, stroke=0, fill=1)
            c.setFont("Helvetica-Bold", 5.8)
            c.setFillColor(colors.white)
            c.drawCentredString(w / 2, tag_y + 1.1 * mm, f"{_formato_entero_ar(self.kilos)} kg")

        # Nombre del tanque o conca
        nombre_y = cil_y - 3.6 * mm
        c.setFont("Helvetica-Bold", 6.3)
        c.setFillColor(colors.HexColor("#0f172a"))
        c.drawCentredString(w / 2, nombre_y, self.nombre[:20])

        # Caja inferior con descripción del producto
        box_x = 1.8 * mm
        box_y = 1.8 * mm
        box_w = w - 3.6 * mm
        box_h = nombre_y - box_y - 1.8 * mm
        if box_h > 3 * mm:
            c.setFillColor(colors.HexColor("#f1f5f9"))
            c.setStrokeColor(colors.HexColor("#cbd5e1"))
            c.setLineWidth(0.5)
            c.roundRect(box_x, box_y, box_w, box_h, 1.2 * mm, stroke=1, fill=1)

            lineas = self._partir_lineas(self.descripcion, max_chars=17, max_lineas=3)
            c.setFont("Helvetica", 4.8)
            c.setFillColor(colors.HexColor("#475569") if self.descripcion != "Sin producto" else colors.HexColor("#94a3b8"))
            inicio_texto_y = box_y + box_h - 2.6 * mm
            for i, linea in enumerate(lineas):
                c.drawCentredString(w / 2, inicio_texto_y - i * 2.3 * mm, linea)

        c.restoreState()


def generar_pdf_planilla_blanca() -> io.BytesIO:
    """Genera la planilla A4 horizontal en blanco para registro manual en planta."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
    )

    styles = getSampleStyleSheet()
    estilo_titulo = ParagraphStyle(
        "TituloPlanilla",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#1e3a5f"),
        spaceAfter=6,
    )
    estilo_cabecera = ParagraphStyle(
        "CabeceraManual",
        parent=styles["Normal"],
        fontSize=10.5,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=12,
    )

    elementos = [
        Paragraph("PLANILLA DE NIVELES DE TANQUES — PLANTA CHOCOLATES", estilo_titulo),
        Paragraph(
            "<b>Fecha y Hora:</b> _____ / _____ / 202___ &nbsp;&nbsp; _____ : _____ hs "
            "&nbsp;&nbsp;&nbsp;&nbsp;|&nbsp;&nbsp;&nbsp;&nbsp; "
            "<b>Supervisor:</b> __________________________ "
            "&nbsp;&nbsp;&nbsp;&nbsp;|&nbsp;&nbsp;&nbsp;&nbsp; "
            "<b>Operario:</b> __________________________",
            estilo_cabecera,
        ),
    ]

    encabezados = [
        "TK",
        "Código",
        "Descripción",
        "Valor Medido",
        "N / CM",
        "N / %",
        "Cantidad (Kg)",
        "N° Conca",
        "Kg Conca / Manual",
        "TOTAL (Kg)",
    ]
    filas_tabla: List[List[Any]] = [encabezados]
    for cfg in CONFIG_TANQUES_PDF:
        filas_tabla.append([cfg["tanque"], "", "", "", "", "", "", "", "", ""])
    filas_tabla.append(["TOTAL GENERAL EN PLANTA:", "", "", "", "", "", "", "", "", ""])

    anchos_col = [36 * mm, 24 * mm, 64 * mm, 22 * mm, 16 * mm, 16 * mm, 25 * mm, 18 * mm, 28 * mm, 24 * mm]
    altos_fila = [9 * mm] + [9.5 * mm] * len(CONFIG_TANQUES_PDF) + [10 * mm]

    tabla = Table(filas_tabla, colWidths=anchos_col, rowHeights=altos_fila, repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8.5),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("FONTNAME", (0, 1), (0, -2), "Helvetica-Bold"),
        ("FONTSIZE", (0, 1), (0, -2), 9),
        ("ALIGN", (0, 1), (0, -2), "LEFT"),
        ("LEFTPADDING", (0, 1), (0, -2), 6),
        ("BACKGROUND", (0, 1), (0, -2), colors.HexColor("#f8fafc")),
        ("BACKGROUND", (3, 1), (3, -2), colors.HexColor("#fffbeb")),
        ("BACKGROUND", (7, 1), (8, -2), colors.HexColor("#fffbeb")),
        ("BACKGROUND", (9, 1), (9, -2), colors.HexColor("#f0fdf4")),
        ("SPAN", (0, -1), (5, -1)),
        ("ALIGN", (0, -1), (5, -1), "RIGHT"),
        ("RIGHTPADDING", (0, -1), (5, -1), 8),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, -1), (-1, -1), 9.5),
        ("BACKGROUND", (0, -1), (8, -1), colors.HexColor("#f1f5f9")),
        ("BACKGROUND", (9, -1), (9, -1), colors.HexColor("#dcfce7")),
        ("GRID", (0, 0), (-1, -1), 0.7, colors.HexColor("#475569")),
        ("LINEABOVE", (0, -1), (-1, -1), 1.3, colors.HexColor("#1e293b")),
    ]))
    elementos.append(tabla)

    doc.build(elementos)
    buffer.seek(0)
    return buffer


def generar_pdf_cantidad_tanques(relevamiento: Dict[str, Any]) -> io.BytesIO:
    """Genera el Informe Visual de Stock en Tanques (A4 vertical) incluyendo las concas con chocolate."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=10 * mm,
        rightMargin=10 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
    )

    styles = getSampleStyleSheet()
    rev_id = relevamiento.get("id", "")
    fecha_str = _formatear_fecha_pdf(relevamiento.get("fecha_hora"))
    supervisor = relevamiento.get("supervisor") or "-"
    operario = relevamiento.get("operario") or "-"

    detalles_lista: Iterable[Dict[str, Any]] = relevamiento.get("detalles") or []
    mapa_detalles: Dict[str, Dict[str, Any]] = {
        str(d.get("tanque") or "").strip().lower(): d
        for d in detalles_lista
        if str(d.get("tanque") or "").strip()
    }

    tarjetas: List[TarjetaCilindroFlowable] = []
    tanques_con_stock = 0
    total_stock_planta = 0.0

    # 1. Tarjetas de los 14 tanques principales
    for cfg in CONFIG_TANQUES_PDF:
        clave = cfg["tanque"].strip().lower()
        det = mapa_detalles.get(clave, {})
        altura = float(cfg.get("altura") or 0)
        capacidad = float(cfg.get("capacidad") or 0)

        valor_medido = _to_float(det.get("valor_medido"))
        kg_manual = _to_float(det.get("kg_manual")) or 0.0
        desc = str(det.get("descripcion") or "").strip()
        con_conca = _tiene_conca_con_chocolate(det)

        n_pct = 0
        cantidad = 0.0
        if valor_medido is not None and altura > 0:
            n_cm = max(0.0, altura - valor_medido)
            n_pct = int(round(min(100.0, max(0.0, (n_cm / altura) * 100.0))))
            cantidad = (capacidad / altura) * n_cm
        elif not con_conca and kg_manual > 0 and capacidad > 0:
            n_pct = int(round(min(100.0, max(0.0, (kg_manual / capacidad) * 100.0))))

        # Si tiene conca aparte con chocolate, el cilindro del tanque muestra solo la cantidad propia del tanque
        kg_tanque = cantidad if con_conca else (cantidad + kg_manual)
        if kg_tanque > 0:
            tanques_con_stock += 1
        total_stock_planta += cantidad + kg_manual

        tarjetas.append(
            TarjetaCilindroFlowable(
                nombre=cfg["tanque"],
                porcentaje=n_pct,
                kilos=kg_tanque,
                descripcion=desc,
                es_conca=False,
            )
        )

    # 2. Tarjetas adicionales para cada conca con chocolate
    for cfg in CONFIG_TANQUES_PDF:
        clave = cfg["tanque"].strip().lower()
        det = mapa_detalles.get(clave, {})
        if not _tiene_conca_con_chocolate(det):
            continue

        nro_conca = str(det.get("nro_conca") or "").strip()
        kg_manual = _to_float(det.get("kg_manual")) or 0.0
        desc = str(det.get("descripcion") or "").strip()
        nombre_conca = f"CONCA #{nro_conca}" if nro_conca and nro_conca != "0" else f"CONCA ({cfg['tanque']})"
        pct_conca = int(round(min(100.0, max(10.0, (kg_manual / CAPACIDAD_CONCA_DEFAULT) * 100.0)))) if kg_manual > 0 else 50

        tarjetas.append(
            TarjetaCilindroFlowable(
                nombre=nombre_conca,
                porcentaje=pct_conca,
                kilos=kg_manual,
                descripcion=desc,
                es_conca=True,
            )
        )

    # Banner superior marrón
    banner = Table(
        [
            [Paragraph(f"<b>INFORME DE STOCK EN TANQUES — RELEVAMIENTO #{rev_id}</b>", ParagraphStyle(
                "BannerTitle", parent=styles["Normal"], fontSize=13, textColor=colors.white
            ))],
            [Paragraph("Planta Chocolates  |  Estado Visual de Sala de Tanques", ParagraphStyle(
                "BannerSub", parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#fde68a")
            ))],
        ],
        colWidths=[190 * mm],
    )
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#4a2511")),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
    ]))

    # Barra de cabecera (Fecha, Supervisor, Operario)
    cabecera = Table(
        [[
            Paragraph(f"<b>Fecha y Hora:</b> {fecha_str}", ParagraphStyle("C1", fontSize=8.5)),
            Paragraph(f"<b>Supervisor:</b> {supervisor}", ParagraphStyle("C2", fontSize=8.5, alignment=1)),
            Paragraph(f"<b>Operario:</b> {operario}", ParagraphStyle("C3", fontSize=8.5, alignment=2)),
        ]],
        colWidths=[64 * mm, 63 * mm, 63 * mm],
    )
    cabecera.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
        ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#cbd5e1")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
    ]))

    # Grilla de 7 columnas (2 filas para los 14 tanques + fila extra si hay concas con chocolate)
    cols = 7
    filas_grid: List[List[Any]] = []
    for i in range(0, len(tarjetas), cols):
        fila = list(tarjetas[i:i + cols])
        while len(fila) < cols:
            fila.append("")
        filas_grid.append(fila)

    grilla = Table(filas_grid, colWidths=[27.1 * mm] * cols)
    grilla.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 1.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 1.5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))

    # Barra inferior verde de totales
    pie_totales = Table(
        [[
            Paragraph(
                f"<b>Tanques con stock: {tanques_con_stock} / {len(CONFIG_TANQUES_PDF)}</b>",
                ParagraphStyle("PieIzq", fontSize=9.5, textColor=colors.HexColor("#166534")),
            ),
            Paragraph(
                f"<b>TOTAL STOCK EN PLANTA: {_formato_entero_ar(total_stock_planta)} kg</b>",
                ParagraphStyle("PieDer", fontSize=11, textColor=colors.HexColor("#166534"), alignment=2),
            ),
        ]],
        colWidths=[85 * mm, 105 * mm],
    )
    pie_totales.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#dcfce7")),
        ("BOX", (0, 0), (-1, -1), 1.0, colors.HexColor("#22c55e")),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))

    elementos = [
        banner,
        Spacer(1, 3 * mm),
        cabecera,
        Spacer(1, 4 * mm),
        grilla,
        Spacer(1, 4 * mm),
        pie_totales,
    ]

    doc.build(elementos)
    buffer.seek(0)
    return buffer