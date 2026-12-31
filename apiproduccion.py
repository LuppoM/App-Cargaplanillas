from datetime import date
from io import BytesIO
import os
from typing import Optional
import informeplanillaspdf
from fastapi import Body, FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse, FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel  # <-- AGREGAR para la validación de planillas
from fastapi.responses import StreamingResponse
import nivelestanquepdf
from nivelestanquepdf import generar_pdf_planilla_blanca
import conexion
from teoricosmodelo import TeoricosModelo
from sectoresmodelo import SectoresModelo
import planillasmodelo  # <-- AGREGAR para la capa de datos de planillas
import nivelestanquemodelo
from pydantic import BaseModel
import usuariosmodelo
from abmusuariosmodelo import abmusuariosmodelo
import cantidadentanques
import pandas as pd
import io
import controldecomisomodelo
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
import controldecomisopdf
import teoricosmodelo
import nivelestanquemodelo
# En apiproduccion.py
app = FastAPI(title="API PRODUCCIÓN")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
templates = Jinja2Templates(directory=BASE_DIR)
SECRET_KEY = os.getenv("SECRET_KEY", "palmesano-clave-secreta-produccion-2026")
COOKIE_NAME = "sesion_produccion"
SESSION_MAX_AGE = 60 * 60 * 12  # 12 horas
signer = URLSafeTimedSerializer(SECRET_KEY)


