from __future__ import annotations
import os
import sqlite3
from datetime import datetime
from io import BytesIO
from typing import Any, Dict, List, Optional

import openpyxl
from openpyxl.chart import BarChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

DETENCIONES_INFO = [
    ("detencion_mecanico", "Mecánico", 1, "Fallas mecánicas o ajustes en equipos."),
    ("detencion_electrico", "Eléctrico", 2, "Problemas eléctricos o electrónicos en equipos."),
    ("detencion_produccion", "Producción", 3, "Errores operativos o fallas de ejecución."),
    ("detencion_programacion", "Programación", 4, "Cambios de producto o configuración de línea."),
    ("detencion_calidad", "Calidad", 5, "Parada por desvíos de calidad en producto o insumo."),
    ("detencion_limpieza", "Limpieza", 6, "Limpieza y sanitización de línea o sector."),
    ("detencion_desarrollo", "Desarrollo", 7, "Falta de especificación técnica o receta."),
    ("detencion_abastecimiento", "Abastecimiento", 8, "Falta de materia prima o insumos."),
    ("detencion_suministro", "Suministro", 9, "Fallas en energía, agua, aire comprimido o vapor."),
    ("detencion_alistamiento", "Alistamiento", 10, "Preparación previa al arranque de producción."),
    ("detencion_rrhh", "RRHH", 11, "Capacitaciones, auditorías o falta de personal."),
    ("detencion_refrigerio", "Refrigerio", 12, "Tiempo destinado a refrigerio del personal."),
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

HEADERS_TABLA = [
    "Mes",                      # A (1)
    "Fecha",                    # B (2)
    "TURNO",                    # C (3)
    "H/Prog",                   # D (4)
    "Linea",                    # E (5)
    "Familia",                  # F (6)
    "Marca",                    # G (7)
    "TIPO",                     # H (8)
    "Codigo",                   # I (9)
    "Descripcion del Producto", # J (10)
    "Produccion BU",            # K (11)
    "KG/ T",                    # L (12)
    "Produccion KG",            # M (13)
    "% Eficiencia",             # N (14)
    "Reproceso KG",             # O (15)
    "% Reproceso",              # P (16)
    "Decomiso KG",              # Q (17)
    "% Decomiso",               # R (18)
    "Peso Promedio",            # S (19)
    "KG Desvio Peso",           # T (20)
    "% Desvio Peso",            # U (21)
    "Scrap KG",                 # V (22)
    "CT de Flex KG",            # W (23)
    "% Scrap",                  # X (24)
    "Producción",               # Y (25)
    "Refrigerio",               # Z (26)
    "Mecánico",                 # AA (27)
    "Eléctrico",                # AB (28)
    "Calidad",                  # AC (29)
    "Programación",             # AD (30)
    "Limpieza",                 # AE (31)
    "Abastecimiento",           # AF (32)
    "Desarrollo",               # AG (33)
    "Alistamiento",             # AH (34)
    "RRHH",                     # AI (35)
    "Suministro",               # AJ (36)
    "Total Deten (min)",        # AK (37)
    "% Incidencia",             # AL (38)
    "HH x HR",                  # AM (39)
    "HH x FI",                  # AN (40)
    "Dotación Real",            # AO (41)
    "Nº DE REGISTRO",           # AP (42)
    "% RENDIMIENTO",            # AQ (43)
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


def _normalizar_familia_planta(planta_val: Any) -> str:
    p = str(planta_val or "").strip().lower()
    if p in ("chocolate", "chocolates"):
        return "Chocolates"
    if p in ("golosina", "golosinas"):
        return "Golosinas"
    return str(planta_val or "").strip().capitalize()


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

        try:
            import psycopg  # type: ignore
            from psycopg.rows import dict_row  # type: ignore

            with psycopg.connect(db_url, row_factory=dict_row) as conn:
                with conn.cursor() as cur:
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


def generar_pdf_informe_planillas(
    registros: List[Dict[str, Any]],
    fecha_desde: str,
    fecha_hasta: str,
    planta: Optional[str] = None,
    teoricos: Optional[List[Dict[str, Any]]] = None,
) -> BytesIO:
    if not teoricos:
        teoricos = _cargar_teoricos_respaldo()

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

    wb = openpyxl.Workbook()
    ws_resumen = wb.active
    ws_resumen.title = "RESUMEN Y GRAFICOS"
    ws_tabla = wb.create_sheet(title="DETALLE OPERATIVO")
    ws_deten = wb.create_sheet(title="DETENCIONES")

    # Paleta ejecutiva sobria y clara
    font_title = Font(name="Calibri", size=15, bold=True, color="FFFFFF")
    font_subtitle = Font(name="Calibri", size=10, italic=True, color="E2E8F0")
    font_sec_hdr = Font(name="Calibri", size=11, bold=True, color="1E3A5F")
    font_tbl_hdr = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_bold = Font(name="Calibri", size=10, bold=True, color="0F172A")
    font_regular = Font(name="Calibri", size=10, color="0F172A")
    font_kpi_lbl = Font(name="Calibri", size=9, bold=True, color="475569")
    font_kpi_val = Font(name="Calibri", size=14, bold=True, color="1E3A5F")

    fill_navy = PatternFill(start_color="1E3A5F", end_color="1E3A5F", fill_type="solid")
    fill_slate_hdr = PatternFill(start_color="334155", end_color="334155", fill_type="solid")
    fill_subhdr = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
    fill_zebra = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    fill_card = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
    fill_total = PatternFill(start_color="DBEAFE", end_color="DBEAFE", fill_type="solid")

    thin_side = Side(style="thin", color="CBD5E1")
    med_navy = Side(style="medium", color="1E3A5F")
    border_cell = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    border_card = Border(left=med_navy, right=thin_side, top=thin_side, bottom=thin_side)

    align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    align_left = Alignment(horizontal="left", vertical="center")
    align_right = Alignment(horizontal="right", vertical="center")

    registros_ord = sorted(
        registros,
        key=lambda r: (
            _fecha_a_iso(r.get("fecha")),
            _normalizar_familia_planta(r.get("planta")),
            str(r.get("turno") or ""),
            str(r.get("centro_trabajo") or ""),
            int(r.get("id") or 0),
        ),
    )

    # =========================================================================
    # 1. PROCESAR REGISTROS Y CARGAR PESTAÑA "DETALLE OPERATIVO"
    # =========================================================================
    for col_idx, titulo in enumerate(HEADERS_TABLA, start=1):
        c = ws_tabla.cell(row=3, column=col_idx, value=titulo)
        c.font = font_tbl_hdr
        c.fill = fill_navy
        c.alignment = align_center
        c.border = border_cell
    ws_tabla.row_dimensions[3].height = 26

    # Acumuladores en Python para alimentar las tablas limpias de los gráficos
    resumen_planta: Dict[str, Dict[str, float]] = {}
    resumen_sector: Dict[str, Dict[str, float]] = {}
    detenciones_totales_min: Dict[str, float] = {nombre: 0.0 for _, nombre, _, _ in DETENCIONES_INFO}

    tot_prod_kg = 0.0
    tot_teor_kg = 0.0
    tot_repro_kg = 0.0
    tot_deco_kg = 0.0
    tot_desvio_kg = 0.0
    tot_scrap_kg = 0.0
    tot_ct_flex_kg = 0.0
    tot_hs_prog = 0.0
    tot_min_deten = 0.0

    start_row = 4
    for idx, reg in enumerate(registros_ord):
        r = start_row + idx
        fecha_dt = _parse_fecha_dt(reg.get("fecha"))
        hs_prog = float(reg.get("horas_trabajadas") or 0)
        linea = str(reg.get("centro_trabajo") or "Sin Sector").strip()
        familia = _normalizar_familia_planta(reg.get("planta")) or "Sin Planta"
        codigo_raw = str(reg.get("codigo") or "").strip()
        codigo_val: Any = int(codigo_raw) if codigo_raw.isdigit() else codigo_raw

        prod_bu = float(reg.get("kg_cajas_reales") or 0)
        repro_kg = float(reg.get("reproceso_kg") or 0)
        deco_kg = float(reg.get("decomiso_kg") or 0)
        peso_prom = float(reg.get("peso_promedio_unid_kg") or 0)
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
        dot_real_efectiva = dot_real if dot_real > 0 else dot_teor

        descripcion = ""
        marca = "Palmesano"
        tipo = str(reg.get("estado") or reg.get("tipo") or "SE").strip().upper()
        kg_teorico = 0.0
        prod_kg = prod_bu
        desvio_peso_num = 0.0
        desvio_peso_cell: Any = "N/D"
        ct_flex = 0.0

        if teorico:
            descripcion = str(teorico.get("descripcion") or teorico.get("producto") or "").strip()
            marca = str(teorico.get("marca") or "Palmesano").strip()
            uxb = float(teorico.get("uxb") or 0)
            peso_t = float(teorico.get("peso") or 0)
            bultos_h = float(teorico.get("bultos_hora") or 0)
            kg_teoricos_hora = float(teorico.get("kg_teoricos") or 0) or (uxb * peso_t * bultos_h)

            tipo_t = str(
                teorico.get("estado") or teorico.get("tipo") or teorico.get("tipo_producto") or ""
            ).strip().upper()
            if tipo_t in ("MP", "PT", "SE"):
                tipo = tipo_t
            else:
                tipo = "PT" if uxb > 1 else "SE"

            if uxb == 1 and peso_t == 1:
                prod_kg = prod_bu
            else:
                uxb_eff = uxb if uxb > 0 else 1.0
                peso_ef = peso_prom if peso_prom > 0 else peso_t
                peso_por_bulto = uxb_eff * peso_ef
                if peso_por_bulto > 0:
                    prod_kg = prod_bu * peso_por_bulto

            # Ajuste proporcional por dotación real / teórica
            if dot_real > 0 and dot_teor > 0:
                kg_teorico = kg_teoricos_hora * hs_prog * (dot_real / dot_teor)
            else:
                kg_teorico = kg_teoricos_hora * hs_prog

            if peso_prom > 0 and peso_t > 0 and uxb > 1:
                desvio_peso_num = round((peso_prom - peso_t) * uxb * prod_bu, 4)
                desvio_peso_cell = desvio_peso_num

            ct_unit = float(
                teorico.get("flex_unid_kg")
                or teorico.get("ct_flex")
                or teorico.get("consumo_flex")
                or 0
            )
            if ct_unit > 0:
                ct_flex = round(ct_unit * prod_bu, 4)

        deten_vals = [float(reg.get(col_name) or 0) for col_name in ORDEN_COLS_TABLA_DETEN]
        min_deten_fila = sum(deten_vals)

        # Acumular métricas globales, por planta y por sector
        tot_prod_kg += prod_kg
        tot_teor_kg += kg_teorico
        tot_repro_kg += repro_kg
        tot_deco_kg += deco_kg
        tot_desvio_kg += desvio_peso_num
        tot_scrap_kg += scrap_kg
        tot_ct_flex_kg += ct_flex
        tot_hs_prog += hs_prog
        tot_min_deten += min_deten_fila

        for key_dic, dic_target in ((familia, resumen_planta), (f"{familia} - {linea}", resumen_sector)):
            if key_dic not in dic_target:
                dic_target[key_dic] = {
                    "planta": familia,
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
            d_acc = dic_target[key_dic]
            d_acc["hs_prog"] += hs_prog
            d_acc["prod_kg"] += prod_kg
            d_acc["teor_kg"] += kg_teorico
            d_acc["repro_kg"] += repro_kg
            d_acc["deco_kg"] += deco_kg
            d_acc["scrap_kg"] += scrap_kg
            d_acc["ct_flex"] += ct_flex
            d_acc["min_deten"] += min_deten_fila

        for col_k, nom_t, _, _ in DETENCIONES_INFO:
            detenciones_totales_min[nom_t] += float(reg.get(col_k) or 0)

        row_values = [
            f"=MONTH(B{r})" if isinstance(fecha_dt, datetime) else "",  # A
            fecha_dt,                                                     # B
            str(reg.get("turno") or ""),                                  # C
            hs_prog,                                                      # D
            linea,                                                        # E
            familia,                                                      # F
            marca,                                                        # G
            tipo,                                                         # H
            codigo_val,                                                   # I
            descripcion,                                                  # J
            prod_bu,                                                      # K
            round(kg_teorico, 3),                                         # L
            round(prod_kg, 3),                                            # M
            f"=IF(L{r}>0, M{r}/L{r}, 0)",                                # N
            repro_kg,                                                     # O
            f"=IF((O{r}+M{r})>0, O{r}/(O{r}+M{r}), 0)",                   # P
            deco_kg,                                                      # Q
            f"=IF((Q{r}+M{r})>0, Q{r}/(Q{r}+M{r}), 0)",                   # R
            peso_prom if peso_prom > 0 else "N/D",                        # S
            desvio_peso_cell,                                             # T
            f'=IF(ISNUMBER(T{r}), IF(M{r}>0, T{r}/M{r}, 0), 0)',          # U
            scrap_kg,                                                     # V
            ct_flex,                                                      # W
            f"=IF((V{r}+W{r})>0, V{r}/(V{r}+W{r}), 0)",                   # X
            *deten_vals,                                                  # Y..AJ
            f"=SUM(Y{r}:AJ{r})",                                          # AK
            f"=IF(D{r}>0, AK{r}/(D{r}*60), 0)",                           # AL
            round(hs_prog * dot_real_efectiva, 2),                        # AM
            round(hs_prog * dot_teor, 2),                                 # AN
            dot_real_efectiva,                                            # AO
            reg.get("id") or "",                                          # AP
            f"=N{r}+P{r}+R{r}+X{r}+AL{r}",                                # AQ
        ]

        for col_idx, val in enumerate(row_values, start=1):
            c = ws_tabla.cell(row=r, column=col_idx, value=val)
            c.font = font_regular
            c.border = border_cell
            if idx % 2 == 1:
                c.fill = fill_zebra

            if col_idx == 2 and isinstance(val, datetime):
                c.number_format = "dd/mm/yyyy"
                c.alignment = align_center
            elif col_idx in (1, 3, 8, 9, 42):
                c.alignment = align_center
            elif col_idx in (5, 6, 7, 10):
                c.alignment = align_left
            elif col_idx in (14, 16, 18, 21, 24, 38, 43):
                c.number_format = "0.0%"
                c.alignment = align_right
            elif col_idx == 19:
                c.number_format = "0.0000" if isinstance(val, (int, float)) else "@"
                c.alignment = align_right
            else:
                c.number_format = "#,##0.00" if col_idx in (4, 11, 12, 13, 15, 17, 20, 22, 23, 39, 40) else "#,##0"
                c.alignment = align_right

    end_row = max(start_row, start_row + len(registros_ord) - 1)

    # Subtotales dinámicos en fila 2 de DETALLE OPERATIVO
    for c_top in range(1, 44):
        cell_top = ws_tabla.cell(row=2, column=c_top)
        cell_top.fill = fill_subhdr
        cell_top.font = font_bold
        cell_top.border = border_cell

    ws_tabla.cell(row=2, column=4, value=f"=SUBTOTAL(9,D{start_row}:D{end_row})*60")
    for col_sum in (11, 12, 13, 15, 17, 20, 22, 23, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 39, 40, 41):
        col_let = get_column_letter(col_sum)
        ws_tabla.cell(row=2, column=col_sum, value=f"=SUBTOTAL(9,{col_let}{start_row}:{col_let}{end_row})")
    ws_tabla.cell(row=2, column=14, value="=IF(L2>0, M2/L2, 0)").number_format = "0.0%"
    ws_tabla.cell(row=2, column=16, value="=IF((O2+M2)>0, O2/(O2+M2), 0)").number_format = "0.0%"
    ws_tabla.cell(row=2, column=18, value="=IF((Q2+M2)>0, Q2/(Q2+M2), 0)").number_format = "0.0%"
    ws_tabla.cell(row=2, column=21, value="=IF(M2>0, T2/M2, 0)").number_format = "0.0%"
    ws_tabla.cell(row=2, column=24, value="=IF((V2+W2)>0, V2/(V2+W2), 0)").number_format = "0.0%"
    ws_tabla.cell(row=2, column=38, value="=IF(D2>0, AK2/D2, 0)").number_format = "0.0%"

    ws_tabla.freeze_panes = "A4"
    ws_tabla.auto_filter.ref = f"A3:AQ{end_row}"

    # =========================================================================
    # 2. PESTAÑA "DETENCIONES"
    # =========================================================================
    ws_deten.cell(row=1, column=1, value="ID").font = font_tbl_hdr
    ws_deten.cell(row=1, column=1).fill = fill_navy
    ws_deten.cell(row=1, column=1).alignment = align_center
    ws_deten.cell(row=1, column=2, value="Motivo / Taller").font = font_tbl_hdr
    ws_deten.cell(row=1, column=2).fill = fill_navy
    ws_deten.cell(row=1, column=3, value="Descripción").font = font_tbl_hdr
    ws_deten.cell(row=1, column=3).fill = fill_navy

    for idx_cat, (_, nom_t, id_t, desc_t) in enumerate(sorted(DETENCIONES_INFO, key=lambda x: x[2]), start=2):
        c1 = ws_deten.cell(row=idx_cat, column=1, value=id_t)
        c2 = ws_deten.cell(row=idx_cat, column=2, value=nom_t)
        c3 = ws_deten.cell(row=idx_cat, column=3, value=desc_t)
        c1.alignment = align_center
        c1.font = font_bold
        c2.font = font_bold
        c3.font = font_regular
        for cx in (c1, c2, c3):
            cx.border = border_cell

    hdr_det_row = 16
    for ci, htxt in enumerate(["Nº Registro", "Planta", "Sector", "Taller", "Minutos", "Observación"], start=1):
        ch = ws_deten.cell(row=hdr_det_row, column=ci, value=htxt)
        ch.font = font_tbl_hdr
        ch.fill = fill_navy
        ch.alignment = align_center
        ch.border = border_cell

    curr_d = hdr_det_row + 1
    for reg in registros_ord:
        reg_id = reg.get("id") or ""
        fam = _normalizar_familia_planta(reg.get("planta"))
        centro = str(reg.get("centro_trabajo") or "").strip()

        obs_por_taller: Dict[str, str] = {}
        if isinstance(reg.get("detenciones"), list):
            for d in reg["detenciones"]:
                t_nom = str(d.get("taller") or "").strip().lower()
                obs_txt = str(d.get("descripcion") or "").strip()
                if t_nom:
                    obs_por_taller[t_nom] = obs_txt

        for col_key, nombre_t, _, _ in DETENCIONES_INFO:
            mins = float(reg.get(col_key) or 0)
            if mins > 0:
                obs_final = obs_por_taller.get(nombre_t.lower(), "") or "-"
                vals_d = [reg_id, fam, centro, nombre_t, mins, obs_final]
                for ci, vd in enumerate(vals_d, start=1):
                    cd = ws_deten.cell(row=curr_d, column=ci, value=vd)
                    cd.font = font_regular
                    cd.border = border_cell
                    cd.alignment = align_center if ci in (1, 5) else align_left
                curr_d += 1

    # =========================================================================
    # 3. PESTAÑA "RESUMEN Y GRAFICOS" (TABLAS LIMPIAS + 4 GRÁFICOS DESGLOSADOS)
    # =========================================================================
    ws_resumen.views.sheetView[0].showGridLines = True

    # Banner superior
    ws_resumen.merge_cells("A1:P1")
    ws_resumen["A1"] = f"INFORME DE EFICIENCIA Y PRODUCCIÓN ({_fecha_a_iso(fecha_desde)} al {_fecha_a_iso(fecha_hasta)})"
    ws_resumen["A1"].font = font_title
    ws_resumen["A1"].fill = fill_navy
    ws_resumen["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_resumen.row_dimensions[1].height = 28

    ws_resumen.merge_cells("A2:P2")
    ws_resumen["A2"] = f"Planta: {planta or 'Chocolates y Golosinas'}  |  Registros analizados: {len(registros_ord)}"
    ws_resumen["A2"].font = font_subtitle
    ws_resumen["A2"].fill = fill_slate_hdr
    ws_resumen["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_resumen.row_dimensions[2].height = 20

    # Tarjetas KPI (Filas 4-5)
    efic_global = (tot_prod_kg / tot_teor_kg) if tot_teor_kg > 0 else 0.0
    repro_pct_g = (tot_repro_kg / (tot_repro_kg + tot_prod_kg)) if (tot_repro_kg + tot_prod_kg) > 0 else 0.0
    deco_pct_g = (tot_deco_kg / (tot_deco_kg + tot_prod_kg)) if (tot_deco_kg + tot_prod_kg) > 0 else 0.0
    scrap_pct_g = (tot_scrap_kg / (tot_scrap_kg + tot_ct_flex_kg)) if (tot_scrap_kg + tot_ct_flex_kg) > 0 else 0.0
    incid_pct_g = (tot_min_deten / (tot_hs_prog * 60)) if tot_hs_prog > 0 else 0.0
    rend_global = efic_global + repro_pct_g + deco_pct_g + scrap_pct_g + incid_pct_g

    kpis_cards = [
        ("A", "B", "PRODUCCIÓN REAL", tot_prod_kg, "#,##0.0 \"Kg\""),
        ("C", "D", "PRODUCCIÓN TEÓRICA", tot_teor_kg, "#,##0.0 \"Kg\""),
        ("E", "F", "EFICIENCIA GLOBAL", efic_global, "0.0%"),
        ("G", "H", "RENDIMIENTO TOTAL", rend_global, "0.0%"),
        ("I", "J", "MERMAS (REP + DEC + SCRAP)", tot_repro_kg + tot_deco_kg + tot_scrap_kg, "#,##0.0 \"Kg\""),
        ("K", "L", "DETENCIONES TOTALES", tot_min_deten / 60.0, "#,##0.0 \"hs\""),
    ]
    ws_resumen.row_dimensions[4].height = 18
    ws_resumen.row_dimensions[5].height = 26
    for c_ini, c_fin, lbl_card, val_card, fmt_card in kpis_cards:
        ws_resumen.merge_cells(f"{c_ini}4:{c_fin}4")
        ws_resumen.merge_cells(f"{c_ini}5:{c_fin}5")
        c_top = ws_resumen[f"{c_ini}4"]
        c_bot = ws_resumen[f"{c_ini}5"]
        c_top.value = lbl_card
        c_top.font = font_kpi_lbl
        c_top.alignment = align_center
        c_bot.value = val_card
        c_bot.font = font_kpi_val
        c_bot.number_format = fmt_card
        c_bot.alignment = align_center
        for col_let in (c_ini, c_fin):
            ws_resumen[f"{col_let}4"].fill = fill_card
            ws_resumen[f"{col_let}5"].fill = fill_card
            ws_resumen[f"{col_let}4"].border = border_card
            ws_resumen[f"{col_let}5"].border = border_card

    # -------------------------------------------------------------------------
    # TABLAS DE DATOS LIMPIAS A LA IZQUIERDA (Columnas A..F) PARA ALIMENTAR GRÁFICOS
    # -------------------------------------------------------------------------
    # Bloque 1: Resumen por Planta (Fila 8)
    ws_resumen["A7"] = "1. COMPARATIVA POR PLANTA"
    ws_resumen["A7"].font = font_sec_hdr

    hdr_planta = ["Planta", "Prod. Real (Kg)", "Prod. Teórica (Kg)", "% Eficiencia", "Detenciones (hs)", "% Incidencia"]
    for ci, h in enumerate(hdr_planta, start=1):
        cell = ws_resumen.cell(row=8, column=ci, value=h)
        cell.font = font_tbl_hdr
        cell.fill = fill_navy
        cell.alignment = align_center
        cell.border = border_cell

    r_planta_ini = 9
    plantas_ordenadas = sorted(resumen_planta.values(), key=lambda x: x["planta"])
    for idx_p, dp in enumerate(plantas_ordenadas):
        rp = r_planta_ini + idx_p
        ef_p = (dp["prod_kg"] / dp["teor_kg"]) if dp["teor_kg"] > 0 else 0.0
        inc_p = (dp["min_deten"] / (dp["hs_prog"] * 60)) if dp["hs_prog"] > 0 else 0.0
        vals_p = [dp["planta"], round(dp["prod_kg"], 1), round(dp["teor_kg"], 1), ef_p, round(dp["min_deten"] / 60, 2), inc_p]
        for ci, vp in enumerate(vals_p, start=1):
            c = ws_resumen.cell(row=rp, column=ci, value=vp)
            c.font = font_bold if ci == 1 else font_regular
            c.border = border_cell
            if ci == 1:
                c.alignment = align_left
            elif ci in (4, 6):
                c.number_format = "0.0%"
                c.alignment = align_right
            else:
                c.number_format = "#,##0.0"
                c.alignment = align_right
    r_planta_fin = max(r_planta_ini, r_planta_ini + len(plantas_ordenadas) - 1)

    # Bloque 2: Desglose de Mermas (Fila 13)
    row_mermas_title = r_planta_fin + 2
    ws_resumen.cell(row=row_mermas_title, column=1, value="2. DESGLOSE DE MERMAS").font = font_sec_hdr
    row_mermas_hdr = row_mermas_title + 1
    for ci, h in enumerate(["Tipo de Merma", "Kilos (Kg)", "% s/ Producción"], start=1):
        c = ws_resumen.cell(row=row_mermas_hdr, column=ci, value=h)
        c.font = font_tbl_hdr
        c.fill = fill_navy
        c.alignment = align_center
        c.border = border_cell

    mermas_items = [
        ("Reproceso", round(tot_repro_kg, 2), repro_pct_g),
        ("Decomiso", round(tot_deco_kg, 2), deco_pct_g),
        ("Scrap Flexible", round(tot_scrap_kg, 2), scrap_pct_g),
        ("Desvío de Peso", round(tot_desvio_kg, 2), (tot_desvio_kg / tot_prod_kg) if tot_prod_kg > 0 else 0.0),
    ]
    r_merma_ini = row_mermas_hdr + 1
    for idx_m, (m_nom, m_kg, m_pct) in enumerate(mermas_items):
        rm = r_merma_ini + idx_m
        for ci, vm in enumerate([m_nom, m_kg, m_pct], start=1):
            c = ws_resumen.cell(row=rm, column=ci, value=vm)
            c.font = font_regular
            c.border = border_cell
            if ci == 1:
                c.alignment = align_left
            elif ci == 2:
                c.number_format = "#,##0.00"
                c.alignment = align_right
            else:
                c.number_format = "0.00%"
                c.alignment = align_right
    r_merma_fin = r_merma_ini + len(mermas_items) - 1

    # Bloque 3: Top Motivos de Detención (solo los que tienen minutos > 0, ordenados de mayor a menor)
    row_det_title = r_merma_fin + 2
    ws_resumen.cell(row=row_det_title, column=1, value="3. DETENCIONES POR MOTIVO (ORDENADO)").font = font_sec_hdr
    row_det_hdr = row_det_title + 1
    for ci, h in enumerate(["Motivo de Parada", "Horas", "% Incidencia"], start=1):
        c = ws_resumen.cell(row=row_det_hdr, column=ci, value=h)
        c.font = font_tbl_hdr
        c.fill = fill_navy
        c.alignment = align_center
        c.border = border_cell

    det_activas = [
        (nom, mins) for nom, mins in detenciones_totales_min.items() if mins > 0
    ]
    det_activas.sort(key=lambda x: x[1], reverse=True)
    if not det_activas:
        det_activas = [("Sin detenciones", 0.0)]

    r_det_ini = row_det_hdr + 1
    for idx_d, (d_nom, d_min) in enumerate(det_activas):
        rd = r_det_ini + idx_d
        d_hs = round(d_min / 60.0, 2)
        d_pct = (d_min / (tot_hs_prog * 60.0)) if tot_hs_prog > 0 else 0.0
        for ci, vd in enumerate([d_nom, d_hs, d_pct], start=1):
            c = ws_resumen.cell(row=rd, column=ci, value=vd)
            c.font = font_regular
            c.border = border_cell
            if ci == 1:
                c.alignment = align_left
            elif ci == 2:
                c.number_format = "#,##0.00"
                c.alignment = align_right
            else:
                c.number_format = "0.00%"
                c.alignment = align_right
    r_det_fin = r_det_ini + len(det_activas) - 1

    # Bloque 4: Desglose por Sector / Línea (ordenado por % Eficiencia de mayor a menor)
    row_sec_title = r_det_fin + 2
    ws_resumen.cell(row=row_sec_title, column=1, value="4. DESGLOSE POR LÍNEA / SECTOR").font = font_sec_hdr
    row_sec_hdr = row_sec_title + 1
    hdr_sec = ["Sector / Línea", "Prod. Real (Kg)", "Prod. Teórica (Kg)", "% Eficiencia", "Detenciones (hs)", "% Incidencia"]
    for ci, h in enumerate(hdr_sec, start=1):
        c = ws_resumen.cell(row=row_sec_hdr, column=ci, value=h)
        c.font = font_tbl_hdr
        c.fill = fill_navy
        c.alignment = align_center
        c.border = border_cell

    sectores_ord = sorted(
        resumen_sector.values(),
        key=lambda x: (x["prod_kg"] / x["teor_kg"]) if x["teor_kg"] > 0 else 0.0,
        reverse=True,
    )
    r_sec_ini = row_sec_hdr + 1
    for idx_s, ds in enumerate(sectores_ord):
        rs = r_sec_ini + idx_s
        ef_s = (ds["prod_kg"] / ds["teor_kg"]) if ds["teor_kg"] > 0 else 0.0
        inc_s = (ds["min_deten"] / (ds["hs_prog"] * 60)) if ds["hs_prog"] > 0 else 0.0
        etiqueta_sec = f"{ds['sector']} ({ds['planta'][:4]}.)"
        vals_s = [etiqueta_sec, round(ds["prod_kg"], 1), round(ds["teor_kg"], 1), ef_s, round(ds["min_deten"] / 60, 2), inc_s]
        for ci, vs in enumerate(vals_s, start=1):
            c = ws_resumen.cell(row=rs, column=ci, value=vs)
            c.font = font_regular
            c.border = border_cell
            if ci == 1:
                c.alignment = align_left
            elif ci in (4, 6):
                c.number_format = "0.0%"
                c.alignment = align_right
            else:
                c.number_format = "#,##0.0"
                c.alignment = align_right
    r_sec_fin = max(r_sec_ini, r_sec_ini + len(sectores_ord) - 1)

    # -------------------------------------------------------------------------
    # 4 GRÁFICOS DE BARRAS GRANDES Y CLAROS A LA DERECHA (Columnas H..P)
    # -------------------------------------------------------------------------
    def _configurar_grafico(
        chart: BarChart,
        titulo: str,
        tipo_bar: str,
        num_fmt: str,
        color_hex: str,
        ancho: float = 16.5,
        alto: float = 10.5,
        mostrar_leyenda: bool = False,
    ) -> None:
        chart.type = tipo_bar  # "col" vertical, "bar" horizontal
        chart.style = 2
        chart.title = titulo
        chart.width = ancho
        chart.height = alto
        chart.gapWidth = 110
        if not mostrar_leyenda:
            chart.legend = None
        else:
            chart.legend.position = "b"

        chart.y_axis.number_format = num_fmt
        chart.y_axis.majorGridlines = openpyxl.chart.axis.ChartLines()
        chart.x_axis.delete = False
        chart.y_axis.delete = False

        dl = DataLabelList()
        dl.showVal = True
        dl.numFmt = num_fmt
        chart.dataLabels = dl

        if chart.series:
            chart.series[0].graphicalProperties.solidFill = color_hex
            chart.series[0].graphicalProperties.line.solidFill = color_hex
            if len(chart.series) > 1:
                chart.series[1].graphicalProperties.solidFill = "94A3B8"
                chart.series[1].graphicalProperties.line.solidFill = "94A3B8"

    # Gráfico 1: Producción Real vs Teórica por Planta (Columnas verticales agrupadas)
    g1 = BarChart()
    g1.grouping = "clustered"
    data_g1 = Reference(ws_resumen, min_col=2, max_col=3, min_row=8, max_row=r_planta_fin)
    cats_g1 = Reference(ws_resumen, min_col=1, min_row=r_planta_ini, max_row=r_planta_fin)
    g1.add_data(data_g1, titles_from_data=True)
    g1.set_categories(cats_g1)
    _configurar_grafico(
        g1,
        "1. Producción Real vs. Teórica por Planta (Kg)",
        "col",
        "#,##0",
        "1E3A5F",
        ancho=16.0,
        alto=10.0,
        mostrar_leyenda=True,
    )
    ws_resumen.add_chart(g1, "H7")

    # Gráfico 2: Desglose de Mermas (% sobre Producción)
    g2 = BarChart()
    data_g2 = Reference(ws_resumen, min_col=3, min_row=row_mermas_hdr, max_row=r_merma_fin)
    cats_g2 = Reference(ws_resumen, min_col=1, min_row=r_merma_ini, max_row=r_merma_fin)
    g2.add_data(data_g2, titles_from_data=True)
    g2.set_categories(cats_g2)
    _configurar_grafico(
        g2,
        "2. Desglose de Mermas (% sobre Producción)",
        "col",
        "0.00%",
        "D97706",
        ancho=16.0,
        alto=10.0,
    )
    ws_resumen.add_chart(g2, "Q7")

    # Gráfico 3: Eficiencia por Sector / Línea (Barras horizontales para leer fácil los nombres)
    g3 = BarChart()
    data_g3 = Reference(ws_resumen, min_col=4, min_row=row_sec_hdr, max_row=r_sec_fin)
    cats_g3 = Reference(ws_resumen, min_col=1, min_row=r_sec_ini, max_row=r_sec_fin)
    g3.add_data(data_g3, titles_from_data=True)
    g3.set_categories(cats_g3)
    alto_g3 = max(11.0, len(sectores_ord) * 0.95)
    _configurar_grafico(
        g3,
        "3. Eficiencia por Línea / Sector (%)",
        "bar",
        "0.0%",
        "0D9488",
        ancho=16.0,
        alto=alto_g3,
    )
    ws_resumen.add_chart(g3, "H27")

    # Gráfico 4: Motivos de Detención (Barras horizontales ordenadas de mayor a menor)
    g4 = BarChart()
    data_g4 = Reference(ws_resumen, min_col=3, min_row=row_det_hdr, max_row=r_det_fin)
    cats_g4 = Reference(ws_resumen, min_col=1, min_row=r_det_ini, max_row=r_det_fin)
    g4.add_data(data_g4, titles_from_data=True)
    g4.set_categories(cats_g4)
    alto_g4 = max(11.0, len(det_activas) * 0.95)
    _configurar_grafico(
        g4,
        "4. Incidencia de Detenciones por Motivo (%)",
        "bar",
        "0.00%",
        "DC2626",
        ancho=16.0,
        alto=alto_g4,
    )
    ws_resumen.add_chart(g4, "Q27")

    # Ajustar anchos de columnas
    anchos_resumen = {1: 26, 2: 16, 3: 18, 4: 14, 5: 16, 6: 14}
    for col_i, w in anchos_resumen.items():
        ws_resumen.column_dimensions[get_column_letter(col_i)].width = w

    for col_i in range(1, 44):
        let = get_column_letter(col_i)
        if col_i == 10:
            ws_tabla.column_dimensions[let].width = 34
        elif col_i in (5, 6):
            ws_tabla.column_dimensions[let].width = 18
        else:
            ws_tabla.column_dimensions[let].width = 13

    ws_deten.column_dimensions["A"].width = 14
    ws_deten.column_dimensions["B"].width = 18
    ws_deten.column_dimensions["C"].width = 24
    ws_deten.column_dimensions["D"].width = 18
    ws_deten.column_dimensions["E"].width = 12
    ws_deten.column_dimensions["F"].width = 45

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output