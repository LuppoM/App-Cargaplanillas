from psycopg2.extras import RealDictCursor
from conexion import obtener_conexion

MAP_TALLERES = [
    ("detencion_produccion", "Producción"),
    ("detencion_refrigerio", "Refrigerio"),
    ("detencion_mecanico", "Mecánico"),
    ("detencion_electrico", "Eléctrico"),
    ("detencion_calidad", "Calidad"),
    ("detencion_programacion", "Programación"),
    ("detencion_limpieza", "Limpieza"),
    ("detencion_abastecimiento", "Abastecimiento"),
    ("detencion_desarrollo", "Desarrollo"),
    ("detencion_alistamiento", "Alistamiento"),
    ("detencion_rrhh", "RRHH"),
    ("detencion_suministro", "Suministro"),
]


def obtener_planillas(planta=None, limit=100, offset=0, buscar=None, fecha=None):
    with obtener_conexion() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            condiciones = []
            params = []

            if planta:
                condiciones.append("LOWER(TRIM(planta)) = LOWER(TRIM(%s))")
                params.append(planta)

            if fecha:
                # Acepta YYYY-MM-DD (desde <input type="date">) y lo compara contra DD/MM/YYYY o YYYY-MM-DD
                partes = str(fecha).strip().split("-")
                if len(partes) == 3:
                    fecha_dmy = f"{partes[2]}/{partes[1]}/{partes[0]}"
                    condiciones.append("(TRIM(fecha) = %s OR TRIM(fecha) = %s)")
                    params.extend([fecha, fecha_dmy])
                else:
                    condiciones.append("TRIM(fecha) = %s")
                    params.append(fecha)

            if buscar:
                like_val = f"%{str(buscar).strip()}%"
                condiciones.append("""(
                    LOWER(codigo) LIKE LOWER(%s)
                    OR LOWER(centro_trabajo) LIKE LOWER(%s)
                    OR LOWER(turno) LIKE LOWER(%s)
                    OR CAST(id AS TEXT) LIKE %s
                )""")
                params.extend([like_val, like_val, like_val, like_val])

            where_sql = f"WHERE {' AND '.join(condiciones)}" if condiciones else ""
            params.extend([int(limit), int(offset)])

            sql = f"""
                SELECT * FROM planillas
                {where_sql}
                ORDER BY id DESC
                LIMIT %s OFFSET %s;
            """
            cur.execute(sql, tuple(params))
            return cur.fetchall()


def obtener_planilla_por_id(planilla_id: int):
    with obtener_conexion() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT * FROM planillas WHERE id = %s;", (planilla_id,))
            registro = cur.fetchone()
            if not registro:
                return None

            cur.execute("""
                SELECT id, taller, descripcion, horas
                FROM planillas_detenciones
                WHERE planilla_id = %s
                ORDER BY id ASC;
            """, (planilla_id,))
            registro["detenciones"] = cur.fetchall()
            return registro


def _preparar_valores_detenciones(datos: dict):
    """
    Asegura las 12 columnas de minutos en 'datos' (para la tabla planillas)
    y arma las filas para insertar en 'planillas_detenciones' (en horas + descripcion).
    """
    detenciones_lista = datos.pop("detenciones", None) or []

    # 1. Inicializar los 12 campos de minutos en 0 por defecto
    for col, _ in MAP_TALLERES:
        datos[col] = float(datos.get(col) or 0)

    # 2. Si viene el array 'detenciones' desde el frontend, sincronizar ambos
    filas_detalle = []
    if detenciones_lista:
        mapa_nombre_a_col = {nombre.lower(): col for col, nombre in MAP_TALLERES}
        mapa_sin_tilde = {
            "produccion": "detencion_produccion",
            "refrigerio": "detencion_refrigerio",
            "mecanico": "detencion_mecanico",
            "electrico": "detencion_electrico",
            "calidad": "detencion_calidad",
            "programacion": "detencion_programacion",
            "limpieza": "detencion_limpieza",
            "abastecimiento": "detencion_abastecimiento",
            "desarrollo": "detencion_desarrollo",
            "alistamiento": "detencion_alistamiento",
            "rrhh": "detencion_rrhh",
            "suministro": "detencion_suministro",
        }

        for d in detenciones_lista:
            taller = str(d.get("taller", "")).strip()
            desc = str(d.get("descripcion", "")).strip()
            horas = float(d.get("horas") or 0)
            minutos = round(horas * 60, 2)

            clave = taller.lower()
            col = mapa_nombre_a_col.get(clave) or mapa_sin_tilde.get(clave)
            if col:
                datos[col] = minutos

            if horas > 0:
                filas_detalle.append((taller, desc, round(horas, 4)))

    return filas_detalle


