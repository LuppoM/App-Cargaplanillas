from __future__ import annotations

import unicodedata
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from psycopg2.extras import RealDictCursor
from conexion import obtener_conexion

MOTIVOS_SUGERIDOS = [
    "Piso",
    "Decomiso",
    "Limpieza",
    "Puesta a punto",
    "Perdida de cinta",
    "Mal estado",
    "Fallados",
    "Raspado de paila",
    "Viruta deco",
    "Bañadora",
]


def _normalizar_texto(texto: str) -> str:
    txt = str(texto or "").strip().lower()
    txt = "".join(
        c for c in unicodedata.normalize("NFD", txt)
        if unicodedata.category(c) != "Mn"
    )
    return " ".join(txt.split())


def calcular_datos_fecha(fecha_str: str) -> Dict[str, int]:
    """
    Calcula n_semana (domingo inicio):
    - Si el año empieza en domingo (semana entera), 1 de enero = Semana 1.
    - Si el año NO empieza en domingo, los primeros días son Semana 0 y la primera semana entera = Semana 1 (se atrasa 1).
    """
    dt = datetime.strptime(fecha_str[:10], "%Y-%m-%d")
    n_semana = int(dt.strftime("%U"))
    return {
        "n_semana": n_semana,
        "anio": dt.year,
        "mes": dt.month,
    }


def rango_fechas_semana(anio: int, n_semana: int) -> Tuple[str, str]:
    """
    Devuelve (fecha_desde, fecha_hasta) en formato 'YYYY-MM-DD'
    para el esquema de semana %U (domingo a sábado).
    """
    ene_1 = datetime(anio, 1, 1)
    if ene_1.weekday() == 6:
        primer_domingo = ene_1
    else:
        dias_hasta_domingo = (6 - ene_1.weekday()) % 7
        primer_domingo = ene_1 + timedelta(days=dias_hasta_domingo)

    inicio = primer_domingo + timedelta(weeks=n_semana - 1)
    fin = inicio + timedelta(days=6)
    return inicio.strftime("%Y-%m-%d"), fin.strftime("%Y-%m-%d")


def _consultar_sectores_chocolate(cur) -> List[str]:
    """Trae los sectores activos de planta Chocolate desde public.sectores."""
    cur.execute(
        """
        SELECT DISTINCT TRIM(nombre) AS nombre_sector
        FROM public.sectores
        WHERE LOWER(TRIM(COALESCE(planta, ''))) LIKE %s
          AND COALESCE(activo, TRUE) = TRUE
          AND nombre IS NOT NULL
          AND TRIM(nombre) <> ''
        ORDER BY 1 ASC;
        """,
        ("chocolate%",),
    )
    filas = cur.fetchall()
    sectores = [str(f["nombre_sector"]).strip() for f in filas if f.get("nombre_sector")]

    if not any(s.lower() == "sin identificacion" for s in sectores):
        sectores.append("Sin identificacion")
    return sectores


def obtener_sectores_chocolate() -> List[str]:
    """Devuelve la lista de nombres de sectores de Chocolate / PRODUCCION."""
    with obtener_conexion() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            return _consultar_sectores_chocolate(cur)


def obtener_opciones_formulario() -> Dict[str, List[str]]:
    """Devuelve sectores, motivos, responsables y códigos para los combos del formulario."""
    with obtener_conexion() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            sectores = _consultar_sectores_chocolate(cur)

            cur.execute(
                """
                SELECT DISTINCT TRIM(motivo) AS motivo
                FROM public.decomisos
                WHERE motivo IS NOT NULL AND TRIM(motivo) <> ''
                ORDER BY 1 ASC;
                """
            )
            motivos_bd = [str(r["motivo"]).strip() for r in cur.fetchall() if r.get("motivo")]

            cur.execute(
                """
                SELECT DISTINCT TRIM(responsable) AS responsable
                FROM public.decomisos
                WHERE responsable IS NOT NULL AND TRIM(responsable) <> ''
                ORDER BY 1 ASC;
                """
            )
            responsables_bd = [str(r["responsable"]).strip() for r in cur.fetchall() if r.get("responsable")]

            cur.execute(
                """
                SELECT DISTINCT TRIM(codigo) AS codigo
                FROM public.decomisos
                WHERE codigo IS NOT NULL AND TRIM(codigo) <> ''
                ORDER BY 1 ASC
                LIMIT 200;
                """
            )
            codigos_bd = [str(r["codigo"]).strip() for r in cur.fetchall() if r.get("codigo")]

    motivos = list(dict.fromkeys(MOTIVOS_SUGERIDOS + motivos_bd))
    return {
        "sectores": sectores,
        "motivos": motivos,
        "responsables": responsables_bd,
        "codigos": codigos_bd,
    }


