from __future__ import annotations
import zipfile
import xml.etree.ElementTree as ET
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

HEADERS_TABLA = [
    "Mes",                      # A (1)
    "Fecha",                    # B (2)
    "TURNO",                    # C (3)
    "H/Prog",                   # D (4)
    "Linea",                    # E (5)
    "Familia",                  # F (6)
    "Marca",                    # G (7)
    "TIPO",                     # H (8) -> MP / PT / SE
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


def _buscar_ruta_plantilla() -> Optional[str]:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    candidatos = [
        os.path.join(base_dir, "static", "Plantilla.xlsx"),
        os.path.join(base_dir, "static", "plantilla.xlsx"),
        os.path.join(os.getcwd(), "static", "Plantilla.xlsx"),
        os.path.join(os.getcwd(), "static", "plantilla.xlsx"),
        os.path.join(base_dir, "Plantilla.xlsx"),
        os.path.join(base_dir, "plantilla.xlsx"),
        os.path.join(base_dir, "informe diario.xlsx"),
    ]
    for ruta in candidatos:
        if os.path.isfile(ruta):
            return ruta
    return None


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


def _construir_workbook_desde_cero() -> openpyxl.Workbook:
    """Respaldo por si static/Plantilla.xlsx no estuviera presente en disco."""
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

    for col_idx, titulo in enumerate(HEADERS_TABLA, start=1):
        cell = ws_tabla.cell(row=3, column=col_idx, value=titulo)
        cell.font = font_header
        cell.fill = fill_header
        cell.alignment = align_center
        cell.border = border_cell
    ws_tabla.row_dimensions[3].height = 26

    for col_idx in range(1, 44):
        c2 = ws_tabla.cell(row=2, column=col_idx)
        c2.font = font_bold
        c2.fill = fill_subtotal
        c2.border = border_cell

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

    def _estilizar(chart: BarChart, titulo: str, num_fmt: str, y_max: Optional[float] = None) -> None:
        chart.type = "col"
        chart.style = 2
        chart.title = titulo
        chart.legend = None
        chart.width = 16.5
        chart.height = 9.5
        chart.gapWidth = 219
        chart.y_axis.number_format = num_fmt
        chart.y_axis.scaling.min = 0.0
        if y_max is not None:
            chart.y_axis.scaling.max = y_max
        dl = DataLabelList()
        dl.showVal = True
        dl.numFmt = num_fmt
        chart.dataLabels = dl
        if chart.series:
            chart.series[0].graphicalProperties.solidFill = "5B9BD5"
            chart.series[0].graphicalProperties.line.solidFill = "5B9BD5"

    c1 = BarChart()
    c1.add_data(Reference(ws_graf, min_col=16, min_row=1, max_row=5), titles_from_data=False)
    c1.set_categories(Reference(ws_graf, min_col=15, min_row=1, max_row=5))
    _estilizar(c1, "INDICADORES PRODUCTIVOS", "0.0%", y_max=1.2)
    ws_graf.add_chart(c1, "A1")

    c2 = BarChart()
    c2.add_data(Reference(ws_graf, min_col=16, min_row=7, max_row=11), titles_from_data=False)
    c2.set_categories(Reference(ws_graf, min_col=15, min_row=7, max_row=11))
    _estilizar(c2, "INDICADORES PRODUCTIVOS POR KG", "#,##0.00")
    ws_graf.add_chart(c2, "J1")

    c3 = BarChart()
    c3.add_data(Reference(ws_tabla, min_col=25, max_col=37, min_row=1, max_row=1), from_rows=True, titles_from_data=False)
    c3.set_categories(Reference(ws_tabla, min_col=25, max_col=37, min_row=3, max_row=3))
    _estilizar(c3, "DETENCIONES", "0.00%")
    ws_graf.add_chart(c3, "A20")

    return wb


def _preservar_slicers_desde_plantilla(plantilla_path: str, xlsx_generado: BytesIO) -> BytesIO:
    """Restaura los 6 segmentadores (slicers), sus cajas visuales en drawing1.xml y los IDs originales de tablas."""
    xlsx_generado.seek(0)
    out_final = BytesIO()

    with zipfile.ZipFile(plantilla_path, "r") as z_tpl, zipfile.ZipFile(xlsx_generado, "r") as z_gen:
        slicer_files = [
            f for f in z_tpl.namelist()
            if f.startswith("xl/slicers/") or f.startswith("xl/slicerCaches/")
        ]
        if not slicer_files:
            xlsx_generado.seek(0)
            return xlsx_generado

        ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        ns_rel = "http://schemas.openxmlformats.org/package/2006/relationships"
        ns_r_doc = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        ns_xdr = "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"

        # 1. Content_Types.xml: registrar tipos de slicers y slicerCaches
        ct_tpl = ET.fromstring(z_tpl.read("[Content_Types].xml"))
        ct_gen = ET.fromstring(z_gen.read("[Content_Types].xml"))
        ns_ct = {"ct": "http://schemas.openxmlformats.org/package/2006/content-types"}

        overrides_gen = {el.attrib.get("PartName") for el in ct_gen.findall("ct:Override", ns_ct)}
        for el in ct_tpl.findall("ct:Override", ns_ct):
            part = el.attrib.get("PartName", "")
            if ("/xl/slicers/" in part or "/xl/slicerCaches/" in part) and part not in overrides_gen:
                ct_gen.append(el)

        # 2. Restaurar IDs originales de Tabla4 (id="4") y Tabla1 (id="1") para que coincidan con slicerCache1..7
        reemplazos: Dict[str, bytes] = {}
        for item_name in z_gen.namelist():
            if item_name.startswith("xl/tables/table") and item_name.endswith(".xml"):
                tbl_xml = ET.fromstring(z_gen.read(item_name))
                t_name = tbl_xml.attrib.get("name", "")
                if t_name == "Tabla4":
                    tbl_xml.attrib["id"] = "4"
                elif t_name == "Tabla1":
                    tbl_xml.attrib["id"] = "1"
                reemplazos[item_name] = ET.tostring(tbl_xml, encoding="utf-8", xml_declaration=True)

        # 3. workbook.xml y workbook.xml.rels: registrar slicerCaches
        wb_tpl = ET.fromstring(z_tpl.read("xl/workbook.xml"))
        wb_gen = ET.fromstring(z_gen.read("xl/workbook.xml"))
        rels_tpl = ET.fromstring(z_tpl.read("xl/_rels/workbook.xml.rels"))
        rels_gen = ET.fromstring(z_gen.read("xl/_rels/workbook.xml.rels"))

        existing_rids = {r.attrib.get("Id") for r in rels_gen.findall(f"{{{ns_rel}}}Relationship")}
        max_rid = max(
            [int(rid[3:]) for rid in existing_rids if rid and rid.startswith("rId") and rid[3:].isdigit()] + [0]
        )

        rid_map: Dict[str, str] = {}
        for rel in rels_tpl.findall(f"{{{ns_rel}}}Relationship"):
            if "slicerCache" in rel.attrib.get("Type", ""):
                old_id = rel.attrib["Id"]
                max_rid += 1
                new_id = f"rId{max_rid}"
                rid_map[old_id] = new_id
                rel.attrib["Id"] = new_id
                rels_gen.append(rel)

        for ext_lst in wb_tpl.findall(f"{{{ns_main}}}extLst"):
            for ext in list(ext_lst):
                if "slicerCaches" in ext.tag or any("slicerCache" in c.tag for c in ext):
                    for sc in ext.iter():
                        old_rid = sc.attrib.get(f"{{{ns_r_doc}}}id")
                        if old_rid in rid_map:
                            sc.attrib[f"{{{ns_r_doc}}}id"] = rid_map[old_rid]
                    target_ext_lst = wb_gen.find(f"{{{ns_main}}}extLst")
                    if target_ext_lst is None:
                        target_ext_lst = ET.SubElement(wb_gen, f"{{{ns_main}}}extLst")
                    target_ext_lst.append(ext)

        # 4. Vincular slicer1.xml en GRAFICOS (sheet1.xml) y copiar el grupo visual de slicers en drawing1.xml
        sheet1_tpl = ET.fromstring(z_tpl.read("xl/worksheets/sheet1.xml"))
        sheet1_gen = ET.fromstring(z_gen.read("xl/worksheets/sheet1.xml"))
        s1_rels_tpl = ET.fromstring(z_tpl.read("xl/worksheets/_rels/sheet1.xml.rels"))
        s1_rels_gen = ET.fromstring(z_gen.read("xl/worksheets/_rels/sheet1.xml.rels"))

        s1_existing = {r.attrib.get("Id") for r in s1_rels_gen.findall(f"{{{ns_rel}}}Relationship")}
        s1_max = max(
            [int(rid[3:]) for rid in s1_existing if rid and rid.startswith("rId") and rid[3:].isdigit()] + [0]
        )
        s1_rid_map: Dict[str, str] = {}
        for rel in s1_rels_tpl.findall(f"{{{ns_rel}}}Relationship"):
            if "slicer" in rel.attrib.get("Type", ""):
                old_id = rel.attrib["Id"]
                s1_max += 1
                new_id = f"rId{s1_max}"
                s1_rid_map[old_id] = new_id
                rel.attrib["Id"] = new_id
                s1_rels_gen.append(rel)

        for ext_lst in sheet1_tpl.findall(f"{{{ns_main}}}extLst"):
            for ext in list(ext_lst):
                if "slicerList" in ext.tag or any("slicer" in c.tag for c in ext):
                    for sl in ext.iter():
                        old_rid = sl.attrib.get(f"{{{ns_r_doc}}}id")
                        if old_rid in s1_rid_map:
                            sl.attrib[f"{{{ns_r_doc}}}id"] = s1_rid_map[old_rid]
                    t_ext_lst = sheet1_gen.find(f"{{{ns_main}}}extLst")
                    if t_ext_lst is None:
                        t_ext_lst = ET.SubElement(sheet1_gen, f"{{{ns_main}}}extLst")
                    t_ext_lst.append(ext)

        # Inyectar las cajas visuales de los 6 slicers (<xdr:grpSp>) en drawing1.xml
        if "xl/drawings/drawing1.xml" in z_tpl.namelist() and "xl/drawings/drawing1.xml" in z_gen.namelist():
            d1_tpl = ET.fromstring(z_tpl.read("xl/drawings/drawing1.xml"))
            d1_gen = ET.fromstring(z_gen.read("xl/drawings/drawing1.xml"))
            for anchor in d1_tpl.findall(f"{{{ns_xdr}}}twoCellAnchor"):
                if anchor.find(f"{{{ns_xdr}}}grpSp") is not None:
                    d1_gen.append(anchor)
            reemplazos["xl/drawings/drawing1.xml"] = ET.tostring(d1_gen, encoding="utf-8", xml_declaration=True)

        # 5. También preservar slicer2.xml y drawing2.xml en DETENCIONES (sheet3.xml) si existen en la plantilla
        if "xl/slicers/slicer2.xml" in z_tpl.namelist() and "xl/worksheets/sheet3.xml" in z_gen.namelist():
            s3_tpl = ET.fromstring(z_tpl.read("xl/worksheets/sheet3.xml"))
            s3_gen = ET.fromstring(z_gen.read("xl/worksheets/sheet3.xml"))
            s3_rels_tpl = ET.fromstring(z_tpl.read("xl/worksheets/_rels/sheet3.xml.rels"))
            s3_rels_gen = ET.fromstring(z_gen.read("xl/worksheets/_rels/sheet3.xml.rels"))

            s3_existing = {r.attrib.get("Id") for r in s3_rels_gen.findall(f"{{{ns_rel}}}Relationship")}
            s3_max = max(
                [int(rid[3:]) for rid in s3_existing if rid and rid.startswith("rId") and rid[3:].isdigit()] + [0]
            )
            s3_rid_map: Dict[str, str] = {}
            for rel in s3_rels_tpl.findall(f"{{{ns_rel}}}Relationship"):
                rtype = rel.attrib.get("Type", "")
                if "slicer" in rtype or "drawing" in rtype:
                    old_id = rel.attrib["Id"]
                    s3_max += 1
                    new_id = f"rId{s3_max}"
                    s3_rid_map[old_id] = new_id
                    rel.attrib["Id"] = new_id
                    s3_rels_gen.append(rel)

            for drw in s3_tpl.findall(f"{{{ns_main}}}drawing"):
                old_rid = drw.attrib.get(f"{{{ns_r_doc}}}id")
                if old_rid in s3_rid_map and s3_gen.find(f"{{{ns_main}}}drawing") is None:
                    drw.attrib[f"{{{ns_r_doc}}}id"] = s3_rid_map[old_rid]
                    s3_gen.append(drw)

            for ext_lst in s3_tpl.findall(f"{{{ns_main}}}extLst"):
                for ext in list(ext_lst):
                    if "slicerList" in ext.tag or any("slicer" in c.tag for c in ext):
                        for sl in ext.iter():
                            old_rid = sl.attrib.get(f"{{{ns_r_doc}}}id")
                            if old_rid in s3_rid_map:
                                sl.attrib[f"{{{ns_r_doc}}}id"] = s3_rid_map[old_rid]
                        t_ext_lst = s3_gen.find(f"{{{ns_main}}}extLst")
                        if t_ext_lst is None:
                            t_ext_lst = ET.SubElement(s3_gen, f"{{{ns_main}}}extLst")
                        t_ext_lst.append(ext)

            reemplazos["xl/worksheets/sheet3.xml"] = ET.tostring(s3_gen, encoding="utf-8", xml_declaration=True)
            reemplazos["xl/worksheets/_rels/sheet3.xml.rels"] = ET.tostring(s3_rels_gen, encoding="utf-8", xml_declaration=True)

        reemplazos["[Content_Types].xml"] = ET.tostring(ct_gen, encoding="utf-8", xml_declaration=True)
        reemplazos["xl/workbook.xml"] = ET.tostring(wb_gen, encoding="utf-8", xml_declaration=True)
        reemplazos["xl/_rels/workbook.xml.rels"] = ET.tostring(rels_gen, encoding="utf-8", xml_declaration=True)
        reemplazos["xl/worksheets/sheet1.xml"] = ET.tostring(sheet1_gen, encoding="utf-8", xml_declaration=True)
        reemplazos["xl/worksheets/_rels/sheet1.xml.rels"] = ET.tostring(s1_rels_gen, encoding="utf-8", xml_declaration=True)

        with zipfile.ZipFile(out_final, "w", zipfile.ZIP_DEFLATED) as z_out:
            for item in z_gen.infolist():
                data = reemplazos.get(item.filename, z_gen.read(item.filename))
                z_out.writestr(item, data)
            for sf in slicer_files:
                if sf not in z_gen.namelist():
                    z_out.writestr(sf, z_tpl.read(sf))
            if "xl/drawings/drawing2.xml" in z_tpl.namelist() and "xl/drawings/drawing2.xml" not in z_gen.namelist():
                z_out.writestr("xl/drawings/drawing2.xml", z_tpl.read("xl/drawings/drawing2.xml"))

    out_final.seek(0)
    return out_final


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

    # Cargar static/Plantilla.xlsx para conservar los 6 Slicers (segmentadores de datos)
    ruta_plantilla = _buscar_ruta_plantilla()
    if ruta_plantilla:
        wb = openpyxl.load_workbook(ruta_plantilla)
    else:
        wb = _construir_workbook_desde_cero()

    ws_tabla = wb["TABLA"] if "TABLA" in wb.sheetnames else wb.create_sheet(title="TABLA")
    ws_deten = wb["DETENCIONES"] if "DETENCIONES" in wb.sheetnames else wb.create_sheet(title="DETENCIONES")

    font_regular = Font(name="Calibri", size=10, color="0F172A")
    thin_side = Side(style="thin", color="CBD5E1")
    border_cell = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

    align_center = Alignment(horizontal="center", vertical="center")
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

    # Limpiar datos anteriores en TABLA (fila 4 en adelante)
    max_prev_tabla = max(ws_tabla.max_row, 50)
    for row_del in range(4, max_prev_tabla + 1):
        for col_del in range(1, 44):
            ws_tabla.cell(row=row_del, column=col_del).value = None

    start_row = 4
    for idx, reg in enumerate(registros_ord):
        r = start_row + idx
        fecha_dt = _parse_fecha_dt(reg.get("fecha"))
        hs_prog = float(reg.get("horas_trabajadas") or 0)
        linea = str(reg.get("centro_trabajo") or "").strip()
        familia = _normalizar_familia_planta(reg.get("planta"))
        codigo_raw = str(reg.get("codigo") or "").strip()
        codigo_val: Any = int(codigo_raw) if codigo_raw.isdigit() else codigo_raw

        prod_bu = float(reg.get("kg_cajas_reales") or 0)
        repro_kg = float(reg.get("reproceso_kg") or 0)
        deco_kg = float(reg.get("decomiso_kg") or 0)
        peso_prom = float(reg.get("peso_promedio_unid_kg") or 0)
        scrap_kg = float(reg.get("scrap_flex_kg") or 0)

        teorico = _buscar_teorico(teoricos, codigo_raw, linea)

        # Priorizar siempre la dotación teórica vigente del maestro de teóricos si existe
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
        desvio_peso: Any = "N/D"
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

            # Cálculo de Produccion KG consistente con el frontend
            if uxb == 1 and peso_t == 1:
                prod_kg = prod_bu
            else:
                uxb_eff = uxb if uxb > 0 else 1.0
                peso_ef = peso_prom if peso_prom > 0 else peso_t
                peso_por_bulto = uxb_eff * peso_ef
                if peso_por_bulto > 0:
                    prod_kg = prod_bu * peso_por_bulto

            # Fórmula idéntica a Excel:
            # =SI(DotReal>0; (KgTeoricosHora * Horas * DotReal / DotTeorica); (KgTeoricosHora * Horas))
            if dot_real > 0 and dot_teor > 0:
                kg_teorico = kg_teoricos_hora * hs_prog * (dot_real / dot_teor)
            else:
                kg_teorico = kg_teoricos_hora * hs_prog

            if peso_prom > 0 and peso_t > 0 and uxb > 1:
                desvio_peso = round((peso_prom - peso_t) * uxb * prod_bu, 4)

            ct_unit = float(
                teorico.get("flex_unid_kg")
                or teorico.get("ct_flex")
                or teorico.get("consumo_flex")
                or 0
            )
            if ct_unit > 0:
                ct_flex = round(ct_unit * prod_bu, 4)

        deten_vals = [float(reg.get(col_name) or 0) for col_name in ORDEN_COLS_TABLA_DETEN]

        row_values = [
            f"=MONTH(B{r})" if isinstance(fecha_dt, datetime) else "",  # A: Mes
            fecha_dt,                                                     # B: Fecha
            str(reg.get("turno") or ""),                                  # C: TURNO
            hs_prog,                                                      # D: H/Prog
            linea,                                                        # E: Linea
            familia,                                                      # F: Familia (Chocolates / Golosinas)
            marca,                                                        # G: Marca
            tipo,                                                         # H: TIPO (MP / PT / SE)
            codigo_val,                                                   # I: Codigo
            descripcion,                                                  # J: Descripcion
            prod_bu,                                                      # K: Produccion BU
            round(kg_teorico, 3),                                         # L: KG/ T
            round(prod_kg, 3),                                            # M: Produccion KG
            f"=IF(L{r}>0, M{r}/L{r}, 0)",                                # N: % Eficiencia
            repro_kg,                                                     # O: Reproceso KG
            f"=IF((O{r}+M{r})>0, O{r}/(O{r}+M{r}), 0)",                   # P: % Reproceso
            deco_kg,                                                      # Q: Decomiso KG
            f"=IF((Q{r}+M{r})>0, Q{r}/(Q{r}+M{r}), 0)",                   # R: %2 (% Decomiso)
            peso_prom if peso_prom > 0 else "N/D",                        # S: Peso Promedio
            desvio_peso,                                                  # T: KG Desvio Peso
            f'=IF(ISNUMBER(T{r}), IF(M{r}>0, T{r}/M{r}, 0), 0)',          # U: %3 (% Desvio Peso)
            scrap_kg,                                                     # V: Scrap KG
            ct_flex,                                                      # W: CT de Flex KG
            f"=IF((V{r}+W{r})>0, V{r}/(V{r}+W{r}), 0)",                   # X: %4 (% Scrap)
            *deten_vals,                                                  # Y..AJ: 12 detenciones
            f"=SUM(Y{r}:AJ{r})",                                          # AK: Total Deten
            f"=IF(D{r}>0, AK{r}/(D{r}*60), 0)",                           # AL: % In
            round(hs_prog * dot_real_efectiva, 2),                        # AM: HH x HR
            round(hs_prog * dot_teor, 2),                                 # AN: HH x FI
            dot_real_efectiva,                                            # AO: Dotación Real
            reg.get("id") or "",                                          # AP: Nº DE REGISTRO
            f"=N{r}+P{r}+R{r}+X{r}+AL{r}",                                # AQ: % RENDIMIENTO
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

    # Actualizar fila 2 (Subtotales dinámicos que alimentan los gráficos y slicers)
    ws_tabla.cell(row=2, column=4, value=f"=SUBTOTAL(9,D{start_row}:D{end_row})*60")
    for col_sum in (11, 12, 13, 15, 17, 20, 22, 23, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 39, 40):
        col_let = get_column_letter(col_sum)
        ws_tabla.cell(row=2, column=col_sum, value=f"=SUBTOTAL(9,{col_let}{start_row}:{col_let}{end_row})")
    ws_tabla.cell(row=2, column=14, value="=IF(L2>0, M2/L2, 0)")
    ws_tabla.cell(row=2, column=16, value="=IF((O2+M2)>0, O2/(O2+M2), 0)")
    ws_tabla.cell(row=2, column=18, value="=IF((Q2+M2)>0, Q2/(Q2+M2), 0)")
    ws_tabla.cell(row=2, column=21, value="=IF(M2>0, T2/M2, 0)")
    ws_tabla.cell(row=2, column=24, value="=IF((V2+W2)>0, V2/(V2+W2), 0)")
    ws_tabla.cell(row=2, column=38, value="=IF(D2>0, AK2/D2, 0)")
    ws_tabla.cell(row=2, column=41, value=f"=SUBTOTAL(9,AO{start_row}:AO{end_row})")

    # Actualizar fecha en B1
    ws_tabla.cell(row=1, column=2, value=_parse_fecha_dt(fecha_desde))
    if isinstance(ws_tabla.cell(row=1, column=2).value, datetime):
        ws_tabla.cell(row=1, column=2).number_format = "dd/mm/yyyy"

    # Expandir o crear Tabla4 para que los 6 segmentadores de datos cubran todas las filas
    if "Tabla4" in ws_tabla.tables:
        tabla_obj = ws_tabla.tables["Tabla4"]
        tabla_obj.ref = f"A3:AQ{end_row}"
        if tabla_obj.autoFilter is not None:
            tabla_obj.autoFilter.ref = f"A3:AQ{end_row}"
    elif registros_ord:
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

    # Limpiar y cargar registros detallados en DETENCIONES (fila 21 en adelante)
    max_prev_det = max(ws_deten.max_row, 50)
    for r_del in range(21, max_prev_det + 1):
        for c_del in range(1, 6):
            ws_deten.cell(row=r_del, column=c_del).value = None

    curr_det_row = 21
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

    end_det_row = max(21, curr_det_row - 1)
    if "Tabla1" in ws_deten.tables:
        tabla_det = ws_deten.tables["Tabla1"]
        tabla_det.ref = f"A20:D{end_det_row}"
        if tabla_det.autoFilter is not None:
            tabla_det.autoFilter.ref = f"A20:D{end_det_row}"

    output = BytesIO()
    wb.save(output)
    output.seek(0)
    if ruta_plantilla:
        return _preservar_slicers_desde_plantilla(ruta_plantilla, output)
    return output