def insertar_planilla(datos: dict):
    filas_detalle = _preparar_valores_detenciones(datos)
    datos["cantdeclarada"] = float(datos.get("cantdeclarada") or 0)

    with obtener_conexion() as conn:
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                sql_planilla = """
                    INSERT INTO planillas (
                        fecha, planta, centro_trabajo, codigo, turno,
                        dotacion_teorica, horas_trabajadas, cantdeclarada, kg_cajas_reales,
                        peso_promedio_unid_kg, dotacion_real, decomiso_kg,
                        reproceso_kg, scrap_flex_kg,
                        detencion_produccion, detencion_refrigerio, detencion_mecanico,
                        detencion_electrico, detencion_calidad, detencion_programacion,
                        detencion_limpieza, detencion_abastecimiento, detencion_desarrollo,
                        detencion_alistamiento, detencion_rrhh, detencion_suministro
                    ) VALUES (
                        %(fecha)s, %(planta)s, %(centro_trabajo)s, %(codigo)s, %(turno)s,
                        %(dotacion_teorica)s, %(horas_trabajadas)s, %(cantdeclarada)s, %(kg_cajas_reales)s,
                        %(peso_promedio_unid_kg)s, %(dotacion_real)s, %(decomiso_kg)s,
                        %(reproceso_kg)s, %(scrap_flex_kg)s,
                        %(detencion_produccion)s, %(detencion_refrigerio)s, %(detencion_mecanico)s,
                        %(detencion_electrico)s, %(detencion_calidad)s, %(detencion_programacion)s,
                        %(detencion_limpieza)s, %(detencion_abastecimiento)s, %(detencion_desarrollo)s,
                        %(detencion_alistamiento)s, %(detencion_rrhh)s, %(detencion_suministro)s
                    ) RETURNING id;
                """
                cur.execute(sql_planilla, datos)
                nuevo_id = cur.fetchone()["id"]

                if filas_detalle:
                    sql_det = """
                        INSERT INTO planillas_detenciones (planilla_id, taller, descripcion, horas)
                        VALUES (%s, %s, %s, %s);
                    """
                    cur.executemany(
                        sql_det,
                        [(nuevo_id, t, desc, hs) for t, desc, hs in filas_detalle]
                    )

                conn.commit()
                return nuevo_id
        except Exception:
            conn.rollback()
            raise


def actualizar_planilla(planilla_id: int, datos: dict):
    filas_detalle = _preparar_valores_detenciones(datos)
    datos["cantdeclarada"] = float(datos.get("cantdeclarada") or 0)
    datos["id"] = planilla_id

    with obtener_conexion() as conn:
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                sql_planilla = """
                    UPDATE planillas SET
                        fecha = %(fecha)s,
                        planta = %(planta)s,
                        centro_trabajo = %(centro_trabajo)s,
                        codigo = %(codigo)s,
                        turno = %(turno)s,
                        dotacion_teorica = %(dotacion_teorica)s,
                        horas_trabajadas = %(horas_trabajadas)s,
                        cantdeclarada = %(cantdeclarada)s,
                        kg_cajas_reales = %(kg_cajas_reales)s,
                        peso_promedio_unid_kg = %(peso_promedio_unid_kg)s,
                        dotacion_real = %(dotacion_real)s,
                        decomiso_kg = %(decomiso_kg)s,
                        reproceso_kg = %(reproceso_kg)s,
                        scrap_flex_kg = %(scrap_flex_kg)s,
                        detencion_produccion = %(detencion_produccion)s,
                        detencion_refrigerio = %(detencion_refrigerio)s,
                        detencion_mecanico = %(detencion_mecanico)s,
                        detencion_electrico = %(detencion_electrico)s,
                        detencion_calidad = %(detencion_calidad)s,
                        detencion_programacion = %(detencion_programacion)s,
                        detencion_limpieza = %(detencion_limpieza)s,
                        detencion_abastecimiento = %(detencion_abastecimiento)s,
                        detencion_desarrollo = %(detencion_desarrollo)s,
                        detencion_alistamiento = %(detencion_alistamiento)s,
                        detencion_rrhh = %(detencion_rrhh)s,
                        detencion_suministro = %(detencion_suministro)s
                    WHERE id = %(id)s;
                """
                cur.execute(sql_planilla, datos)

                # Reemplazar registros en planillas_detenciones
                cur.execute("DELETE FROM planillas_detenciones WHERE planilla_id = %s;", (planilla_id,))
                if filas_detalle:
                    sql_det = """
                        INSERT INTO planillas_detenciones (planilla_id, taller, descripcion, horas)
                        VALUES (%s, %s, %s, %s);
                    """
                    cur.executemany(
                        sql_det,
                        [(planilla_id, t, desc, hs) for t, desc, hs in filas_detalle]
                    )

                conn.commit()
                return True
        except Exception:
            conn.rollback()
            raise


