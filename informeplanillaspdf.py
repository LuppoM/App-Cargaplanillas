from __future__ import annotations
import os
import sqlite3
from datetime import datetime
from io import BytesIO
from typing import Any, Dict, List, Optional

from reportlab.graphics.charts.barcharts import HorizontalBarChart, VerticalBarChart
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

DETENCIONES_INFO = [
    ("detencion_mecanico", "Mecánico", 1),
    ("detencion_electrico", "Eléctrico", 2),
    ("detencion_produccion", "Producción", 3),
    ("detencion_programacion", "Programación", 4),
    ("detencion_calidad", "Calidad", 5),
    ("detencion_limpieza", "Limpieza", 6),
    ("detencion_desarrollo", "Desarrollo", 7),
    ("detencion_abastecimiento", "Abastecimiento", 8),
    ("detencion_suministro", "Suministro", 9),
    ("detencion_alistamiento", "Alistamiento", 10),
    ("detencion_rrhh", "RRHH", 11),
    ("detencion_refrigerio", "Refrigerio", 12),
]

ORDEN_COLS_TABLA_DETEN = [
    "detencion_produccion",
    "detencion_refrigerio",
    "detencion_mecanico",
    "detencion_electrico",
    "detencion_calidad",
    "detencion_programacion",
    "detencion_limpieza",
    "detencion_abastecimiento",
    "detencion_desarrollo",
    "detencion_alistamiento",
    "detencion_rrhh",
    "detencion_suministro",
]


def _parse_fecha_dt(fecha_val: Any) -> Any:
    s = str(fecha_val or "").strip()[:10]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            pass
    return s


def _fecha_a_iso(fecha_val: Any) -> str:
    dt = _parse_fecha_dt(fecha_val)
    if isinstance(dt, datetime):
        return dt.strftime("%Y-%m-%d")
    return str(fecha_val or "").strip()[:10]


def _fecha_a_dmy(fecha_val: Any) -> str:
    dt = _parse_fecha_dt(fecha_val)
    if isinstance(dt, datetime):
        return dt.strftime("%d/%m/%Y")
    return str(fecha_val or "").strip()[:10]


def _normalizar_familia_planta(planta_val: Any) -> str:
    p = str(planta_val or "").strip().lower()
    if p in ("chocolate", "chocolates"):
        return "Chocolates"
    if p in ("golosina", "golosinas"):
        return "Golosinas"
    return str(planta_val or "").strip().capitalize()


def _fmt_num(val: float, dec: int = 1) -> str:
    s = f"{val:,.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def _cargar_teoricos_respaldo() -> List[Dict[str, Any]]:
    for mod_name in ("teoricosmodelo", "planillasmodelo", "modelos", "database", "db"):
        try:
            mod = __import__(mod_name)
            for fn_name in (
                "obtener_teoricos",
                "listar_teoricos",
                "get_teoricos",
                "obtener_todos_teoricos",
                "obtener_todos",
            ):
                if hasattr(mod, fn_name):
                    res = getattr(mod, fn_name)()
                    if isinstance(res, list) and res:
                        return res
                    if isinstance(res, dict) and isinstance(res.get("datos"), list) and res["datos"]:
                        return res["datos"]
        except Exception:
            pass

    db_url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if db_url:
        if db_url.startswith("postgres://"):
            db_url = db_url.replace("postgres://", "postgresql://", 1)
        try:
            import psycopg2  # type: ignore
            from psycopg2.extras import RealDictCursor  # type: ignore

            conn = psycopg2.connect(db_url)
            try:
                with conn.cursor(cursor_factory=RealDictCursor) as cur:
                    cur.execute(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'public' AND table_name ILIKE '%teorico%'"
                    )
                    tbl = cur.fetchone()
                    if tbl and tbl.get("table_name"):
                        cur.execute(f'SELECT * FROM "{tbl["table_name"]}"')
                        rows = [dict(r) for r in cur.fetchall()]
                        if rows:
                            return rows
            finally:
                conn.close()
        except Exception:
            pass

    base_dir = os.path.dirname(os.path.abspath(__file__))
    for fname in os.listdir(base_dir):
        if fname.endswith((".db", ".sqlite", ".sqlite3")):
            db_path = os.path.join(base_dir, fname)
            try:
                conn = sqlite3.connect(db_path)
                conn.row_factory = sqlite3.Row
                cur = conn.cursor()
                cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%teorico%'")
                tbl = cur.fetchone()
                if tbl:
                    cur.execute(f"SELECT * FROM {tbl[0]}")
                    rows = [dict(r) for r in cur.fetchall()]
                    conn.close()
                    if rows:
                        return rows
                conn.close()
            except Exception:
                pass
    return []


