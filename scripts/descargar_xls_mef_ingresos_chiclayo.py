"""
descargar_xls_mef_ingresos_chiclayo.py
-------------------------------------------------------------------
Descarga los 4 archivos .xls de Consulta Amigable de INGRESOS (MEF) para la
Municipalidad Provincial de Chiclayo (140101-301212) y los guarda en xls/.

  fuente.xls    -> Ejecucion por Fuente de Financiamiento
  rubro.xls     -> Ejecucion por Rubro de Ingreso
  generica.xls  -> Ejecucion por Generica de Ingreso
  ranking.xls   -> Todas las municipalidades del Dpto. Lambayeque
                  (incluye a Chiclayo: el portal no permite filtrar solo por provincia)

MODO DE USO (desde cualquier carpeta):
    python scripts/descargar_xls_mef_ingresos_chiclayo.py            -> descarga + push (como siempre)
    python scripts/descargar_xls_mef_ingresos_chiclayo.py --nogh     -> descarga sin push
    python scripts/descargar_xls_mef_ingresos_chiclayo.py --push     -> solo push de xls/
MODO NUBE (GitHub Actions):
    python scripts/descargar_xls_mef_ingresos_chiclayo.py --headless --sin-pausa --nogh

VERSION 3 (10-dic-2026): el motor (clics con reintento, espera real del portal, validacion
del contenido, descarga a carpeta temporal "todo o nada", rondas de reintento, Git de nube)
vive ahora en scripts/mef_nube.py, igual que en los repos de egresos. Este archivo solo
declara QUE se descarga.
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

TAREAS = [
    mef.tarea_pivote(CFG, "fuente.xls",   "Fuente",   "fuente"),
    mef.tarea_pivote(CFG, "rubro.xls",    "Rubro",    "rubro"),
    mef.tarea_pivote(CFG, "generica.xls", "Genérica", "generica"),
    mef.tarea_ranking(CFG),
]

if __name__ == "__main__":
    mef.correr(CFG, "Consulta Amigable de INGRESOS", "xls", TAREAS,
               mensaje_commit=f"Actualizacion {mef.ahora():%d/%m/%Y}", respaldo=True)
