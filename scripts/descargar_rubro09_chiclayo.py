"""
descargar_rubro09_chiclayo.py
-------------------------------------------------------------------
Descarga los 4 archivos .xls de Consulta Amigable (MEF) que alimentan
historico-rubro09.html (Rubro 09: Recursos Directamente Recaudados) de la Municipalidad
Provincial de Chiclayo (140101-301212) y los guarda en xlsrubro09/.

Conceptos cubiertos (9, definidos por el jefe):
  ventadebienes.xls          -> Venta de Bienes (1)
  derechosadmi.xls           -> Registros y Licencias, Derechos Admin. de Salud, de Vivienda y
                                Construccion, de Transportes y Comunicaciones, de Industria y
                                Comercio, Otros Derechos Admin. (6)
  prestaciondeservicios.xls  -> Otros Ingresos por Prestacion de Servicios (1)
  reglamentodetransito.xls   -> Infracciones Reglamento de Transito (1)

MODO DE USO:
    python scripts/descargar_rubro09_chiclayo.py            -> descarga + push
    python scripts/descargar_rubro09_chiclayo.py --nogh     -> descarga sin push
MODO NUBE:
    python scripts/descargar_rubro09_chiclayo.py --headless --sin-pausa --nogh
Despues: python scripts/actualizar_json_rubro09_chiclayo.py  (en la nube: con --auto)

VERSION 3 (10-dic-2026): motor comun en scripts/mef_nube.py (ver ese archivo).
Cada archivo se valida con las MISMAS filas que luego lee actualizar_json_rubro09_chiclayo.py.
"""
import mef_nube as mef

ANIO = "2026"   # FIJO a proposito: se cambia a mano en enero, junto con el dashboard

CFG = mef.crear_config(
    anio=ANIO, codigo="140101-301212", siglas="Municipalidad Provincial de Chiclayo",
    pasos_muni=[
        ("Nivel de Gobierno", "M: GOBIERNOS LOCALES"),
        ("Gob.Loc./Mancom.",  "M: MUNICIPALIDADES"),
        ("Departamento",      ": LAMBAYEQUE"),
        ("Municipalidad",     "140101-301212: MUNICIPALIDAD"),
    ])

RUBRO = "RECURSOS DIRECTAMENTE RECAUDADOS"

ARCHIVOS = [
    {"nombre": "ventadebienes.xls",
     "pasos": [("Rubro", "09: RECURSOS DIRECTAMENTE"),
               ("Genérica", "3: VENTA DE BIENES Y")],
     "boton_final_sin_fila": "Sub-Genérica",
     "valida": {"rubro": RUBRO, "filas": [("inicia", "1: VENTA DE BIENES")]}},

    {"nombre": "derechosadmi.xls",
     "pasos": [("Rubro", "09: RECURSOS DIRECTAMENTE"),
               ("Genérica", "3: VENTA DE BIENES Y"),
               ("Sub-Genérica", "2: DERECHOS Y TASAS")],
     "boton_final_sin_fila": "Detalle Sub-Genérica",
     "valida": {"rubro": RUBRO, "filas": [
         ("inicia", "1: DERECHOS ADMINISTRATIVOS GENERALES"),
         ("inicia", "4: DERECHOS ADMINISTRATIVOS DE SALUD"),
         ("inicia", "5: DERECHOS ADMINISTRATIVOS DE VIVIENDA"),
         ("inicia", "8: DERECHOS ADMINISTRATIVOS DE TRANSPORTES"),
         ("inicia", "9: DERECHOS ADMINISTRATIVOS DE INDUSTRIA"),
         ("inicia", "10: OTROS DERECHOS ADMINISTRATIVOS")]}},

    {"nombre": "prestaciondeservicios.xls",
     "pasos": [("Rubro", "09: RECURSOS DIRECTAMENTE"),
               ("Genérica", "3: VENTA DE BIENES Y"),
               ("Sub-Genérica", "3: VENTA DE SERVICIOS")],
     "boton_final_sin_fila": "Detalle Sub-Genérica",
     "valida": {"rubro": RUBRO, "filas": [("inicia", "9: OTROS INGRESOS POR PRESTACION")]}},

    {"nombre": "reglamentodetransito.xls",
     "pasos": [("Rubro", "09: RECURSOS DIRECTAMENTE"),
               ("Genérica", ": OTROS INGRESOS"),
               ("Sub-Genérica", "2: MULTAS Y SANCIONES NO"),
               ("Detalle Sub-Genérica", "1: MULTAS Y SANCIONES NO"),
               ("Específica", ": DE TRANSPORTE")],
     "boton_final_sin_fila": "Detalle Específica",
     "valida": {"rubro": RUBRO, "filas": [("inicia", "1: INFRACCIONES DE REGLAMENTO DE TRANSITO")]}},
]

TAREAS = [mef.tarea_rubro(CFG, c) for c in ARCHIVOS]

if __name__ == "__main__":
    mef.correr(CFG, "Rubro 09 (Recursos Directamente Recaudados)", "xlsrubro09", TAREAS,
               mensaje_commit=f"Descargar XLS Rubro 09 - {mef.ahora():%d/%m/%Y}")