def _cargar_registros_ambas_plantas(fecha_desde: str, fecha_hasta: str) -> List[Dict[str, Any]]:
    f_desde = _fecha_a_iso(fecha_desde)
    f_hasta = _fecha_a_iso(fecha_hasta)
    todos: List[Dict[str, Any]] = []
    try:
        import planillasmodelo  # type: ignore

        for p_nom in ("chocolate", "golosinas"):
            try:
                res = planillasmodelo.obtener_planillas(p_nom, limit=10000)
            except TypeError:
                res = planillasmodelo.obtener_planillas(p_nom)
            lista = res.get("datos", []) if isinstance(res, dict) else (res or [])
            for r in lista:
                if isinstance(r, dict) and f_desde <= _fecha_a_iso(r.get("fecha")) <= f_hasta:
                    todos.append(r)
    except Exception:
        pass
    return todos


def _buscar_teorico(
    teoricos: Optional[List[Dict[str, Any]]],
    codigo: Any,
    centro_trabajo: Any,
) -> Optional[Dict[str, Any]]:
    cod = str(codigo or "").strip().lower()
    sec = str(centro_trabajo or "").strip().lower()
    if not cod or not teoricos:
        return None

    if sec:
        for t in teoricos:
            cod_m = str(t.get("codigo") or "").strip().lower() == cod
            sec_t = str(t.get("centro_trabajo") or t.get("sector") or t.get("linea") or "").strip().lower()
            if cod_m and sec_t == sec:
                return t

    for t in teoricos:
        if str(t.get("codigo") or "").strip().lower() == cod:
            return t
    return None


def _crear_grafico_barras_horizontal(
    titulo: str,
    etiquetas: List[str],
    valores: List[float],
    color_barra: str = "#1E3A5F",
    sufijo: str = "%",
    ancho: float = 136 * mm,
    alto: float = 95 * mm,
    margen_izq_etiqueta: float = 48 * mm,
) -> Drawing:
    d = Drawing(ancho, alto)
    d.add(
        String(
            4,
            alto - 11,
            titulo,
            fontName="Helvetica-Bold",
            fontSize=8.8,
            fillColor=colors.HexColor("#1E3A5F"),
        )
    )

    if not etiquetas:
        etiquetas = ["Sin datos"]
        valores = [0.0]

    etiquetas_inv = list(reversed(etiquetas))
    valores_inv = list(reversed(valores))

    bc = HorizontalBarChart()
    bc.x = margen_izq_etiqueta
    bc.y = 8 * mm
    bc.width = ancho - margen_izq_etiqueta - 14 * mm
    bc.height = alto - 20 * mm
    bc.data = [valores_inv]
    bc.categoryAxis.categoryNames = etiquetas_inv
    bc.categoryAxis.labels.fontName = "Helvetica"
    bc.categoryAxis.labels.fontSize = 6.5
    bc.categoryAxis.labels.dx = -3
    bc.valueAxis.valueMin = 0
    max_val = max(valores_inv) if valores_inv else 10.0
    bc.valueAxis.valueMax = max(max_val * 1.25, 10.0)
    bc.valueAxis.labels.fontName = "Helvetica"
    bc.valueAxis.labels.fontSize = 6.3
    bc.valueAxis.visibleGrid = True
    bc.valueAxis.gridStrokeColor = colors.HexColor("#E2E8F0")
    bc.bars[0].fillColor = colors.HexColor(color_barra)
    bc.bars[0].strokeColor = colors.HexColor(color_barra)
    bc.barLabelFormat = "%.1f%%" if sufijo == "%" else "%.1f"
    bc.barLabels.fontName = "Helvetica-Bold"
    bc.barLabels.fontSize = 6.2
    bc.barLabels.nudge = 6

    d.add(bc)
    return d