def obtener_usuario_actual(request: Request):
    """Lee y verifica la cookie firmada. Devuelve dict {id, usuario, rol} o None."""
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    try:
        return signer.loads(token, max_age=SESSION_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None

from typing import Optional, List
@app.middleware("http")
async def guardian_permisos(request: Request, call_next):
    ruta = request.url.path
    metodo = request.method.upper()

    # Dejar pasar vistas HTML, archivos estáticos y el endpoint de login
    if not ruta.startswith("/api/") or ruta == "/api/login":
        return await call_next(request)

    # 1. Identificar usuario por header X-Usuario (seguridad.js) o por cookie firmada
    nombre_usuario = request.headers.get("X-Usuario", "").strip()
    if not nombre_usuario:
        sesion_cookie = obtener_usuario_actual(request)
        if sesion_cookie:
            nombre_usuario = (sesion_cookie.get("usuario") or "").strip()

    if not nombre_usuario:
        return JSONResponse(status_code=401, content={"detail": "Sesión no identificada."})

    # 2. Consultar permisos reales en la base de datos
    user = abmusuariosmodelo.obtener_por_nombre(nombre_usuario)
    if not user or not user.get("activo"):
        return JSONResponse(status_code=403, content={"detail": "Usuario inactivo o inexistente."})

    # Admin tiene paso libre a todo
    if (user.get("rol") or "").lower() == "admin":
        return await call_next(request)

    # 3. Validar permisos CRUD según método HTTP
    reglas = {
        "GET": ("puede_leer", "No tenés permiso de consulta (GET)."),
        "POST": ("puede_crear", "No tenés permiso para crear registros (POST)."),
        "PUT": ("puede_editar", "No tenés permiso para modificar registros (PUT)."),
        "PATCH": ("puede_editar", "No tenés permiso para modificar registros (PATCH)."),
        "DELETE": ("puede_eliminar", "No tenés permiso para eliminar registros (DELETE)."),
    }

    if metodo in reglas:
        campo, msg = reglas[metodo]
        if not user.get(campo):
            return JSONResponse(status_code=403, content={"detail": msg})

    return await call_next(request)

# --- SCHEMA PLANILLAS (verificá tener cantdeclarada en tu PlanillaSchema) ---
class DetencionItemSchema(BaseModel):
    taller: str
    descripcion: Optional[str] = ""
    horas: float = 0


class PlanillaSchema(BaseModel):
    fecha: str
    planta: str
    centro_trabajo: str
    codigo: str
    turno: str
    dotacion_teorica: Optional[float] = 0
    horas_trabajadas: float
    cantdeclarada: Optional[float] = 0
    kg_cajas_reales: Optional[float] = 0
    peso_promedio_unid_kg: Optional[float] = 0
    dotacion_real: Optional[float] = 0
    decomiso_kg: Optional[float] = 0
    reproceso_kg: Optional[float] = 0
    scrap_flex_kg: Optional[float] = 0
    detencion_produccion: Optional[float] = 0
    detencion_refrigerio: Optional[float] = 0
    detencion_mecanico: Optional[float] = 0
    detencion_electrico: Optional[float] = 0
    detencion_calidad: Optional[float] = 0
    detencion_programacion: Optional[float] = 0
    detencion_limpieza: Optional[float] = 0
    detencion_abastecimiento: Optional[float] = 0
    detencion_desarrollo: Optional[float] = 0
    detencion_alistamiento: Optional[float] = 0
    detencion_rrhh: Optional[float] = 0
    detencion_suministro: Optional[float] = 0
    detenciones: Optional[List[DetencionItemSchema]] = []
class TanqueDetalleSchema(BaseModel):
    tanque: str
    codigo: Optional[str] = ""
    descripcion: Optional[str] = ""
    valor_medido: Optional[float] = None
    nro_conca: Optional[int] = None
    kg_manual: Optional[float] = None

class RelevamientoTanqueSchema(BaseModel):
    fecha_hora: Optional[str] = None
    supervisor: str
    operario: str
    detalles: List[TanqueDetalleSchema] = []
class LoginSchema(BaseModel):
    usuario: str
    clave: str
class UsuarioAbmSchema(BaseModel):
    usuario: str
    clave: Optional[str] = ""
    rol: str
    activo: bool = True
    puede_leer: bool = True
    puede_crear: bool = False
    puede_editar: bool = False
    puede_eliminar: bool = False
    modulos: Optional[str] = ""
# ==========================================
# 1. VISTAS HTML PRINCIPALES (RUTAS DIRECTAS)
# ==========================================
@app.get("/login", response_class=HTMLResponse)
def vista_login(request: Request):
    """Carga la pantalla de ingreso."""
    return templates.TemplateResponse(request, "login.html", {})

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    """Carga la pantalla principal de la aplicación."""
    return templates.TemplateResponse(request, "principal.html", {})

@app.get("/Teoricos", response_class=HTMLResponse)
def vista_teoricos(request: Request):
    return templates.TemplateResponse(request, "teoricos.html", {})

@app.get("/sectores", response_class=HTMLResponse)
def vista_sectores(request: Request):
    return templates.TemplateResponse(request, "sectores.html", {})

@app.get("/planillas", response_class=HTMLResponse)
def vista_planillas(request: Request):
    return templates.TemplateResponse(request, "planillas.html", {})

@app.get("/ntanque", response_class=HTMLResponse)
def vista_ntanque(request: Request):
    return templates.TemplateResponse(request, "nivelestanque.html", {})

@app.get("/abmusuarios", response_class=HTMLResponse)
def vista_ntanque(request: Request):
    return templates.TemplateResponse(request, "abmusuarios.html", {})

@app.get("/controldecomiso", response_class=HTMLResponse)
def vista_controldecomiso(request: Request):
    return templates.TemplateResponse(request, "controldecomiso.html", {})


# ==========================================
# 2. MÓDULO: TEÓRICOS (ENDPOINTS DE API)
# ==========================================

@app.get("/api/teoricos")
def obtener_teoricos():
    """Obtiene la lista de teóricos."""
    try:
        datos = TeoricosModelo.obtener_todos()
        return {"status": "ok", "datos": datos}
    except Exception as e:
        print(f"[ERROR GET] /api/teoricos: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/teoricos/{id_teorico}")
def obtener_teorico_por_id(id_teorico: int):
    """Obtiene un único teórico por su ID."""
    try:
        teorico = TeoricosModelo.obtener_por_id(id_teorico)
        if not teorico:
            raise HTTPException(status_code=404, detail="Teórico no encontrado")
        return {"status": "ok", "datos": teorico}
    except HTTPException:
        raise
    except Exception as e:
        print(f"[ERROR GET] /api/teoricos/{id_teorico}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==========================================
# 2. POST - Crear un nuevo recurso
# ==========================================
@app.post("/api/teoricos")
def crear_teorico(datos: dict = Body(...)):
    """Crea un nuevo registro teórico."""
    try:
        exito = TeoricosModelo.insertar(datos)
        if exito:
            return {"status": "ok", "message": "Teórico creado correctamente."}
        raise HTTPException(status_code=400, detail="No se pudo crear el registro.")
    except Exception as e:
        print(f"[ERROR POST] /api/teoricos: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==========================================
# 3. PUT - Actualizar un recurso existente
# ==========================================
@app.put("/api/teoricos/{id_teorico}")
def actualizar_teorico(id_teorico: int, datos: dict = Body(...)):
    """Actualiza completamente un teórico por su ID."""
    try:
        exito = TeoricosModelo.actualizar(id_teorico, datos)
        if exito:
            return {"status": "ok", "message": "Teórico actualizado correctamente."}
        raise HTTPException(status_code=400, detail="No se pudo actualizar el registro.")
    except Exception as e:
        print(f"[ERROR PUT] /api/teoricos/{id_teorico}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==========================================
# 4. DELETE - Eliminar un recurso
# ==========================================
@app.delete("/api/teoricos/{id_teorico}")
def eliminar_teorico(id_teorico: int):
    """Elimina un teórico por su ID."""
    try:
        exito = TeoricosModelo.eliminar(id_teorico)
        if exito:
            return {"status": "ok", "message": "Teórico eliminado correctamente."}
        raise HTTPException(status_code=400, detail="No se pudo eliminar el registro.")
    except Exception as e:
        print(f"[ERROR DELETE] /api/teoricos/{id_teorico}: {e}")
        raise HTTPException(status_code=500, detail=str(e))



# ==========================================
# 3. MÓDULO: SECTORES (ENDPOINTS DE API)
# ==========================================

@app.get("/api/sectores")
def obtener_sectores():
    """Obtiene la lista completa de sectores."""
    try:
        datos = SectoresModelo.obtener_todos()
        return {"status": "ok", "datos": datos}
    except Exception as e:
        print(f"[ERROR GET] /api/sectores: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/sectores/{id_sector}")
def obtener_sector_por_id(id_sector: int):
    """Obtiene un único sector por su ID."""
    try:
        sector = SectoresModelo.obtener_por_id(id_sector)
        if not sector:
            raise HTTPException(status_code=404, detail="Sector no encontrado")
        return {"status": "ok", "datos": sector}
    except HTTPException:
        raise
    except Exception as e:
        print(f"[ERROR GET] /api/sectores/{id_sector}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/sectores")
def crear_sector(datos: dict = Body(...)):
    """Crea un nuevo registro de sector."""
    try:
        exito = SectoresModelo.insertar(datos)
        if exito:
            return {"status": "ok", "message": "Sector creado correctamente."}
        raise HTTPException(status_code=400, detail="No se pudo crear el registro.")
    except Exception as e:
        print(f"[ERROR POST] /api/sectores: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.put("/api/sectores/{id_sector}")
def actualizar_sector(id_sector: int, datos: dict = Body(...)):
    """Actualiza completamente un sector por su ID."""
    try:
        exito = SectoresModelo.actualizar(id_sector, datos)
        if exito:
            return {"status": "ok", "message": "Sector actualizado correctamente."}
        raise HTTPException(status_code=400, detail="No se pudo actualizar el registro.")
    except Exception as e:
        print(f"[ERROR PUT] /api/sectores/{id_sector}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/sectores/{id_sector}")
def eliminar_sector(id_sector: int):
    """Elimina un sector por su ID."""
    try:
        exito = SectoresModelo.eliminar(id_sector)
        if exito:
            return {"status": "ok", "message": "Sector eliminado correctamente."}
        raise HTTPException(status_code=400, detail="No se pudo eliminar el registro.")
    except Exception as e:
        print(f"[ERROR DELETE] /api/sectores/{id_sector}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
# ==========================================
# 4. MÓDULO: PLANILLAS 
# ==========================================

# --- ENDPOINTS PLANILLAS ---

def _normalizar_fecha_iso(valor) -> str:
    if not valor:
        return ""
    s = str(valor).strip()[:10]
    if "/" in s:
        partes = s.split("/")
        if len(partes) == 3 and len(partes[2]) == 4:
            return f"{partes[2]}-{partes[1].zfill(2)}-{partes[0].zfill(2)}"
    return s


@app.get("/api/planillas")
def listar_planillas(
    planta: Optional[str] = None,
    limit: int = 100,
    offset: int = 0,
    buscar: Optional[str] = None,
    fecha: Optional[str] = None,
):
    try:
        registros = planillasmodelo.obtener_planillas(
            planta=planta,
            limit=limit,
            offset=offset,
            buscar=buscar,
            fecha=fecha,
        )
        return {"ok": True, "datos": registros}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al consultar planillas: {str(e)}")


@app.get("/api/planillas/consolidado-excel")
def generar_consolidado_excel_planillas(
    fecha_desde: str,
    fecha_hasta: str,
    planta: Optional[str] = None,
):
    try:
        f_desde = _normalizar_fecha_iso(fecha_desde)
        f_hasta = _normalizar_fecha_iso(fecha_hasta)

        # Traer registros de AMBAS plantas (o filtrar si se pasa 'planta')
        filtrados = planillasmodelo.obtener_planillas_consolidado(
            fecha_desde=f_desde,
            fecha_hasta=f_hasta,
            planta=planta if planta and planta.lower().strip() in ("chocolate", "golosinas") else None
        )

        if not filtrados:
            raise HTTPException(
                status_code=404,
                detail=f"No hay registros de planillas entre {f_desde} y {f_hasta}."
            )

        mapa_taller_a_numero = {
            "mecanico": 1, "mecánico": 1,
            "electrico": 2, "eléctrico": 2,
            "produccion": 3, "producción": 3, "refrigerio": 3,
            "programacion": 4, "programación": 4,
            "calidad": 5,
            "limpieza": 6,
            "abastecimiento": 7,
            "desarrollo": 8,
            "suministro": 9,
            "alistamiento": 10,
            "rrhh": 11, "rr hh": 11,
        }

        filas_registros = []
        filas_detenciones = []

        for r in filtrados:
            # --- HOJA 1: Registros ---
            filas_registros.append({
                "N° Registro": r.get("id"),
                "Centro de Trabajo": r.get("centro_trabajo", ""),
                "CODIGO": r.get("codigo", ""),
                "Estado": r.get("estado", ""),
                "Dot Teórica": r.get("dotacion_teorica", 0),
                "Horas Trabajadas": r.get("horas_trabajadas", 0),
                "Cantidad Declarada": r.get("cantdeclarada", 0),
                "Kg/cajas Reales": r.get("kg_cajas_reales", 0),
                "Decomiso (kg)": r.get("decomiso_kg", 0),
                "Reproceso (kg)": r.get("reproceso_kg", 0),
                "Scrap Flex (kg)": r.get("scrap_flex_kg", 0),
                "Peso Promedio Unid(kg)": r.get("peso_promedio_unid_kg", 0),
                "Producción": r.get("detencion_produccion", 0),
                "Refrigerio": r.get("detencion_refrigerio", 0),
                "Mecánico": r.get("detencion_mecanico", 0),
                "Eléctrico": r.get("detencion_electrico", 0),
                "Calidad": r.get("detencion_calidad", 0),
                "Programación": r.get("detencion_programacion", 0),
                "Limpieza": r.get("detencion_limpieza", 0),
                "Abastecimiento": r.get("detencion_abastecimiento", 0),
                "Desarrollo": r.get("detencion_desarrollo", 0),
                "Alistamiento": r.get("detencion_alistamiento", 0),
                "RR HH": r.get("detencion_rrhh", 0),
                "Suministro": r.get("detencion_suministro", 0),
                "DotaciónReal": r.get("dotacion_real", 0),
                "Turno": r.get("turno", ""),
                "fecha": r.get("fecha", ""),
                "Planta": r.get("planta", ""),
                
            })

            # --- HOJA 2: Detenciones ---
            detenciones = r.get("detenciones") or []
            if isinstance(detenciones, list):
                for d in detenciones:
                    taller_raw = str(d.get("taller", "")).strip()
                    taller_num = mapa_taller_a_numero.get(taller_raw.lower(), taller_raw)
                    filas_detenciones.append({
                        "N° de registro": r.get("id"),
                        "Centro de trabajo": r.get("centro_trabajo", ""),
                        "taller": taller_num,
                        "Descripción detención": d.get("descripcion", ""),
                    })

        df_registros = pd.DataFrame(filas_registros)
        df_detenciones = pd.DataFrame(
            filas_detenciones,
            columns=["N° de registro", "Centro de trabajo", "taller", "Descripción detención"]
        )

        # Quitar zona horaria (timezone) de cualquier columna datetime
        for df in (df_registros, df_detenciones):
            for col in df.select_dtypes(include=["datetimetz"]).columns:
                df[col] = df[col].dt.tz_localize(None)

        excel_buffer = io.BytesIO()
        with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
            df_registros.to_excel(writer, index=False, sheet_name="Registros")
            df_detenciones.to_excel(writer, index=False, sheet_name="Detenciones")

        excel_buffer.seek(0)
        nombre_archivo = f"Consolidado_Planillas_{f_desde}_a_{f_hasta}.xlsx"

        return StreamingResponse(
            excel_buffer,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="{nombre_archivo}"'
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Error al generar consolidado Excel: {str(e)}"
        )


@app.get("/api/planillas/pdf")
def generar_pdf_planillas(
    fecha_desde: str,
    fecha_hasta: str,
    planta: Optional[str] = None,
    tipo_informe: Optional[str] = "auto",
):
    try:
        f_desde = _normalizar_fecha_iso(fecha_desde)
        f_hasta = _normalizar_fecha_iso(fecha_hasta)

        # Traer registros de AMBAS plantas (Chocolate y Golosinas), con sus detenciones y observaciones
        filtrados = planillasmodelo.obtener_planillas_consolidado(
            fecha_desde=f_desde,
            fecha_hasta=f_hasta,
            planta=planta if planta and planta.lower().strip() in ("chocolate", "golosinas") else None,
        )

        res_teoricos = []
        if "obtener_teoricos" in globals() and callable(globals()["obtener_teoricos"]):
            res_teoricos = globals()["obtener_teoricos"]()
        elif "teoricosmodelo" in globals() and hasattr(teoricosmodelo, "obtener_teoricos"):
            res_teoricos = teoricosmodelo.obtener_teoricos()
        elif "planillasmodelo" in globals() and hasattr(planillasmodelo, "obtener_teoricos"):
            res_teoricos = planillasmodelo.obtener_teoricos()

        teoricos = res_teoricos.get("datos", []) if isinstance(res_teoricos, dict) else (res_teoricos or [])

        tipo_resuelto = informeplanillaspdf._resolver_tipo_informe(f_desde, f_hasta, tipo_informe)

        pdf_buffer = informeplanillaspdf.generar_pdf_informe_planillas(
            registros=filtrados,
            fecha_desde=f_desde,
            fecha_hasta=f_hasta,
            planta=planta or "Ambas",
            teoricos=teoricos,
            tipo_informe=tipo_resuelto,
        )
        etiqueta_arch = tipo_resuelto.capitalize()
        rango_arch = f_desde if f_desde == f_hasta else f"{f_desde}_a_{f_hasta}"
        nombre_archivo = f"Informe_Planillas_{etiqueta_arch}_{rango_arch}.pdf"

        return StreamingResponse(
            pdf_buffer,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{nombre_archivo}"'
            },
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al generar informe de planillas: {str(e)}")


@app.get("/api/planillas/{planilla_id}")
def obtener_planilla(planilla_id: int):
    registro = planillasmodelo.obtener_planilla_por_id(planilla_id)
    if not registro:
        raise HTTPException(status_code=404, detail="Registro de planilla no encontrado")
    return {"ok": True, "datos": registro}


@app.post("/api/planillas")
def crear_planilla(payload: PlanillaSchema):
    try:
        datos_dict = payload.model_dump() if hasattr(payload, "model_dump") else payload.dict()
        datos_dict["cantdeclarada"] = float(datos_dict.get("cantdeclarada") or 0)
        nuevo_id = planillasmodelo.insertar_planilla(datos_dict)
        return {"ok": True, "id": nuevo_id, "mensaje": "Planilla registrada correctamente"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al guardar la planilla: {str(e)}")


@app.put("/api/planillas/{planilla_id}")
def modificar_planilla(planilla_id: int, payload: PlanillaSchema):
    registro = planillasmodelo.obtener_planilla_por_id(planilla_id)
    if not registro:
        raise HTTPException(status_code=404, detail="El registro a actualizar no existe")

    try:
        datos_dict = payload.model_dump() if hasattr(payload, "model_dump") else payload.dict()
        datos_dict["cantdeclarada"] = float(datos_dict.get("cantdeclarada") or 0)
        planillasmodelo.actualizar_planilla(planilla_id, datos_dict)
        return {"ok": True, "mensaje": "Planilla actualizada correctamente"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al actualizar la planilla: {str(e)}")


@app.delete("/api/planillas/{planilla_id}")
def borrar_planilla(planilla_id: int):
    registro = planillasmodelo.obtener_planilla_por_id(planilla_id)
    if not registro:
        raise HTTPException(status_code=404, detail="El registro a eliminar no existe")

    try:
        planillasmodelo.eliminar_planilla(planilla_id)
        return {"ok": True, "mensaje": "Planilla eliminada correctamente"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al borrar la planilla: {str(e)}")
   # --- ENDPOINTS NIVELES TANQUE ---


# --- ENDPOINTS NIVELES TANQUE ---
# Las rutas fijas (codigos, ultimo, pdf/blanco, pdf/cantidad) van antes que las de parametro ({relevamiento_id})

@app.get("/api/ntanque")
def listar_relevamientos_tanques():
    try:
        registros = nivelestanquemodelo.obtener_relevamientos()
        return {"ok": True, "datos": registros}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al consultar relevamientos: {str(e)}")


@app.get("/api/ntanque/codigos")
def listar_codigos_tanques():
    try:
        datos = nivelestanquemodelo.obtener_codigos_tanques()
        return {"ok": True, "datos": datos}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al consultar códigos: {str(e)}")


@app.get("/api/ntanque/ultimo")
def api_obtener_ultimo_relevamiento():
    try:
        data = nivelestanquemodelo.obtener_ultimo_relevamiento()
        return {"status": "ok", "data": data}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/ntanque/pdf/blanco")
def imprimir_planilla_tanques_blanca():
    pdf_buffer = generar_pdf_planilla_blanca()
    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": 'inline; filename="Planilla_Tanques_Blanco.pdf"'},
    )


@app.get("/api/ntanque/pdf/cantidad/{id_relevamiento}")
def pdf_cantidad_tanques(id_relevamiento: int):
    try:
        relevamiento = nivelestanquemodelo.obtener_relevamiento_por_id(id_relevamiento)
        if not relevamiento:
            raise HTTPException(status_code=404, detail="Relevamiento no encontrado")

        pdf_buffer = nivelestanquepdf.generar_pdf_cantidad_tanques(relevamiento)
        return StreamingResponse(
            pdf_buffer,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'inline; filename="cantidad_tanques_{id_relevamiento}.pdf"'
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al generar PDF: {str(e)}")


@app.get("/api/ntanque/{relevamiento_id}")
def obtener_relevamiento_tanque(relevamiento_id: int):
    registro = nivelestanquemodelo.obtener_relevamiento_por_id(relevamiento_id)
    if not registro:
        raise HTTPException(status_code=404, detail="Relevamiento de tanques no encontrado")
    return {"ok": True, "datos": registro}


@app.get("/api/ntanque/{relevamiento_id}/pdf")
def imprimir_relevamiento_tanques(relevamiento_id: int):
    reg = nivelestanquemodelo.obtener_relevamiento_por_id(relevamiento_id)
    if not reg:
        raise HTTPException(status_code=404, detail="Relevamiento no encontrado")

    pdf_buffer = nivelestanquepdf.generar_pdf_relevamiento(reg)
    filename = f"Planilla_Tanques_{relevamiento_id}.pdf"
    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{filename}"'},
    )


@app.post("/api/ntanque")
def crear_relevamiento_tanque(payload: RelevamientoTanqueSchema):
    try:
        datos_dict = payload.model_dump() if hasattr(payload, 'model_dump') else payload.dict()
        nuevo_id = nivelestanquemodelo.insertar_relevamiento(datos_dict)
        return {"ok": True, "id": nuevo_id, "mensaje": "Relevamiento registrado correctamente"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al guardar el relevamiento: {str(e)}")


@app.put("/api/ntanque/{relevamiento_id}")
def modificar_relevamiento_tanque(relevamiento_id: int, payload: RelevamientoTanqueSchema):
    registro = nivelestanquemodelo.obtener_relevamiento_por_id(relevamiento_id)
    if not registro:
        raise HTTPException(status_code=404, detail="El relevamiento a actualizar no existe")

    try:
        datos_dict = payload.model_dump() if hasattr(payload, 'model_dump') else payload.dict()
        nivelestanquemodelo.actualizar_relevamiento(relevamiento_id, datos_dict)
        return {"ok": True, "mensaje": "Relevamiento actualizado correctamente"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al actualizar el relevamiento: {str(e)}")


@app.delete("/api/ntanque/{id_relevamiento}")
def borrar_relevamiento_tanque(id_relevamiento: int):
    registro = nivelestanquemodelo.obtener_relevamiento_por_id(id_relevamiento)
    if not registro:
        raise HTTPException(status_code=404, detail="El relevamiento a eliminar no existe")

    try:
        nivelestanquemodelo.eliminar_relevamiento(id_relevamiento)
        return {"ok": True, "mensaje": "Relevamiento eliminado correctamente"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al borrar el relevamiento: {str(e)}")



# --- ENDPOINTS USUARIOS ---



@app.get("/api/usuarios")
def listar_usuarios():
    try:
        datos = abmusuariosmodelo.obtener_todos()
        return {"ok": True, "datos": datos}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al consultar usuarios: {str(e)}")


@app.post("/api/usuarios")
def crear_usuario(payload: UsuarioAbmSchema):
    try:
        nuevo_id = abmusuariosmodelo.insertar(payload.model_dump())
        return {"ok": True, "id": nuevo_id, "message": "Usuario creado correctamente."}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al crear usuario: {str(e)}")


@app.put("/api/usuarios/{id_usuario}")
def actualizar_usuario(id_usuario: int, payload: UsuarioAbmSchema):
    try:
        actualizado = abmusuariosmodelo.actualizar(id_usuario, payload.model_dump())
        if not actualizado:
            raise HTTPException(status_code=404, detail="Usuario no encontrado.")
        return {"ok": True, "message": "Usuario actualizado correctamente."}
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al actualizar usuario: {str(e)}")


@app.delete("/api/usuarios/{id_usuario}")
def eliminar_usuario(id_usuario: int):
    try:
        eliminado = abmusuariosmodelo.eliminar(id_usuario)
        if not eliminado:
            raise HTTPException(status_code=404, detail="Usuario no encontrado.")
        return {"ok": True, "message": "Usuario eliminado correctamente."}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al eliminar usuario: {str(e)}")
    
    # --- ENDPOINTS LOGIN ---
@app.post("/api/login")
def login(payload: LoginSchema):
    try:
        user = usuariosmodelo.validar_usuario(payload.usuario, payload.clave)
        if not user:
            raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos.")

        return {
            "ok": True,
            "id": user["id"],
            "usuario": user["usuario"],
            "rol": user["rol"],
            "puede_leer": user["puede_leer"],
            "puede_crear": user["puede_crear"],
            "puede_editar": user["puede_editar"],
            "puede_eliminar": user["puede_eliminar"],
            "modulos": user.get("modulos", ""),
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error en login: {str(e)}")
    
    # --- ENDPOINTS CONTROL DECOMISO ---


@app.get("/api/decomisos/sectores")
def api_decomisos_sectores():
    return {"sectores": controldecomisomodelo.obtener_sectores_chocolate()}


@app.get("/api/decomisos/opciones")
def api_decomisos_opciones():
    return controldecomisomodelo.obtener_opciones_formulario()


@app.get("/api/decomisos/resumen")
def api_decomisos_resumen(
    fecha_desde: Optional[str] = None,
    fecha_hasta: Optional[str] = None,
    anio: Optional[int] = None,
    n_semana: Optional[int] = None,
):
    return controldecomisomodelo.obtener_resumen_semanal(
        anio=anio,
        n_semana=n_semana,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )


@app.get("/api/decomisos")
def api_listar_decomisos(
    fecha_desde: Optional[str] = None,
    fecha_hasta: Optional[str] = None,
    anio: Optional[int] = None,
    n_semana: Optional[int] = None,
    sector: Optional[str] = None,
):
    return controldecomisomodelo.listar_decomisos(
        anio=anio,
        n_semana=n_semana,
        sector=sector,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )


@app.post("/api/decomisos")
def api_crear_decomiso(datos: dict = Body(...)):
    try:
        return controldecomisomodelo.registrar_decomiso(datos)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.put("/api/decomisos/{id_decomiso}")
def api_editar_decomiso(id_decomiso: int, datos: dict = Body(...)):
    try:
        ok = controldecomisomodelo.actualizar_decomiso(id_decomiso, datos)
        if not ok:
            raise HTTPException(status_code=404, detail="Registro no encontrado")
        return {"ok": True}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/api/decomisos/{id_decomiso}")
def api_eliminar_decomiso(id_decomiso: int):
    ok = controldecomisomodelo.eliminar_decomiso(id_decomiso)
    if not ok:
        raise HTTPException(status_code=404, detail="Registro no encontrado")
    return {"ok": True}


@app.get("/api/decomisos/pdf")
def api_decomisos_pdf(
    fecha_desde: Optional[str] = None,
    fecha_hasta: Optional[str] = None,
    anio: Optional[int] = None,
    n_semana: Optional[int] = None,
    sector: Optional[str] = None,
):
    resumen = controldecomisomodelo.obtener_resumen_semanal(
        anio=anio,
        n_semana=n_semana,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
    )
    registros = controldecomisomodelo.listar_decomisos(
        anio=anio,
        n_semana=n_semana,
        sector=sector,
        fecha_desde=fecha_desde,
        fecha_hasta=fecha_hasta,
        limite=1000,
    )
    pdf_buffer = controldecomisopdf.generar_pdf_informe_decomisos(
        resumen=resumen,
        registros=registros,
    )
    if fecha_desde and fecha_hasta:
        nombre_archivo = f"Informe_Decomisos_Chocolate_{fecha_desde}_al_{fecha_hasta}.pdf"
    else:
        nombre_archivo = f"Informe_Decomisos_Chocolate_{anio}_Semana_{n_semana}.pdf"

    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{nombre_archivo}"'
        },
    )