def listar_decomisos(
    anio: Optional[int] = None,
    n_semana: Optional[int] = None,
    sector: Optional[str] = None,
    fecha_desde: Optional[str] = None,
    fecha_hasta: Optional[str] = None,
    limite: int = 300,
) -> List[Dict[str, Any]]:
    with obtener_conexion() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            condiciones: List[str] = ["LOWER(TRIM(COALESCE(planta, 'Chocolates'))) LIKE %s"]
            params: List[Any] = ["chocolate%"]

            if fecha_desde and fecha_hasta:
                condiciones.append("fecha BETWEEN %s AND %s")
                params.extend([fecha_desde[:10], fecha_hasta[:10]])
            else:
                if anio:
                    condiciones.append("anio = %s")
                    params.append(anio)
                if n_semana is not None:
                    condiciones.append("n_semana = %s")
                    params.append(n_semana)

            if sector and sector.strip().upper() != "TODOS":
                condiciones.append("LOWER(TRIM(sector)) = LOWER(TRIM(%s))")
                params.append(sector.strip())

            where_sql = f"WHERE {' AND '.join(condiciones)}"
            params.append(limite)

            cur.execute(
                f"""
                SELECT id,
                       TO_CHAR(fecha, 'dd-MM-yyyy') AS fecha,
                       COALESCE(codigo, '') AS codigo,
                       COALESCE(motivo, '') AS motivo,
                       COALESCE(sector, '') AS sector,
                       COALESCE(peso, 0) AS peso,
                       COALESCE(responsable, '') AS responsable,
                       n_semana,
                       anio,
                       mes,
                       COALESCE(planta, 'Chocolates') AS planta,
                       COALESCE(creado_por, '') AS creado_por
                FROM public.decomisos
                {where_sql}
                ORDER BY fecha DESC, id DESC
                LIMIT %s;
                """,
                tuple(params),
            )
            filas = cur.fetchall()
            return [
                {
                    "id": f["id"],
                    "fecha": f["fecha"],
                    "codigo": f["codigo"],
                    "motivo": f["motivo"],
                    "sector": f["sector"],
                    "peso": float(f["peso"] or 0),
                    "responsable": f["responsable"],
                    "n_semana": f["n_semana"],
                    "anio": f["anio"],
                    "mes": f["mes"],
                    "planta": f["planta"],
                    "creado_por": f["creado_por"],
                }
                for f in filas
            ]


