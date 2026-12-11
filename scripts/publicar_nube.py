"""
publicar_nube.py
-------------------------------------------------------------------
ULTIMO paso del workflow de GitHub Actions: sube de una sola vez (un solo commit) todo lo que
los pasos anteriores dejaron actualizado. Los pasos de descarga corren con --nogh; si alguno
fallo, sus archivos NO se tocaron (todo o nada por grupo), asi que aqui solo viaja lo bueno.

    python scripts/publicar_nube.py

Codigo de salida: 0 = publicado o sin cambios | 1 = Git fallo.
"""
import sys
import mef_nube as mef

RUTAS = [
    "xls",
    "xlsrubro08",
    "xlsrubro09",
    "data/historico_conceptos_rubro08.json",
    "data/historico_conceptos_rubro09.json",
]

if __name__ == "__main__":
    mensaje = f"data: actualizacion diaria ingresos {mef.ahora():%d/%m/%Y}"
    sys.exit(0 if mef.git_publicar(RUTAS, mensaje) else 1)
