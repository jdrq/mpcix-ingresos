"""
descargar_rubro08_chiclayo.py
-------------------------------------------------------------------
Descarga los 5 archivos .xls de Consulta Amigable (MEF) que alimentan
historico-rubro08.html (Rubro 08: Impuestos Municipales) de la Municipalidad Provincial de
Chiclayo (140101-301212) y los guarda en xlsrubro08/.

MODO DE USO:
    python scripts/descargar_rubro08_chiclayo.py            -> descarga + push
    python scripts/descargar_rubro08_chiclayo.py --nogh     -> descarga sin push
MODO NUBE:
    python scripts/descargar_rubro08_chiclayo.py --headless --sin-pausa --nogh
Despues: python scripts/actualizar_json_rubro08_chiclayo.py  (en la nube: con --auto)

VERSION 3 (10-dic-2026): motor comun en scripts/mef_nube.py (ver ese archivo).
Cada archivo se valida con las MISMAS filas que luego lee actualizar_json_rubro08_chiclayo.py.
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

RUBRO = "IMPUESTOS MUNICIPALES"

ARCHIVOS = [
    {"nombre": "predial.xls",
     "pasos": [("Rubro", ": IMPUESTOS MUNICIPALES"),
               ("Genérica", "1: IMPUESTOS Y CONTRIBUCIONES"),
               ("Sub-Genérica", ": IMPUESTO A LA PROPIEDAD"),
               ("Detalle Sub-Genérica", "1: IMPUESTO SOBRE LA"),
               ("Específica", ": PREDIAL")],
     "boton_final_sin_fila": "Detalle Específica",
     "valida": {"rubro": RUBRO, "filas": [("inicia", "1: PREDIAL"),
                                           ("inicia", "2: PREDIAL - REGULARIZACIÓN")]}},

    {"nombre": "alcabala.xls",
     "pasos": [("Rubro", ": IMPUESTOS MUNICIPALES"),
               ("Genérica", "1: IMPUESTOS Y CONTRIBUCIONES"),
               ("Sub-Genérica", ": IMPUESTO A LA PROPIEDAD"),
               ("Detalle Sub-Genérica", "1: IMPUESTO SOBRE LA")],
     "boton_final_sin_fila": "Específica",
     "valida": {"rubro": RUBRO, "filas": [("inicia", "2: ALCABALA")]}},

    {"nombre": "patrivehicular.xls",
     "pasos": [("Rubro", ": IMPUESTOS MUNICIPALES"),
               ("Genérica", "1: IMPUESTOS Y CONTRIBUCIONES"),
               ("Sub-Genérica", ": IMPUESTO A LA PROPIEDAD"),
               ("Detalle Sub-Genérica", "2: IMPUESTO SOBRE LA")],
     "boton_final_sin_fila": "Específica",
     "valida": {"rubro": RUBRO, "filas": [("inicia", "1: AL PATRIMONIO VEHICULAR")]}},

    {"nombre": "impuestoselectivo.xls",
     "pasos": [("Rubro", ": IMPUESTOS MUNICIPALES"),
               ("Genérica", "1: IMPUESTOS Y CONTRIBUCIONES"),
               ("Sub-Genérica", "3: IMPUESTOS A LA PRODUCCION")],
     "boton_final_sin_fila": "Detalle Sub-Genérica",
     "valida": {"rubro": RUBRO, "filas": [("contiene", "IMPUESTO SELECTIVO A PRODUCTOS ESPECIFICOS")]}},

    {"nombre": "intereses.xls",
     "pasos": [("Rubro", ": IMPUESTOS MUNICIPALES"),
               ("Genérica", ": OTROS INGRESOS"),
               ("Sub-Genérica", ": RENTAS DE LA PROPIEDAD"),
               ("Detalle Sub-Genérica", ": RENTAS DE LA PROPIEDAD FINANCIERA")],
     "boton_final_sin_fila": "Específica",
     "valida": {"rubro": RUBRO, "filas": [("inicia", "1: INTERESES")]}},
]

TAREAS = [mef.tarea_rubro(CFG, c) for c in ARCHIVOS]

if __name__ == "__main__":
    mef.correr(CFG, "Rubro 08 (Impuestos Municipales)", "xlsrubro08", TAREAS,
               mensaje_commit=f"Descargar XLS Rubro 08 - {mef.ahora():%d/%m/%Y}")