def registrar_decomiso(datos: Dict[str, Any]) -> Dict[str, Any]:
    fecha = str(datos.get("fecha", "")).strip()
    if not fecha:
        raise ValueError("La fecha es obligatoria.")

    info_fecha = calcular_datos_fecha(fecha)
    n_semana = int(datos.get("n_semana") if datos.get("n_semana") is not None else info_fecha["n_semana"])
    anio = int(datos.get("anio") or info_fecha["anio"])
    mes = int(datos.get("mes") or info_fecha["mes"])

    codigo = str(datos.get("codigo") or "").strip() or None
    motivo = str(datos.get("motivo") or "").strip()
    sector = str(datos.get("sector") or "").strip()
    peso = float(datos.get("peso") or 0)
    responsable = str(datos.get("responsable") or "").strip() or None
    planta = str(datos.get("planta") or "Chocolates").strip()
    creado_por = str(datos.get("creado_por") or "").strip() or None

    if not motivo or not sector:
        raise ValueError("Motivo y sector son obligatorios.")
    if peso <= 0:
        raise ValueError("El peso debe ser mayor a 0.")

    with obtener_conexion() as conn:
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    INSERT INTO public.decomisos
                        (fecha, codigo, motivo, sector, peso, responsable, n_semana, anio, mes, planta, creado_por)
                    VALUES
                        (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id;
                    """,
                    (fecha, codigo, motivo, sector, peso, responsable, n_semana, anio, mes, planta, creado_por),
                )
                nuevo_id = cur.fetchone()["id"]
            conn.commit()
            return {"ok": True, "id": nuevo_id, "n_semana": n_semana, "anio": anio, "mes": mes}
        except Exception:
            conn.rollback()
            raise


def actualizar_decomiso(id_decomiso: int, datos: Dict[str, Any]) -> bool:
    fecha = str(datos.get("fecha", "")).strip()
    if not fecha:
        raise ValueError("La fecha es obligatoria.")

    info_fecha = calcular_datos_fecha(fecha)
    n_semana = int(datos.get("n_semana") if datos.get("n_semana") is not None else info_fecha["n_semana"])
    anio = int(datos.get("anio") or info_fecha["anio"])
    mes = int(datos.get("mes") or info_fecha["mes"])

    codigo = str(datos.get("codigo") or "").strip() or None
    motivo = str(datos.get("motivo") or "").strip()
    sector = str(datos.get("sector") or "").strip()
    peso = float(datos.get("peso") or 0)
    responsable = str(datos.get("responsable") or "").strip() or None

    if not motivo or not sector:
        raise ValueError("Motivo y sector son obligatorios.")
    if peso <= 0:
        raise ValueError("El peso debe ser mayor a 0.")

    with obtener_conexion() as conn:
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    UPDATE public.decomisos
                    SET fecha = %s,
                        codigo = %s,
                        motivo = %s,
                        sector = %s,
                        peso = %s,
                        responsable = %s,
                        n_semana = %s,
                        anio = %s,
                        mes = %s
                    WHERE id = %s;
                    """,
                    (fecha, codigo, motivo, sector, peso, responsable, n_semana, anio, mes, id_decomiso),
                )
                actualizado = cur.rowcount > 0
            conn.commit()
            return actualizado
        except Exception:
            conn.rollback()
            raise


def eliminar_decomiso(id_decomiso: int) -> bool:
    with obtener_conexion() as conn:
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("DELETE FROM public.decomisos WHERE id = %s;", (id_decomiso,))
                eliminado = cur.rowcount > 0
            conn.commit()
            return eliminado
        except Exception:
            conn.rollback()
            raise


