import io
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


def _to_float(valor: Any) -> Optional[float]:
    if valor is None:
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor).strip()
    if not texto or texto == "-":
        return None
    texto = texto.replace(".", "").replace(",", ".") if texto.count(",") == 1 and texto.count(".") > 1 else texto.replace(",", ".")
    try:
        return float(texto)
    except ValueError:
        return None


def _formato_entero_ar(numero: Optional[float]) -> str:
    if numero is None:
        return "-"
    entero = int(round(numero))
    return f"{entero:,}".replace(",", ".")


def _es_conca_con_chocolate(nro_conca: Any, kg_manual: Optional[float], descripcion: str) -> bool:
    tiene_nro_conca = nro_conca is not None and str(nro_conca).strip() not in ("", "-", "0")
    tiene_kg_conca = kg_manual is not None and kg_manual > 0
    es_chocolate = "chocolate" in (descripcion or "").lower()
    return (tiene_nro_conca or tiene_kg_conca) and es_chocolate


class ConcaChocolateFlowable(Flowable):
    """Dibuja una conca con relleno de chocolate cuando hay conca asignada y contiene chocolate."""

    def __init__(
        self,
        nro_conca: Any = None,
        kg_conca: Optional[float] = None,
        descripcion: str = "",
        width: float = 34 * mm,
        height: float = 16 * mm,
    ):
        super().__init__()
        self.nro_conca = nro_conca
        self.kg_conca = kg_conca
        self.descripcion = descripcion or ""
        self.width = width
        self.height = height

    def draw(self):
        c = self.canv
        w = self.width
        h = self.height

        c.saveState()

        # Cuba / batea exterior
        margen_x = 1.5 * mm
        margen_y = 1.5 * mm
        cuba_w = w - 2 * margen_x
        cuba_h = h - 2 * margen_y

        # Relleno interior de chocolate
        relleno_h = cuba_h * 0.62
        c.setFillColor(colors.HexColor("#5c2a12"))
        c.setStrokeColor(colors.HexColor("#3b1808"))
        c.setLineWidth(0.6)
        c.roundRect(margen_x, margen_y, cuba_w, relleno_h, 2 * mm, stroke=1, fill=1)

        # Contorno de la conca
        c.setFillColor(colors.transparent)
        c.setStrokeColor(colors.HexColor("#1e293b"))
        c.setLineWidth(1.0)
        c.roundRect(margen_x, margen_y, cuba_w, cuba_h, 2.5 * mm, stroke=1, fill=0)

        # Etiqueta con N° Conca y/o Kg
        partes = []
        if self.nro_conca is not None and str(self.nro_conca).strip() not in ("", "-", "0"):
            partes.append(f"Conca #{str(self.nro_conca).strip()}")
        if self.kg_conca is not None and self.kg_conca > 0:
            partes.append(f"{_formato_entero_ar(self.kg_conca)} kg")

        etiqueta = " · ".join(partes) if partes else "Conca Choc."
        c.setFont("Helvetica-Bold", 6.5)
        c.setFillColor(colors.HexColor("#ffffff"))
        c.drawCentredString(w / 2, margen_y + (relleno_h / 2) - 2, etiqueta)

        c.restoreState()