def _crear_grafico_barras_vertical(
    titulo: str,
    etiquetas: List[str],
    serie_real: List[float],
    serie_teor: Optional[List[float]] = None,
    color_1: str = "#1E3A5F",
    color_2: str = "#94A3B8",
    sufijo: str = "",
    ancho: float = 136 * mm,
    alto: float = 52 * mm,
) -> Drawing:
    d = Drawing(ancho, alto)
    d.add(
        String(
            4,
            alto - 11,
            titulo,
            fontName="Helvetica-Bold",
            fontSize=8.8,
            fillColor=colors.HexColor("#1E3A5F"),
        )
    )

    if not etiquetas:
        etiquetas = ["Sin datos"]
        serie_real = [0.0]

    bc = VerticalBarChart()
    bc.x = 18 * mm
    bc.y = 10 * mm
    bc.width = ancho - 23 * mm
    bc.height = alto - 22 * mm
    bc.data = [serie_real, serie_teor] if serie_teor is not None else [serie_real]
    bc.categoryAxis.categoryNames = etiquetas
    bc.categoryAxis.labels.fontName = "Helvetica-Bold"
    bc.categoryAxis.labels.fontSize = 7.2
    bc.valueAxis.valueMin = 0
    todos_v = serie_real + (serie_teor or [])
    max_v = max(todos_v) if todos_v else 10.0
    bc.valueAxis.valueMax = max(max_v * 1.28, 1.0)
    bc.valueAxis.labels.fontName = "Helvetica"
    bc.valueAxis.labels.fontSize = 6.5
    bc.valueAxis.visibleGrid = True
    bc.valueAxis.gridStrokeColor = colors.HexColor("#E2E8F0")

    bc.bars[0].fillColor = colors.HexColor(color_1)
    bc.bars[0].strokeColor = colors.HexColor(color_1)
    if serie_teor is not None and len(bc.bars) > 1:
        bc.bars[1].fillColor = colors.HexColor(color_2)
        bc.bars[1].strokeColor = colors.HexColor(color_2)

    bc.barLabelFormat = "%.2f%%" if sufijo == "%" else "%.0f"
    bc.barLabels.fontName = "Helvetica-Bold"
    bc.barLabels.fontSize = 6.5
    bc.barLabels.nudge = 5

    d.add(bc)
    return d