def obtener_planillas_consolidado(fecha_desde: str, fecha_hasta: str, planta=None):
    """
    Trae todos los registros en el rango de fechas (sin límite de 100),
    incluyendo el detalle de detenciones desde 'planillas_detenciones'
    y el campo 'estado' (SE / PT / MP) desde 'teoricos'.
    """
    with obtener_conexion() as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            condiciones = []
            params = []

            if planta:
                condiciones.append("LOWER(TRIM(p.planta)) = LOWER(TRIM(%s))")
                params.append(planta)

            where_sql = f"WHERE {' AND '.join(condiciones)}" if condiciones else ""

            sql = f"""
                SELECT
                    p.*,
                    COALESCE(
                        (
                            SELECT t.estado
                            FROM teoricos t
                            WHERE LOWER(TRIM(REGEXP_REPLACE(COALESCE(t.codigo, ''), '[,.]00$', '')))
                                  = LOWER(TRIM(REGEXP_REPLACE(COALESCE(p.codigo, ''), '[,.]00$', '')))
                              AND NULLIF(TRIM(COALESCE(t.estado, '')), '') IS NOT NULL
                            ORDER BY
                                CASE
                                    WHEN LOWER(TRIM(COALESCE(t.centro_trabajo, ''))) = LOWER(TRIM(COALESCE(p.centro_trabajo, ''))) THEN 0
                                    ELSE 1
                                END,
                                t.id DESC
                            LIMIT 1
                        ),
                        ''
                    ) AS estado,
                    COALESCE(
                        (
                            SELECT json_agg(
                                json_build_object(
                                    'taller', d.taller,
                                    'descripcion', d.descripcion,
                                    'horas', d.horas
                                ) ORDER BY d.id ASC
                            )
                            FROM planillas_detenciones d
                            WHERE d.planilla_id = p.id
                        ),
                        '[]'::json
                    ) AS detenciones
                FROM planillas p
                {where_sql}
                ORDER BY p.fecha ASC, p.id ASC;
            """
            cur.execute(sql, tuple(params))
            registros = cur.fetchall()

            # Filtrar por rango de fechas en Python para soportar tanto YYYY-MM-DD como DD/MM/YYYY
            def _norm(f):
                s = str(f or "").strip()[:10]
                if "/" in s:
                    partes = s.split("/")
                    if len(partes) == 3 and len(partes[2]) == 4:
                        return f"{partes[2]}-{partes[1].zfill(2)}-{partes[0].zfill(2)}"
                return s

            return [
                r for r in registros
                if fecha_desde <= _norm(r.get("fecha")) <= fecha_hasta
            ]

def eliminar_planilla(planilla_id: int):
    with obtener_conexion() as conn:
        try:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute("DELETE FROM planillas_detenciones WHERE planilla_id = %s;", (planilla_id,))
                cur.execute("DELETE FROM planillas WHERE id = %s;", (planilla_id,))
                conn.commit()
                return True
        except Exception:
            conn.rollback()
            raise