def obtener_resumen_semanal(
    anio: Optional[int] = None,
    n_semana: Optional[int] = None,
    fecha_desde: Optional[str] = None,
    fecha_hasta: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Cruza Kg elaborados (public.planillas por rango desde/hasta) vs Kg decomiso (public.decomisos)
    para los sectores de Chocolate en public.sectores.
    """
    if not (fecha_desde and fecha_hasta):
        if anio is None or n_semana is None:
            raise ValueError("Debés indicar fecha_desde/fecha_hasta o anio/n_semana.")
        fecha_desde, fecha_hasta = rango_fechas_semana(anio, n_semana)
    else:
        fecha_desde = fecha_desde[:10]
        fecha_hasta = fecha_hasta[:10]

    with obtener_conexion() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            sectores_choco = _consultar_sectores_chocolate(cur)
            mapa_oficial = {_normalizar_texto(s): s for s in sectores_choco}

            kg_elaborados_map: Dict[str, float] = {s: 0.0 for s in sectores_choco}
            kg_decomiso_map: Dict[str, float] = {s: 0.0 for s in sectores_choco}

            # 1. Kg elaborados desde public.planillas usando rango desde/hasta
            cur.execute(
                """
                SELECT TRIM(centro_trabajo) AS linea,
                       COALESCE(SUM(kg_cajas_reales), 0) AS total_kg
                FROM public.planillas
                WHERE fecha IS NOT NULL
                  AND TRIM(fecha) <> ''
                  AND (
                      CASE
                          WHEN TRIM(fecha) LIKE '__/__/____' THEN TO_DATE(TRIM(fecha), 'DD/MM/YYYY')
                          WHEN TRIM(fecha) LIKE '____-__-__' THEN TO_DATE(TRIM(fecha), 'YYYY-MM-DD')
                          ELSE NULL
                      END
                  ) BETWEEN TO_DATE(%s, 'YYYY-MM-DD') AND TO_DATE(%s, 'YYYY-MM-DD')
                  AND LOWER(TRIM(COALESCE(planta, ''))) LIKE %s
                GROUP BY TRIM(centro_trabajo);
                """,
                (fecha_desde, fecha_hasta, "chocolate%"),
            )
            for row in cur.fetchall():
                kg_f = float(row["total_kg"] or 0)
                key = _normalizar_texto(row["linea"])

                if key in mapa_oficial:
                    destino = mapa_oficial[key]
                elif key.startswith("boiler") and "boiler" in mapa_oficial:
                    destino = mapa_oficial["boiler"]
                else:
                    destino = next(
                        (oficial for norm, oficial in mapa_oficial.items()
                         if norm and norm != "sin identificacion" and (norm in key or key in norm)),
                        mapa_oficial.get("sin identificacion", "Sin identificacion"),
                    )

                kg_elaborados_map[destino] += kg_f

            # 2. Kg decomiso desde public.decomisos usando rango desde/hasta
            cur.execute(
                """
                SELECT TRIM(sector) AS sector,
                       COALESCE(SUM(peso), 0) AS total_peso
                FROM public.decomisos
                WHERE fecha BETWEEN %s AND %s
                  AND LOWER(TRIM(COALESCE(planta, 'Chocolates'))) LIKE %s
                GROUP BY TRIM(sector);
                """,
                (fecha_desde, fecha_hasta, "chocolate%"),
            )
            for row in cur.fetchall():
                peso_f = float(row["total_peso"] or 0)
                key = _normalizar_texto(row["sector"])
                if key in mapa_oficial:
                    kg_decomiso_map[mapa_oficial[key]] += peso_f
                else:
                    sin_id = mapa_oficial.get("sin identificacion", "Sin identificacion")
                    kg_decomiso_map[sin_id] += peso_f

    total_elaborados = round(sum(kg_elaborados_map.values()), 2)
    total_decomiso = round(sum(kg_decomiso_map.values()), 2)

    filas_informe = []
    for sec in sectores_choco:
        elab = round(kg_elaborados_map[sec], 2)
        deco = round(kg_decomiso_map[sec], 2)
        if elab <= 0 and deco <= 0:
            continue

        if _normalizar_texto(sec) == "sin identificacion":
            pct = round((deco / total_elaborados) * 100, 2) if total_elaborados > 0 else None
        else:
            pct = round((deco / elab) * 100, 2) if elab > 0 else None

        filas_informe.append(
            {
                "sector": sec,
                "kg_elaborados": elab,
                "kg_decomiso": deco,
                "porcentaje": pct,
            }
        )

    pct_total = round((total_decomiso / total_elaborados) * 100, 2) if total_elaborados > 0 else 0.0

    info_desde = calcular_datos_fecha(fecha_desde)
    return {
        "anio": anio if anio is not None else info_desde["anio"],
        "n_semana": n_semana if n_semana is not None else info_desde["n_semana"],
        "fecha_desde": fecha_desde,
        "fecha_hasta": fecha_hasta,
        "filas": filas_informe,
        "total_elaborados": total_elaborados,
        "total_decomiso": total_decomiso,
        "porcentaje_total": pct_total,
    }