def _calcular_fila(cfg: Dict[str, Any], det: Dict[str, Any]) -> Dict[str, Any]:
    altura = float(cfg.get("altura") or 0)
    capacidad = float(cfg.get("capacidad") or 0)

    codigo = str(det.get("codigo") or "").strip()
    descripcion = str(det.get("descripcion") or "").strip()
    valor_medido = _to_float(det.get("valor_medido"))
    nro_conca = det.get("nro_conca")
    kg_manual = _to_float(det.get("kg_manual"))

    n_cm: Optional[float] = None
    n_pct: Optional[float] = None
    cantidad: float = 0.0

    if valor_medido is not None and altura > 0:
        n_cm = max(0.0, altura - valor_medido)
        n_pct = min(100.0, max(0.0, (n_cm / altura) * 100.0))
        cantidad = (capacidad / altura) * n_cm
    elif kg_manual is not None and kg_manual > 0 and capacidad > 0:
        n_pct = min(100.0, max(0.0, (kg_manual / capacidad) * 100.0))

    kg_man_num = kg_manual if kg_manual is not None else 0.0
    total_kg = cantidad + kg_man_num
    tiene_dibujo_conca = _es_conca_con_chocolate(nro_conca, kg_man_num, descripcion)

    return {
        "tanque": cfg["tanque"],
        "codigo": codigo if codigo else "-",
        "descripcion": descripcion if descripcion else "-",
        "valor_medido_str": "-" if valor_medido is None else f"{valor_medido:g}",
        "n_cm_str": "-" if n_cm is None else str(int(round(n_cm))),
        "n_pct_str": "-" if n_pct is None else f"{int(round(n_pct))}%",
        "cantidad_num": cantidad,
        "cantidad_str": _formato_entero_ar(cantidad) if cantidad > 0 else "-",
        "nro_conca_str": "-" if nro_conca is None or str(nro_conca).strip() in ("", "0") else str(nro_conca).strip(),
        "kg_manual_num": kg_man_num,
        "kg_manual_str": _formato_entero_ar(kg_man_num) if kg_man_num > 0 else "-",
        "total_num": total_kg,
        "total_str": _formato_entero_ar(total_kg) if total_kg > 0 else "-",
        "tiene_dibujo_conca": tiene_dibujo_conca,
        "nro_conca": nro_conca,
        "descripcion_raw": descripcion,
    }


def _construir_estilo_base(num_filas_tanques: int, con_columna_conca_visual: bool = False) -> TableStyle:
    estilos = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8.5),
        ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("FONTNAME", (0, 1), (0, -2), "Helvetica-Bold"),
        ("FONTSIZE", (0, 1), (0, -2), 8.5),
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
        ("FONTSIZE", (0, -1), (-1, -1), 9.0),
        ("BACKGROUND", (0, -1), (8, -1), colors.HexColor("#f1f5f9")),
        ("BACKGROUND", (9, -1), (9, -1), colors.HexColor("#dcfce7")),
        ("GRID", (0, 0), (-1, -1), 0.7, colors.HexColor("#475569")),
        ("LINEABOVE", (0, -1), (-1, -1), 1.3, colors.HexColor("#1e293b")),
    ]
    if con_columna_conca_visual:
        estilos.append(("ALIGN", (10, 1), (10, -2), "CENTER"))
    return TableStyle(estilos)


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

    anchos_col = [
        36 * mm,
        24 * mm,
        64 * mm,
        22 * mm,
        16 * mm,
        16 * mm,
        25 * mm,
        18 * mm,
        28 * mm,
        24 * mm,
    ]
    altos_fila = [9 * mm] + [9.5 * mm] * len(CONFIG_TANQUES_PDF) + [10 * mm]

    tabla = Table(filas_tabla, colWidths=anchos_col, rowHeights=altos_fila, repeatRows=1)
    tabla.setStyle(_construir_estilo_base(len(CONFIG_TANQUES_PDF), con_columna_conca_visual=False))
    elementos.append(tabla)

    doc.build(elementos)
    buffer.seek(0)
    return buffer


