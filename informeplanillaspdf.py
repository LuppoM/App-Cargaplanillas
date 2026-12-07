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
from openpyxl.worksheet.table import Table, TableStyleInfo

DETENCIONES_INFO = [
    ("detencion_mecanico", "Mecánico", 1, "Detención de la producción causada por fallas mecánicas o necesidad de ajustes en los equipos, para garantizar su funcionamiento correcto y prevenir defectos en el producto."),
    ("detencion_electrico", "Eléctrico", 2, "Parada provocada por problemas eléctricos o electrónicos en los equipos que interrumpen el proceso de manera segura y requieren reparación o ajuste."),
    ("detencion_produccion", "Producción", 3, "Interrupción debida a errores operativos o fallas en la ejecución de tareas que afectan la continuidad del proceso productivo."),
    ("detencion_programacion", "Programación", 4, "Detención para realizar cambios de producto, ajustes de parámetros o configuraciones de la línea, asegurando que el nuevo producto cumpla con los estándares de calidad."),
    ("detencion_calidad", "Calidad", 5, "Parada causada por detección de productos, insumos o procesos que no cumplen con los criterios de calidad, evitando producción defectuosa."),
    ("detencion_limpieza", "Limpieza", 6, "Tiempo destinado a limpiar y preparar la línea o área de trabajo, ya sea por cambio de turno o finalización de producción, garantizando higiene y seguridad."),
    ("detencion_desarrollo", "Desarrollo", 7, "Detención provocada por falta de información técnica, recetas incompletas o estructura del producto no definida, que impide fabricar correctamente."),
    ("detencion_abastecimiento", "Abastecimiento", 8, "Parada causada por falta de materia prima o insumos necesarios para continuar la producción según lo programado."),
    ("detencion_suministro", "Suministro", 9, "Detención debido a fallas en servicios esenciales como energía, agua, aire comprimido o vapor, que afectan la operación de equipos y procesos."),
    ("detencion_alistamiento", "Alistamiento", 10, "Parada para preparar la línea o equipos antes del arranque de producción, asegurando todo listo para operar de manera eficiente."),
    ("detencion_rrhh", "RRHH", 11, "Interrupción de la producción por actividades del personal, como capacitaciones, auditorías o reuniones programadas que requieren su participación."),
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


def _cargar_teoricos_respaldo() -> List[Dict[str, Any]]:
    """Carga todos los teóricos (SE y PT) desde modelos, PostgreSQL o SQLite."""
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
    """Trae todos los registros de Chocolate y Golosinas (SE y PT) en el rango de fechas."""
    f_desde = _fecha_a_iso(fecha_desde)
    f_hasta = _fecha_a_iso(fecha_hasta)
    todos: List[Dict[str, Any]] = []

    try:
        import planillasmodelo  # type: ignore

        for p_nom in ("chocolate", "golosinas"):
            res = planillasmodelo.obtener_planillas(p_nom)
            lista = res.get("datos", []) if isinstance(res, dict) else (res or [])
            for r in lista:
                if isinstance(r, dict) and f_desde <= _fecha_a_iso(r.get("fecha")) <= f_hasta:
                    todos.append(r)
        if todos:
            return todos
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

    # Si no se pasó una planta específica o vienen registros de una sola planta,
    # aseguramos traer ambas (Chocolate y Golosinas) con todos los SE y PT
    plantas_presentes = {str(r.get("planta") or "").strip().lower() for r in (registros or []) if isinstance(r, dict)}
    if not planta or str(planta).strip().lower() in ("", "todas", "ambas", "general") or len(plantas_presentes) < 2:
        combinados = _cargar_registros_ambas_plantas(fecha_desde, fecha_hasta)
        if combinados:
            # Evitar duplicados por ID manteniendo todo
            por_id: Dict[Any, Dict[str, Any]] = {}
            sin_id: List[Dict[str, Any]] = []
            for r in combinados:
                rid = r.get("id")
                if rid is not None:
                    por_id[rid] = r
                else:
                    sin_id.append(r)
            registros = list(por_id.values()) + sin_id

    wb = openpyxl.Workbook()

    ws_graf = wb.active
    ws_graf.title = "GRAFICOS"
    ws_tabla = wb.create_sheet(title="TABLA")
    ws_deten = wb.create_sheet(title="DETENCIONES")

    font_header = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_bold = Font(name="Calibri", size=10, bold=True, color="0F172A")
    font_regular = Font(name="Calibri", size=10, color="0F172A")
    font_pct_top = Font(name="Calibri", size=9, bold=True, color="1E3A8A")

    fill_header = PatternFill(start_color="1B365D", end_color="1B365D", fill_type="solid")
    fill_subtotal = PatternFill(start_color="E2E8F0", end_color="E2E8F0", fill_type="solid")
    fill_top_pct = PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid")

    thin_side = Side(style="thin", color="CBD5E1")
    border_cell = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    align_left = Alignment(horizontal="left", vertical="center")
    align_right = Alignment(horizontal="right", vertical="center")

    registros_ord = sorted(
        registros,
        key=lambda r: (
            _fecha_a_iso(r.get("fecha")),
            str(r.get("planta") or "").strip().lower(),
            str(r.get("turno") or ""),
            str(r.get("centro_trabajo") or ""),
            int(r.get("id") or 0),
        ),
    )

    # =========================================================================
    # HOJA 2: TABLA (43 columnas A..AQ con Chocolate + Golosinas y SE + PT)
    # =========================================================================
    headers_tabla = [
        "Mes",                      # A (1)
        "Fecha",                    # B (2)
        "TURNO",                    # C (3)
        "H/Prog",                   # D (4)
        "Linea",                    # E (5)
        "Familia",                  # F (6)
        "Marca",                    # G (7)
        "TIPO",                     # H (8) -> SE / PT
        "Codigo",                   # I (9)
        "Descripcion del Producto", # J (10)
        "Produccion BU",            # K (11)
        "KG/ T",                    # L (12)
        "Produccion KG",            # M (13)
        "% Eficiencia",             # N (14)
        "Reproceso KG",             # O (15)
        "% Reproceso",              # P (16)
        "Decomiso KG",              # Q (17)
        "%2",                       # R (18) -> % Decomiso
        "Peso Promedio",            # S (19)
        "KG Desvio Peso",           # T (20)
        "%3",                       # U (21) -> % Desvio Peso
        "Scrap KG",                 # V (22)
        "CT de Flex KG",            # W (23)
        "%4",                       # X (24) -> % Scrap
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
        "Total Deten",              # AK (37)
        "% In",                     # AL (38)
        "HH x HR",                  # AM (39)
        "HH x FI",                  # AN (40)
        "Dotación Real",            # AO (41)
        "Nº DE REGISTRO",           # AP (42)
        "% RENDIMIENTO",            # AQ (43)
    ]

    for col_idx, titulo in enumerate(headers_tabla, start=1):
        cell = ws_tabla.cell(row=3, column=col_idx, value=titulo)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = align_center
        cell.border = border_cell
    ws_tabla.row_dimensions[3].height = 26

    start_row = 4
    for idx, reg in enumerate(registros_ord):
        r = start_row + idx
        fecha_dt = _parse_fecha_dt(reg.get("fecha"))
        hs_prog = float(reg.get("horas_trabajadas") or 0)
        linea = str(reg.get("centro_trabajo") or "").strip()
        familia = str(reg.get("planta") or "").strip().capitalize()
        codigo_raw = str(reg.get("codigo") or "").strip()
        codigo_val: Any = int(codigo_raw) if codigo_raw.isdigit() else codigo_raw

        prod_bu = float(reg.get("kg_cajas_reales") or 0)
        repro_kg = float(reg.get("reproceso_kg") or 0)
        deco_kg = float(reg.get("decomiso_kg") or 0)
        peso_prom = float(reg.get("peso_promedio_unid_kg") or 0)
        scrap_kg = float(reg.get("scrap_flex_kg") or 0)

        dot_teor = float(reg.get("dotacion_teorica") or 0)
        dot_real_raw = reg.get("dotacion_real")
        dot_real = (
            float(dot_real_raw)
            if dot_real_raw is not None and str(dot_real_raw).strip() != ""
            else dot_teor
        )

        teorico = _buscar_teorico(teoricos, codigo_raw, linea)
        descripcion = ""
        marca = "Palmesano"
        tipo = str(reg.get("tipo") or "SE").strip().upper()
        kg_teorico = 0.0
        prod_kg = prod_bu
        desvio_peso: Any = "N/D"
        ct_flex = 0.0

        if teorico:
            descripcion = str(teorico.get("descripcion") or teorico.get("producto") or "").strip()
            marca = str(teorico.get("marca") or "Palmesano").strip()
            uxb = float(teorico.get("uxb") or 0)
            peso_t = float(teorico.get("peso") or 0)
            bultos_h = float(teorico.get("bultos_hora") or 0)

            tipo_t = str(teorico.get("tipo") or teorico.get("tipo_producto") or "").strip().upper()
            if tipo_t in ("SE", "PT"):
                tipo = tipo_t
            else:
                tipo = "PT" if uxb > 1 else "SE"

            uxb_eff = uxb if uxb > 0 else 1.0
            peso_ef = peso_prom if peso_prom > 0 else peso_t
            peso_por_bulto = uxb_eff * peso_ef
            if peso_por_bulto > 0:
                prod_kg = prod_bu * peso_por_bulto

            kg_teorico = uxb * peso_t * bultos_h * hs_prog

            if peso_prom > 0 and peso_t > 0 and uxb > 1:
                desvio_peso = round((peso_prom - peso_t) * uxb * prod_bu, 4)

            ct_unit = float(teorico.get("ct_flex") or teorico.get("consumo_flex") or 0)
            if ct_unit > 0:
                ct_flex = round(ct_unit * prod_bu, 4)

        deten_vals = [float(reg.get(col_name) or 0) for col_name in ORDEN_COLS_TABLA_DETEN]

        row_values = [
            f"=MONTH(B{r})" if isinstance(fecha_dt, datetime) else "",  # A: Mes
            fecha_dt,                                                     # B: Fecha
            str(reg.get("turno") or ""),                                  # C: TURNO
            hs_prog,                                                      # D: H/Prog
            linea,                                                        # E: Linea
            familia,                                                      # F: Familia (Chocolate / Golosinas)
            marca,                                                        # G: Marca
            tipo,                                                         # H: TIPO (SE / PT)
            codigo_val,                                                   # I: Codigo
            descripcion,                                                  # J: Descripcion
            prod_bu,                                                      # K: Produccion BU
            round(kg_teorico, 3),                                         # L: KG/ T
            round(prod_kg, 3),                                            # M: Produccion KG
            f"=IF(L{r}>0, M{r}/L{r}, 0)",                                # N: % Eficiencia
            repro_kg,                                                     # O: Reproceso KG
            f"=IF(M{r}>0, O{r}/M{r}, 0)",                                # P: % Reproceso
            deco_kg,                                                      # Q: Decomiso KG
            f"=IF(M{r}>0, Q{r}/M{r}, 0)",                                # R: %2 (% Decomiso)
            peso_prom if peso_prom > 0 else "N/D",                        # S: Peso Promedio
            desvio_peso,                                                  # T: KG Desvio Peso
            f'=IF(ISNUMBER(T{r}), IF(M{r}>0, T{r}/M{r}, 0), 0)',          # U: %3 (% Desvio Peso)
            scrap_kg,                                                     # V: Scrap KG
            ct_flex,                                                      # W: CT de Flex KG
            f"=IF((V{r}+W{r})>0, V{r}/(V{r}+W{r}), IF(M{r}>0, V{r}/M{r}, 0))",  # X: %4 (% Scrap)
            *deten_vals,                                                  # Y..AJ: 12 detenciones
            f"=SUM(Y{r}:AJ{r})",                                          # AK: Total Deten
            f"=IF(D{r}>0, AK{r}/(D{r}*60), 0)",                           # AL: % In
            round(hs_prog * dot_real, 2),                                 # AM: HH x HR
            round(hs_prog * dot_teor, 2),                                 # AN: HH x FI
            dot_real,                                                     # AO: Dotación Real
            reg.get("id") or "",                                          # AP: Nº DE REGISTRO
            f"=N{r}*(1-AL{r})",                                           # AQ: % RENDIMIENTO
        ]

        for col_idx, val in enumerate(row_values, start=1):
            c = ws_tabla.cell(row=r, column=col_idx, value=val)
            c.font = font_regular
            c.border = border_cell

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

    # Fila 2: Subtotales dinámicos
    ws_tabla.cell(row=2, column=4, value=f"=SUBTOTAL(9,D{start_row}:D{end_row})*60").number_format = "#,##0"
    for col_sum in (11, 12, 13, 15, 17, 20, 22, 23, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 39, 40):
        col_let = get_column_letter(col_sum)
        cell_s = ws_tabla.cell(row=2, column=col_sum, value=f"=SUBTOTAL(9,{col_let}{start_row}:{col_let}{end_row})")
        cell_s.number_format = "#,##0.00" if col_sum in (11, 12, 13, 15, 17, 20, 22, 23, 39, 40) else "#,##0"

    ws_tabla.cell(row=2, column=14, value="=IF(L2>0, M2/L2, 0)").number_format = "0.0%"
    ws_tabla.cell(row=2, column=16, value="=IF(M2>0, O2/M2, 0)").number_format = "0.0%"
    ws_tabla.cell(row=2, column=18, value="=IF(M2>0, Q2/M2, 0)").number_format = "0.0%"
    ws_tabla.cell(row=2, column=21, value="=IF(M2>0, T2/M2, 0)").number_format = "0.0%"
    ws_tabla.cell(row=2, column=24, value="=IF((V2+W2)>0, V2/(V2+W2), IF(M2>0, V2/M2, 0))").number_format = "0.0%"
    ws_tabla.cell(row=2, column=38, value="=IF(D2>0, AK2/D2, 0)").number_format = "0.0%"
    ws_tabla.cell(row=2, column=41, value=f"=SUBTOTAL(9,AO{start_row}:AO{end_row})").number_format = "#,##0"

    for col_idx in range(1, 44):
        c2 = ws_tabla.cell(row=2, column=col_idx)
        c2.font = font_bold
        c2.fill = fill_subtotal
        c2.border = border_cell

    # Fila 1: Fecha y % de incidencia por rubro (cols Y..AK) + Kg/HH (AM..AO)
    ws_tabla.cell(row=1, column=2, value=_parse_fecha_dt(fecha_desde))
    if isinstance(ws_tabla.cell(row=1, column=2).value, datetime):
        ws_tabla.cell(row=1, column=2).number_format = "dd/mm/yyyy"
    ws_tabla.cell(row=1, column=2).font = font_bold

    for col_det in range(25, 38):
        col_let = get_column_letter(col_det)
        c1 = ws_tabla.cell(row=1, column=col_det, value=f"=IF($D$2>0, {col_let}2/$D$2, 0)")
        c1.number_format = "0.00%"
        c1.font = font_pct_top
        c1.fill = fill_top_pct
        c1.alignment = align_right
        c1.border = border_cell

    ws_tabla.cell(row=1, column=39, value="=IF(AM2>0, M2/AM2, 0)").number_format = "#,##0.00"
    ws_tabla.cell(row=1, column=40, value="=IF(AN2>0, M2/AN2, 0)").number_format = "#,##0.00"
    ws_tabla.cell(row=1, column=41, value="Total dotacion")
    for c_hh in (39, 40, 41):
        ws_tabla.cell(row=1, column=c_hh).font = font_bold
        ws_tabla.cell(row=1, column=c_hh).fill = fill_top_pct

    if registros_ord:
        tab = Table(displayName="Tabla4", ref=f"A3:AQ{end_row}")
        style = TableStyleInfo(
            name="TableStyleMedium2",
            showFirstColumn=False,
            showLastColumn=False,
            showRowStripes=True,
            showColumnStripes=False,
        )
        tab.tableStyleInfo = style
        ws_tabla.add_table(tab)

    ws_tabla.freeze_panes = "F4"

    anchos_tabla = {
        1: 6, 2: 12, 3: 10, 4: 9, 5: 22, 6: 13, 7: 13, 8: 7, 9: 12, 10: 38,
        11: 14, 12: 14, 13: 14, 14: 12, 15: 13, 16: 12, 17: 13, 18: 11,
        19: 13, 20: 14, 21: 10, 22: 11, 23: 13, 24: 10,
    }
    for col_i in range(1, 44):
        col_l = get_column_letter(col_i)
        ws_tabla.column_dimensions[col_l].width = anchos_tabla.get(col_i, 13)

    # =========================================================================
    # HOJA 3: DETENCIONES (Catálogo arriba + Registros detallados abajo)
    # =========================================================================
    ws_deten.cell(row=1, column=1, value="ID").font = font_header
    ws_deten.cell(row=1, column=1).fill = fill_header
    ws_deten.cell(row=1, column=1).alignment = align_center
    ws_deten.cell(row=1, column=2, value="Descripción").font = font_header
    ws_deten.cell(row=1, column=2).fill = fill_header
    ws_deten.cell(row=1, column=2).alignment = align_left

    for idx_cat, (_, _, id_t, desc_t) in enumerate(
        sorted(DETENCIONES_INFO, key=lambda x: x[2]), start=2
    ):
        c_id = ws_deten.cell(row=idx_cat, column=1, value=id_t)
        c_desc = ws_deten.cell(row=idx_cat, column=2, value=desc_t)
        c_id.alignment = align_center
        c_id.font = font_bold
        c_desc.font = font_regular
        c_id.border = border_cell
        c_desc.border = border_cell

    row_hdr_det = 20
    headers_det = ["Nº de registro", "Centro de trabajo", "taller", "Descripción detención"]
    for c_i, h_txt in enumerate(headers_det, start=1):
        c = ws_deten.cell(row=row_hdr_det, column=c_i, value=h_txt)
        c.font = font_header
        c.fill = fill_header
        c.alignment = align_center
        c.border = border_cell

    curr_det_row = row_hdr_det + 1
    for reg in registros_ord:
        reg_id = reg.get("id") or ""
        centro = str(reg.get("centro_trabajo") or "").strip()

        obs_por_taller: Dict[str, str] = {}
        if isinstance(reg.get("detenciones"), list):
            for d in reg["detenciones"]:
                t_nom = str(d.get("taller") or "").strip().lower()
                obs_txt = str(d.get("descripcion") or "").strip()
                if t_nom:
                    obs_por_taller[t_nom] = obs_txt

        for col_key, nombre_t, id_t, _ in DETENCIONES_INFO:
            mins = float(reg.get(col_key) or 0)
            if mins > 0:
                obs_final = obs_por_taller.get(nombre_t.lower(), "") or nombre_t.upper()
                vals_d = [reg_id, centro, id_t, obs_final]
                for c_i, v_d in enumerate(vals_d, start=1):
                    cell_d = ws_deten.cell(row=curr_det_row, column=c_i, value=v_d)
                    cell_d.font = font_regular
                    cell_d.border = border_cell
                    cell_d.alignment = align_center if c_i in (1, 3) else align_left
                curr_det_row += 1

    ws_deten.column_dimensions["A"].width = 16
    ws_deten.column_dimensions["B"].width = 28
    ws_deten.column_dimensions["C"].width = 12
    ws_deten.column_dimensions["D"].width = 75

    # =========================================================================
    # HOJA 1: GRAFICOS
    # =========================================================================
    ws_graf.views.sheetView[0].showGridLines = True

    categorias_pct = [
        ("% EFICIENCIA", "=TABLA!N2"),
        ("% REPROCESO", "=TABLA!P2"),
        ("% DECOMISO", "=TABLA!R2"),
        ("% DESVIO DE PESO", "=TABLA!U2"),
        ("% DE SCRAP", "=TABLA!X2"),
    ]
    for idx_m, (lbl_m, formula_m) in enumerate(categorias_pct, start=1):
        ws_graf.cell(row=idx_m, column=15, value=lbl_m).font = Font(color="FFFFFF", size=8)
        c_val = ws_graf.cell(row=idx_m, column=16, value=formula_m)
        c_val.number_format = "0.0%"
        c_val.font = Font(color="FFFFFF", size=8)

    categorias_kg = [
        ("Produccion KG", "=TABLA!M2"),
        ("Reproceso KG", "=TABLA!O2"),
        ("Decomiso KG", "=TABLA!Q2"),
        ("KG Desvio Peso", "=TABLA!T2"),
        ("Scrap KG", "=TABLA!V2"),
    ]
    for idx_k, (lbl_k, formula_k) in enumerate(categorias_kg, start=7):
        ws_graf.cell(row=idx_k, column=15, value=lbl_k).font = Font(color="FFFFFF", size=8)
        c_val = ws_graf.cell(row=idx_k, column=16, value=formula_k)
        c_val.number_format = "#,##0.00"
        c_val.font = Font(color="FFFFFF", size=8)

    def _estilizar_grafico_barras(
        chart: BarChart,
        titulo: str,
        ancho: float,
        alto: float,
        num_fmt: str,
        y_min: Optional[float] = None,
        y_max: Optional[float] = None,
        gap_width: int = 219,
    ) -> None:
        chart.type = "col"
        chart.style = 2
        chart.title = titulo
        chart.legend = None
        chart.width = ancho
        chart.height = alto
        chart.gapWidth = gap_width
        chart.y_axis.number_format = num_fmt
        chart.y_axis.majorGridlines = openpyxl.chart.axis.ChartLines()
        chart.x_axis.delete = False
        chart.y_axis.delete = False
        if y_min is not None:
            chart.y_axis.scaling.min = y_min
        if y_max is not None:
            chart.y_axis.scaling.max = y_max

        dl = DataLabelList()
        dl.showVal = True
        dl.showCatName = False
        dl.showSerName = False
        dl.showPercent = False
        dl.showLegendKey = False
        dl.numFmt = num_fmt
        chart.dataLabels = dl

        if chart.series:
            chart.series[0].graphicalProperties.solidFill = "5B9BD5"
            chart.series[0].graphicalProperties.line.solidFill = "5B9BD5"

    chart_ind_pct = BarChart()
    data_pct = Reference(ws_graf, min_col=16, min_row=1, max_row=5)
    cats_pct = Reference(ws_graf, min_col=15, min_row=1, max_row=5)
    chart_ind_pct.add_data(data_pct, titles_from_data=False)
    chart_ind_pct.set_categories(cats_pct)
    _estilizar_grafico_barras(
        chart_ind_pct,
        titulo="INDICADORES PRODUCTIVOS",
        ancho=16.5,
        alto=9.5,
        num_fmt="0.0%",
        y_min=0.0,
        y_max=1.2,
        gap_width=219,
    )
    ws_graf.add_chart(chart_ind_pct, "A1")

    chart_ind_kg = BarChart()
    data_kg = Reference(ws_graf, min_col=16, min_row=7, max_row=11)
    cats_kg = Reference(ws_graf, min_col=15, min_row=7, max_row=11)
    chart_ind_kg.add_data(data_kg, titles_from_data=False)
    chart_ind_kg.set_categories(cats_kg)
    _estilizar_grafico_barras(
        chart_ind_kg,
        titulo="INDICADORES PRODUCTIVOS POR KG",
        ancho=16.5,
        alto=9.5,
        num_fmt="#,##0.00",
        y_min=0.0,
        gap_width=219,
    )
    ws_graf.add_chart(chart_ind_kg, "J1")

    chart_det = BarChart()
    data_det = Reference(ws_tabla, min_col=25, max_col=37, min_row=1, max_row=1)
    cats_det = Reference(ws_tabla, min_col=25, max_col=37, min_row=3, max_row=3)
    chart_det.add_data(data_det, from_rows=True, titles_from_data=False)
    chart_det.set_categories(cats_det)
    _estilizar_grafico_barras(
        chart_det,
        titulo="DETENCIONES",
        ancho=16.5,
        alto=9.5,
        num_fmt="0.00%",
        y_min=0.0,
        y_max=0.03,
        gap_width=219,
    )
    ws_graf.add_chart(chart_det, "A20")

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    return output