def _construir_seccion_planta(
    story: List[Any],
    nombre_planta: str,
    registros_planta: List[Dict[str, Any]],
    fecha_desde: str,
    fecha_hasta: str,
    teoricos: List[Dict[str, Any]],
    ancho_util: float,
    st_titulo: ParagraphStyle,
    st_subtitulo: ParagraphStyle,
    st_seccion: ParagraphStyle,
    st_celda: ParagraphStyle,
) -> None:
    resumen_sector: Dict[str, Dict[str, Any]] = {}
    detenciones_totales_min: Dict[str, float] = {nombre: 0.0 for _, nombre, _ in DETENCIONES_INFO}
    detalle_detenciones: List[Dict[str, Any]] = []

    tot_prod_kg = 0.0
    tot_teor_kg = 0.0
    tot_repro_kg = 0.0
    tot_deco_kg = 0.0
    tot_scrap_kg = 0.0
    tot_ct_flex_kg = 0.0
    tot_hs_prog = 0.0
    tot_min_deten = 0.0

    for reg in registros_planta:
        hs_prog = float(reg.get("horas_trabajadas") or 0)
        linea = str(reg.get("centro_trabajo") or "Sin Sector").strip()
        codigo_raw = str(reg.get("codigo") or "").strip()

        prod_kg = float(reg.get("kg_cajas_reales") or 0)
        repro_kg = float(reg.get("reproceso_kg") or 0)
        deco_kg = float(reg.get("decomiso_kg") or 0)
        scrap_kg = float(reg.get("scrap_flex_kg") or 0)

        teorico = _buscar_teorico(teoricos, codigo_raw, linea)

        dot_teor_maestro = float(teorico.get("dotacion") or 0) if teorico else 0.0
        dot_teor = dot_teor_maestro if dot_teor_maestro > 0 else float(reg.get("dotacion_teorica") or 0)

        dot_real_raw = reg.get("dotacion_real")
        dot_real = (
            float(dot_real_raw)
            if dot_real_raw is not None and str(dot_real_raw).strip() != ""
            else 0.0
        )

        kg_teorico = 0.0
        ct_flex = 0.0

        if teorico:
            uxb = float(teorico.get("uxb") or 0)
            peso_t = float(teorico.get("peso") or 0)
            bultos_h = float(teorico.get("bultos_hora") or 0)
            kg_teoricos_hora = float(teorico.get("kg_teoricos") or 0) or (uxb * peso_t * bultos_h)

            if dot_real > 0 and dot_teor > 0:
                kg_teorico = kg_teoricos_hora * hs_prog * (dot_real / dot_teor)
            else:
                kg_teorico = kg_teoricos_hora * hs_prog

            unidades_equiv = (prod_kg / peso_t) if peso_t > 0 else 0.0
            ct_unit = float(
                teorico.get("flex_unid_kg")
                or teorico.get("ct_flex")
                or teorico.get("consumo_flex")
                or 0
            )
            if ct_unit > 0 and unidades_equiv > 0:
                ct_flex = ct_unit * unidades_equiv

        min_deten_fila = sum(float(reg.get(col_name) or 0) for col_name in ORDEN_COLS_TABLA_DETEN)

        tot_prod_kg += prod_kg
        tot_teor_kg += kg_teorico
        tot_repro_kg += repro_kg
        tot_deco_kg += deco_kg
        tot_scrap_kg += scrap_kg
        tot_ct_flex_kg += ct_flex
        tot_hs_prog += hs_prog
        tot_min_deten += min_deten_fila

        if linea not in resumen_sector:
            resumen_sector[linea] = {
                "sector": linea,
                "hs_prog": 0.0,
                "prod_kg": 0.0,
                "teor_kg": 0.0,
                "repro_kg": 0.0,
                "deco_kg": 0.0,
                "scrap_kg": 0.0,
                "ct_flex": 0.0,
                "min_deten": 0.0,
            }
        d_acc = resumen_sector[linea]
        d_acc["hs_prog"] += hs_prog
        d_acc["prod_kg"] += prod_kg
        d_acc["teor_kg"] += kg_teorico
        d_acc["repro_kg"] += repro_kg
        d_acc["deco_kg"] += deco_kg
        d_acc["scrap_kg"] += scrap_kg
        d_acc["ct_flex"] += ct_flex
        d_acc["min_deten"] += min_deten_fila

        obs_por_taller: Dict[str, str] = {}
        if isinstance(reg.get("detenciones"), list):
            for d in reg["detenciones"]:
                t_nom = str(d.get("taller") or "").strip().lower()
                obs_txt = str(d.get("descripcion") or "").strip()
                if t_nom:
                    obs_por_taller[t_nom] = obs_txt

        for col_k, nom_t, _ in DETENCIONES_INFO:
            mins = float(reg.get(col_k) or 0)
            detenciones_totales_min[nom_t] += mins
            if mins > 0:
                detalle_detenciones.append({
                    "id": reg.get("id") or "-",
                    "fecha": _fecha_a_dmy(reg.get("fecha")),
                    "turno": str(reg.get("turno") or "-")[:3],
                    "sector": linea,
                    "taller": nom_t,
                    "minutos": mins,
                    "obs": obs_por_taller.get(nom_t.lower(), "") or "-",
                })

    # -------------------------------------------------------------------------
    # HOJA 1 DE LA PLANTA: BANNER + KPIs + 4 GRÁFICOS EN GRILLA 2x2
    # -------------------------------------------------------------------------
    banner_data = [
        [
            Paragraph(
                f"INFORME EJECUTIVO DE PRODUCCIÓN — {nombre_planta.upper()} ({_fecha_a_dmy(fecha_desde)} al {_fecha_a_dmy(fecha_hasta)})",
                st_titulo,
            )
        ],
        [
            Paragraph(
                f"Planta: {nombre_planta}  |  Planillas analizadas: {len(registros_planta)}  |  Emitido: {datetime.now().strftime('%d/%m/%Y %H:%M')}",
                st_subtitulo,
            )
        ],
    ]
    t_banner = Table(banner_data, colWidths=[ancho_util])
    t_banner.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
            ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#334155")),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, 0), 5),
            ("BOTTOMPADDING", (0, 0), (-1, 0), 3),
            ("TOPPADDING", (0, 1), (-1, 1), 3),
            ("BOTTOMPADDING", (0, 1), (-1, 1), 4),
        ])
    )
    story.append(t_banner)
    story.append(Spacer(1, 3 * mm))

    efic_global = (tot_prod_kg / tot_teor_kg * 100.0) if tot_teor_kg > 0 else 0.0
    repro_pct_g = (tot_repro_kg / tot_prod_kg * 100.0) if tot_prod_kg > 0 else 0.0
    deco_pct_g = (tot_deco_kg / tot_prod_kg * 100.0) if tot_prod_kg > 0 else 0.0
    scrap_pct_g = (tot_scrap_kg / tot_ct_flex_kg * 100.0) if (tot_scrap_kg > 0 and tot_ct_flex_kg > 0) else 0.0
    incid_pct_g = (tot_min_deten / (tot_hs_prog * 60.0) * 100.0) if tot_hs_prog > 0 else 0.0
    rend_global = (efic_global + repro_pct_g + deco_pct_g + incid_pct_g) if tot_hs_prog > 0 else 0.0

    kpi_headers = [
        "PRODUCCIÓN REAL",
        "PRODUCCIÓN TEÓRICA",
        "EFICIENCIA",
        "RENDIMIENTO",
        "MERMAS TOTALES",
        "DETENCIONES",
    ]
    kpi_values = [
        f"{_fmt_num(tot_prod_kg, 1)} Kg",
        f"{_fmt_num(tot_teor_kg, 1)} Kg",
        f"{_fmt_num(efic_global, 1)}%",
        f"{_fmt_num(rend_global, 1)}%",
        f"{_fmt_num(tot_repro_kg + tot_deco_kg + tot_scrap_kg, 1)} Kg",
        f"{_fmt_num(tot_min_deten / 60.0, 1)} hs ({_fmt_num(incid_pct_g, 1)}%)",
    ]
    w_card = ancho_util / 6.0
    t_kpis = Table([kpi_headers, kpi_values], colWidths=[w_card] * 6)
    t_kpis.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F1F5F9")),
            ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#CBD5E1")),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 6.8),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#475569")),
            ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 1), (-1, 1), 10.5),
            ("TEXTCOLOR", (0, 1), (-1, 1), colors.HexColor("#1E3A5F")),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("TOPPADDING", (0, 0), (-1, 0), 3),
            ("BOTTOMPADDING", (0, 1), (-1, 1), 4),
        ])
    )
    story.append(t_kpis)
    story.append(Spacer(1, 3 * mm))

    # Fila Superior de Gráficos
    w_half = (ancho_util - 3 * mm) / 2.0
    g_planta = _crear_grafico_barras_vertical(
        titulo=f"1. Producción Real vs. Teórica — {nombre_planta} (Kg)",
        etiquetas=[nombre_planta],
        serie_real=[round(tot_prod_kg, 1)],
        serie_teor=[round(tot_teor_kg, 1)],
        color_1="#1E3A5F",
        color_2="#94A3B8",
        ancho=w_half - 2 * mm,
        alto=52 * mm,
    )

    g_mermas = _crear_grafico_barras_vertical(
        titulo=f"2. Desglose de Mermas — {nombre_planta} (% s/ Prod.)",
        etiquetas=["Reproceso", "Decomiso", "Scrap Flex"],
        serie_real=[round(repro_pct_g, 2), round(deco_pct_g, 2), round(scrap_pct_g, 2)],
        serie_teor=None,
        color_1="#D97706",
        sufijo="%",
        ancho=w_half - 2 * mm,
        alto=52 * mm,
    )

    t_graf_top = Table([[g_planta, "", g_mermas]], colWidths=[w_half, 3 * mm, w_half])
    t_graf_top.setStyle(
        TableStyle([
            ("BOX", (0, 0), (0, 0), 0.6, colors.HexColor("#CBD5E1")),
            ("BOX", (2, 0), (2, 0), 0.6, colors.HexColor("#CBD5E1")),
            ("LEFTPADDING", (0, 0), (-1, -1), 1),
            ("RIGHTPADDING", (0, 0), (-1, -1), 1),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ])
    )
    story.append(t_graf_top)
    story.append(Spacer(1, 3 * mm))

    # Fila Inferior de Gráficos
    sectores_ord = sorted(
        resumen_sector.values(),
        key=lambda x: (x["prod_kg"] / x["teor_kg"]) if x["teor_kg"] > 0 else 0.0,
        reverse=True,
    )
    etiquetas_sec = [s["sector"] for s in sectores_ord]
    valores_sec = [
        round((s["prod_kg"] / s["teor_kg"] * 100.0), 1) if s["teor_kg"] > 0 else 0.0
        for s in sectores_ord
    ]

    det_activas = [(nom, mins) for nom, mins in detenciones_totales_min.items() if mins > 0]
    det_activas.sort(key=lambda x: x[1], reverse=True)
    etiquetas_det = [d[0] for d in det_activas]
    valores_det = [
        round((d[1] / (tot_hs_prog * 60.0) * 100.0), 2) if tot_hs_prog > 0 else 0.0
        for d in det_activas
    ]

    g_sectores = _crear_grafico_barras_horizontal(
        titulo=f"3. Eficiencia por Línea / Sector — {nombre_planta} (%)",
        etiquetas=etiquetas_sec,
        valores=valores_sec,
        color_barra="#0D9488",
        sufijo="%",
        ancho=w_half - 2 * mm,
        alto=96 * mm,
        margen_izq_etiqueta=48 * mm,
    )
    g_detenciones = _crear_grafico_barras_horizontal(
        titulo=f"4. Incidencia de Detenciones — {nombre_planta} (%)",
        etiquetas=etiquetas_det,
        valores=valores_det,
        color_barra="#DC2626",
        sufijo="%",
        ancho=w_half - 2 * mm,
        alto=96 * mm,
        margen_izq_etiqueta=36 * mm,
    )

    t_graf_bot = Table([[g_sectores, "", g_detenciones]], colWidths=[w_half, 3 * mm, w_half])
    t_graf_bot.setStyle(
        TableStyle([
            ("BOX", (0, 0), (0, 0), 0.6, colors.HexColor("#CBD5E1")),
            ("BOX", (2, 0), (2, 0), 0.6, colors.HexColor("#CBD5E1")),
            ("LEFTPADDING", (0, 0), (-1, -1), 1),
            ("RIGHTPADDING", (0, 0), (-1, -1), 1),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ])
    )
    story.append(t_graf_bot)

    # -------------------------------------------------------------------------
    # HOJA 2 DE LA PLANTA: RESUMEN POR SECTOR + DETENCIONES
    # -------------------------------------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph(f"5. RESUMEN POR LÍNEA / SECTOR — {nombre_planta.upper()}", st_seccion))

    hdr_res_sec = [
        "Línea / Sector",
        "Hs Prog.",
        "Prod. Real (Kg)",
        "Prod. Teórica (Kg)",
        "% Eficiencia",
        "Reproceso (Kg)",
        "Decomiso (Kg)",
        "Scrap (Kg)",
        "Deten. (hs)",
        "% Incid.",
        "% Rendim.",
    ]
    filas_res_sec = [hdr_res_sec]
    for s in sectores_ord:
        ef_s = (s["prod_kg"] / s["teor_kg"] * 100.0) if s["teor_kg"] > 0 else 0.0
        rep_s = (s["repro_kg"] / s["prod_kg"] * 100.0) if s["prod_kg"] > 0 else 0.0
        dec_s = (s["deco_kg"] / s["prod_kg"] * 100.0) if s["prod_kg"] > 0 else 0.0
        inc_s = (s["min_deten"] / (s["hs_prog"] * 60.0) * 100.0) if s["hs_prog"] > 0 else 0.0
        ren_s = (ef_s + rep_s + dec_s + inc_s) if s["hs_prog"] > 0 else 0.0
        filas_res_sec.append([
            s["sector"],
            _fmt_num(s["hs_prog"], 1),
            _fmt_num(s["prod_kg"], 1),
            _fmt_num(s["teor_kg"], 1),
            f"{_fmt_num(ef_s, 1)}%",
            _fmt_num(s["repro_kg"], 1),
            _fmt_num(s["deco_kg"], 1),
            _fmt_num(s["scrap_kg"], 2),
            _fmt_num(s["min_deten"] / 60.0, 2),
            f"{_fmt_num(inc_s, 1)}%",
            f"{_fmt_num(ren_s, 1)}%",
        ])

    filas_res_sec.append([
        f"TOTAL {nombre_planta.upper()}",
        _fmt_num(tot_hs_prog, 1),
        _fmt_num(tot_prod_kg, 1),
        _fmt_num(tot_teor_kg, 1),
        f"{_fmt_num(efic_global, 1)}%",
        _fmt_num(tot_repro_kg, 1),
        _fmt_num(tot_deco_kg, 1),
        _fmt_num(tot_scrap_kg, 2),
        _fmt_num(tot_min_deten / 60.0, 2),
        f"{_fmt_num(incid_pct_g, 1)}%",
        f"{_fmt_num(rend_global, 1)}%",
    ])

    col_w_sec = [
        52 * mm, 17 * mm, 27 * mm, 28 * mm, 21 * mm,
        24 * mm, 24 * mm, 20 * mm, 22 * mm, 22 * mm, 24 * mm,
    ]
    t_sec = Table(filas_res_sec, colWidths=col_w_sec, repeatRows=1)
    t_sec.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 7.0),
            ("ALIGN", (0, 0), (-1, 0), "CENTER"),
            ("FONTNAME", (0, 1), (-1, -2), "Helvetica"),
            ("FONTSIZE", (0, 1), (-1, -2), 6.8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F8FAFC")]),
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#DBEAFE")),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, -1), (-1, -1), 7.2),
            ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
            ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
            ("TOPPADDING", (0, 0), (-1, -1), 2.2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2.2),
        ])
    )
    story.append(t_sec)

    if detalle_detenciones:
        story.append(Spacer(1, 4 * mm))
        story.append(Paragraph(f"6. DETALLE DE DETENCIONES — {nombre_planta.upper()}", st_seccion))
        hdr_d = ["ID", "Fecha", "Turno", "Sector", "Motivo / Taller", "Min", "Observación"]
        rows_d = [hdr_d]
        for dd in detalle_detenciones:
            rows_d.append([
                str(dd["id"]),
                dd["fecha"],
                dd["turno"],
                dd["sector"],
                dd["taller"],
                _fmt_num(dd["minutos"], 0),
                Paragraph(dd["obs"], st_celda),
            ])
        t_det = Table(
            rows_d,
            colWidths=[14 * mm, 20 * mm, 14 * mm, 42 * mm, 30 * mm, 13 * mm, 148 * mm],
            repeatRows=1,
        )
        t_det.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 6.8),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 1), (-1, -1), 6.5),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("ALIGN", (0, 1), (2, -1), "CENTER"),
                ("ALIGN", (5, 1), (5, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 1.8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 1.8),
            ])
        )
        story.append(t_det)