def generar_pdf_cantidad_tanques(relevamiento: Dict[str, Any]) -> io.BytesIO:
    """Genera el PDF de cantidad en tanques y dibuja la conca con chocolate cuando aplique."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=10 * mm,
        rightMargin=10 * mm,
        topMargin=10 * mm,
        bottomMargin=10 * mm,
    )

    styles = getSampleStyleSheet()
    estilo_titulo = ParagraphStyle(
        "TituloCantidad",
        parent=styles["Heading1"],
        fontSize=14,
        textColor=colors.HexColor("#1e3a5f"),
        spaceAfter=4,
    )
    estilo_sub = ParagraphStyle(
        "SubCantidad",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#334155"),
        spaceAfter=8,
    )
    estilo_total = ParagraphStyle(
        "TotalCantidad",
        parent=styles["Normal"],
        fontSize=11,
        textColor=colors.HexColor("#166534"),
    )

    rev_id = relevamiento.get("id", "")
    fecha_hora = relevamiento.get("fecha_hora", "")
    supervisor = relevamiento.get("supervisor", "")
    operario = relevamiento.get("operario", "")

    detalles_lista: Iterable[Dict[str, Any]] = relevamiento.get("detalles") or []
    mapa_detalles: Dict[str, Dict[str, Any]] = {
        str(d.get("tanque") or "").strip().lower(): d
        for d in detalles_lista
        if str(d.get("tanque") or "").strip()
    }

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
        "Conca Choc.",
    ]
    filas_tabla: List[List[Any]] = [encabezados]
    altos_fila: List[float] = [8.5 * mm]

    suma_cant = 0.0
    suma_kg_man = 0.0
    suma_total = 0.0
    concas_chocolate: List[ConcaChocolateFlowable] = []

    for cfg in CONFIG_TANQUES_PDF:
        clave = cfg["tanque"].strip().lower()
        det = mapa_detalles.get(clave, {})
        calc = _calcular_fila(cfg, det)

        suma_cant += calc["cantidad_num"]
        suma_kg_man += calc["kg_manual_num"]
        suma_total += calc["total_num"]

        if calc["tiene_dibujo_conca"]:
            celda_conca: Any = ConcaChocolateFlowable(
                nro_conca=calc["nro_conca"],
                kg_conca=calc["kg_manual_num"],
                descripcion=calc["descripcion_raw"],
                width=26 * mm,
                height=11 * mm,
            )
            altos_fila.append(12.5 * mm)
            concas_chocolate.append(
                ConcaChocolateFlowable(
                    nro_conca=calc["nro_conca"],
                    kg_conca=calc["kg_manual_num"],
                    descripcion=f"{cfg['tanque']} - {calc['descripcion_raw']}",
                    width=36 * mm,
                    height=15 * mm,
                )
            )
        else:
            celda_conca = "-"
            altos_fila.append(8.0 * mm)

        filas_tabla.append([
            calc["tanque"],
            calc["codigo"],
            calc["descripcion"],
            calc["valor_medido_str"],
            calc["n_cm_str"],
            calc["n_pct_str"],
            calc["cantidad_str"],
            calc["nro_conca_str"],
            calc["kg_manual_str"],
            calc["total_str"],
            celda_conca,
        ])

    filas_tabla.append([
        "TOTAL GENERAL EN PLANTA:",
        "",
        "",
        "",
        "",
        "",
        _formato_entero_ar(suma_cant),
        "",
        _formato_entero_ar(suma_kg_man),
        f"{_formato_entero_ar(suma_total)} kg",
        "",
    ])
    altos_fila.append(9.5 * mm)

    anchos_col = [
        32 * mm,
        20 * mm,
        56 * mm,
        19 * mm,
        14 * mm,
        14 * mm,
        22 * mm,
        16 * mm,
        24 * mm,
        22 * mm,
        28 * mm,
    ]

    elementos: List[Any] = [
        Paragraph(f"PLANILLA TANQUES #{rev_id} — CANTIDAD EN TANQUES", estilo_titulo),
        Paragraph(
            f"<b>Fecha y Hora:</b> {fecha_hora} &nbsp;|&nbsp; "
            f"<b>Supervisor:</b> {supervisor} &nbsp;|&nbsp; "
            f"<b>Operario:</b> {operario}",
            estilo_sub,
        ),
    ]

    tabla = Table(filas_tabla, colWidths=anchos_col, rowHeights=altos_fila, repeatRows=1)
    tabla.setStyle(_construir_estilo_base(len(CONFIG_TANQUES_PDF), con_columna_conca_visual=True))
    elementos.append(tabla)
    elementos.append(Spacer(1, 6 * mm))
    elementos.append(Paragraph(f"<b>TOTAL STOCK CHOCOLATE: {_formato_entero_ar(suma_total)} kg</b>", estilo_total))

    if concas_chocolate:
        elementos.append(Spacer(1, 4 * mm))
        elementos.append(Paragraph("<b>CONCAS CON CHOCOLATE DETECTADAS:</b>", estilo_sub))
        elementos.append(Table([concas_chocolate], colWidths=[38 * mm] * len(concas_chocolate)))

    doc.build(elementos)
    buffer.seek(0)
    return buffer