def generar_pdf_informe_planillas(
    registros: List[Dict[str, Any]],
    fecha_desde: str,
    fecha_hasta: str,
    planta: Optional[str] = None,
    teoricos: Optional[List[Dict[str, Any]]] = None,
) -> BytesIO:
    if not teoricos:
        teoricos = _cargar_teoricos_respaldo()

    # Si no se filtró por una planta específica, carga ambas para armar cada sección por separado
    filtro_planta = _normalizar_familia_planta(planta) if planta and planta.lower() not in ("ambas", "todas", "general") else None

    if not filtro_planta:
        plantas_presentes = {
            _normalizar_familia_planta(r.get("planta"))
            for r in (registros or [])
            if isinstance(r, dict)
        }
        if len(plantas_presentes) < 2:
            combinados = _cargar_registros_ambas_plantas(fecha_desde, fecha_hasta)
            if combinados:
                por_id: Dict[Any, Dict[str, Any]] = {}
                sin_id: List[Dict[str, Any]] = []
                for r in (registros or []) + combinados:
                    if not isinstance(r, dict):
                        continue
                    rid = r.get("id")
                    if rid is not None:
                        por_id[rid] = r
                    else:
                        sin_id.append(r)
                registros = list(por_id.values()) + sin_id

    registros_ord = sorted(
        registros or [],
        key=lambda r: (
            _normalizar_familia_planta(r.get("planta")),
            _fecha_a_iso(r.get("fecha")),
            str(r.get("turno") or ""),
            str(r.get("centro_trabajo") or ""),
            int(r.get("id") or 0),
        ),
    )

    # Agrupar estrictamente por planta
    por_planta: Dict[str, List[Dict[str, Any]]] = {}
    for r in registros_ord:
        if not isinstance(r, dict):
            continue
        fam = _normalizar_familia_planta(r.get("planta")) or "Sin Planta"
        if filtro_planta and fam != filtro_planta:
            continue
        por_planta.setdefault(fam, []).append(r)

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=8 * mm,
        rightMargin=8 * mm,
        topMargin=8 * mm,
        bottomMargin=8 * mm,
        title=f"Informe de Producción {fecha_desde} a {fecha_hasta}",
    )

    styles = getSampleStyleSheet()
    st_titulo = ParagraphStyle(
        "TituloInforme",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=12.5,
        textColor=colors.white,
        leading=15,
    )
    st_subtitulo = ParagraphStyle(
        "SubtituloInforme",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        textColor=colors.HexColor("#E2E8F0"),
        leading=10,
    )
    st_seccion = ParagraphStyle(
        "SeccionTitulo",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=9.5,
        textColor=colors.HexColor("#1E3A5F"),
        spaceBefore=2,
        spaceAfter=3,
    )
    st_celda = ParagraphStyle(
        "CeldaTexto",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=6.5,
        leading=7.8,
        textColor=colors.HexColor("#0F172A"),
    )

    story: List[Any] = []
    ancho_util = landscape(A4)[0] - 16 * mm

    orden_plantas = sorted(por_planta.keys())
    if not orden_plantas:
        story.append(Paragraph("Sin registros para el período y planta seleccionados.", st_seccion))
    else:
        for idx, nom_p in enumerate(orden_plantas):
            if idx > 0:
                story.append(PageBreak())
            _construir_seccion_planta(
                story=story,
                nombre_planta=nom_p,
                registros_planta=por_planta[nom_p],
                fecha_desde=fecha_desde,
                fecha_hasta=fecha_hasta,
                teoricos=teoricos,
                ancho_util=ancho_util,
                st_titulo=st_titulo,
                st_subtitulo=st_subtitulo,
                st_seccion=st_seccion,
                st_celda=st_celda,
            )

    doc.build(story)
    buffer.seek(0)
    return buffer