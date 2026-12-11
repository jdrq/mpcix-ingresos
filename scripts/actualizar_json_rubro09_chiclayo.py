"""
actualizar_json_rubro09_chiclayo.py
-------------------------------
Lee los 4 archivos .xls descargados por
    scripts/descargar_rubro09_chiclayo.py
y actualiza automáticamente el corte "hasta la fecha" (2026) en
    data/historico_conceptos_rubro09.json

No usa pandas ni lxml -- parseo con regex sobre el HTML disfrazado de
XLS, mismo patrón que el resto del proyecto.

MODO AUTOMATICO (nube, sin preguntas): agregar --auto (y --nogh para no tocar Git;
  la nube publica en el ultimo paso). Todo o nada: si falta un archivo/fila o un valor cae >50%,
  el JSON NO se toca y el script termina con codigo 1.

MODO DE USO (desde la raíz del repo orad-ingresos-chiclayo):
    python scripts/actualizar_json_rubro09_chiclayo.py

Qué hace:
  1. Abre cada .xls en xlsrubro09/
  2. Busca la fila exacta que corresponde a cada concepto (reglas abajo)
  3. Muestra en pantalla el valor VIEJO vs NUEVO de cada concepto
  4. Pide confirmación antes de escribir el JSON
  5. Actualiza 'anual' Y el campo de corte (CAMPO_CORTE) del año 2026 con el mismo valor

CAMPO DE CORTE: el nombre del campo indica el mes del corte histórico
(eneago -> Ene-Ago, enesep -> Ene-Sep, eneoct -> Ene-Oct). Pasó de 'enesep' a
'eneoct' el 01-oct-2026. El próximo mes se cambia SOLO la constante CAMPO_CORTE
(y se renombra el mismo campo en el JSON).

Reglas de extracción (confirmadas contra los .xls de muestra reales
enviados por Juan el 24-ago-2026):
  ventadebienes.xls          -> fila "1: VENTA DE BIENES"                      -> Venta de Bienes
  derechosadmi.xls           -> fila "1: DERECHOS ADMINISTRATIVOS GENERALES"   -> Registros y Licencias
  derechosadmi.xls           -> fila "4: DERECHOS ADMINISTRATIVOS DE SALUD"    -> Derechos Admin. de Salud
  derechosadmi.xls           -> fila "5: DERECHOS ADMINISTRATIVOS DE VIVIENDA" -> Derechos Admin. de Vivienda y Construcción
  derechosadmi.xls           -> fila "8: DERECHOS ADMINISTRATIVOS DE TRANSPORTES" -> Derechos Admin. de Transportes y Comunicaciones
  derechosadmi.xls           -> fila "9: DERECHOS ADMINISTRATIVOS DE INDUSTRIA"   -> Derechos Admin. de Industria y Comercio
  derechosadmi.xls           -> fila "10: OTROS DERECHOS ADMINISTRATIVOS"       -> Otros Derechos Administrativos
  prestaciondeservicios.xls  -> fila "9: OTROS INGRESOS POR PRESTACION"        -> Otros Ingresos por Prestación de Servicios
                                 (OJO: el archivo trae 5 filas -- transporte,
                                 educación, salud, alquileres y esta -- se
                                 ignoran las otras 4, no forman parte de los
                                 9 conceptos del jefe)
  reglamentodetransito.xls   -> fila "1: INFRACCIONES DE REGLAMENTO DE TRANSITO"
                                 (OJO: se ignora la fila "2: ... DE TRANSPORTES",
                                 es un concepto distinto que no pidió el jefe)
"""

import re
import json
from pathlib import Path
import sys
import mef_nube as mef
import subprocess
from datetime import datetime

CARPETA_RUBRO09 = Path("xlsrubro09")
# Campo del JSON que guarda el corte "Ene-<mes>". ÚNICO lugar a cambiar cada mes.
CAMPO_CORTE = "enedic"

JSON_PATH       = Path("data") / "historico_conceptos_rubro09.json"


def leer_filas(archivo):
    """Extrae todas las filas <tr> del XLS (HTML disfrazado) como listas de celdas."""
    with open(archivo, encoding="latin-1") as f:
        html = f.read()
    filas_html = re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S)
    filas = []
    for fh in filas_html:
        celdas = re.findall(r"<td[^>]*>(.*?)</td>", fh, re.S)
        celdas = [re.sub(r"<.*?>", "", c).strip() for c in celdas]
        if celdas:
            filas.append(celdas)
    return filas


def num(texto):
    """Convierte '2,034,212' -> 2034212"""
    try:
        return round(float(texto.replace(",", "").strip()))
    except (ValueError, AttributeError):
        return None


def buscar_fila(filas, patron_exacto=None, contiene=None):
    """
    Busca una fila cuya primera celda coincida.
    patron_exacto: la celda debe EMPEZAR con este texto.
    contiene: la celda debe CONTENER este texto en cualquier parte.
    Devuelve el valor de la 4ta columna (Recaudado) o None si no la encuentra.
    """
    for fila in filas:
        if len(fila) < 4:
            continue
        c0 = fila[0].upper()
        if patron_exacto and c0.startswith(patron_exacto.upper()):
            return num(fila[3])
        if contiene and contiene.upper() in c0:
            return num(fila[3])
    return None


# Reglas: (archivo, [(concepto_json, patron_exacto, contiene)])
REGLAS = [
    ("ventadebienes.xls", [
        ("VENTA_DE_BIENES", "1: VENTA DE BIENES", None),
    ]),
    ("derechosadmi.xls", [
        ("REGISTROS_Y_LICENCIAS", "1: DERECHOS ADMINISTRATIVOS GENERALES", None),
        ("DERECHOS_SALUD", "4: DERECHOS ADMINISTRATIVOS DE SALUD", None),
        ("DERECHOS_VIVIENDA_CONSTRUCCION", "5: DERECHOS ADMINISTRATIVOS DE VIVIENDA", None),
        ("DERECHOS_TRANSPORTES_COMUNICACIONES", "8: DERECHOS ADMINISTRATIVOS DE TRANSPORTES", None),
        ("DERECHOS_INDUSTRIA_COMERCIO", "9: DERECHOS ADMINISTRATIVOS DE INDUSTRIA", None),
        ("OTROS_DERECHOS_ADMINISTRATIVOS", "10: OTROS DERECHOS ADMINISTRATIVOS", None),
    ]),
    ("prestaciondeservicios.xls", [
        ("OTROS_INGRESOS_PRESTACION_SERVICIOS", "9: OTROS INGRESOS POR PRESTACION", None),
    ]),
    ("reglamentodetransito.xls", [
        ("INFRACCIONES_REGLAMENTO_TRANSITO", "1: INFRACCIONES DE REGLAMENTO DE TRANSITO", None),
    ]),
]


def git_push_automatico():
    """Publica SOLO el JSON (add -> commit -> push; en la nube con pull --rebase si hace falta)."""
    mensaje = f"Actualizar corte Rubro 09 - {mef.ahora():%d/%m/%Y}"
    return mef.git_publicar([JSON_PATH], mensaje)


def main():
    if not JSON_PATH.exists():
        print(f"❌ No se encontró {JSON_PATH.resolve()}")
        if mef.leer_opciones().auto:
            sys.exit(1)
        print("   Ejecuta este script desde la raíz del repo orad-ingresos-chiclayo.")
        return

    data = json.loads(JSON_PATH.read_text(encoding="utf-8"))

    print("=" * 60)
    print("  Actualizar corte 2026 — Rubro 09 (MPC)")
    print(f"  Leyendo desde: {CARPETA_RUBRO09.resolve()}")
    print(f"  Campo de corte: '{CAMPO_CORTE}'")
    print("=" * 60)

    cambios = {}
    faltantes = []
    no_encontrados = []

    for archivo, reglas in REGLAS:
        ruta = CARPETA_RUBRO09 / archivo
        if not ruta.exists():
            print(f"\n⚠️  {archivo} no encontrado en {CARPETA_RUBRO09} — se omite.")
            faltantes.append(archivo)
            continue

        filas = leer_filas(ruta)
        print(f"\n📄 {archivo}")
        for concepto, patron_exacto, contiene in reglas:
            valor_nuevo = buscar_fila(filas, patron_exacto, contiene)
            if valor_nuevo is None:
                print(f"   ⚠️  No se encontró la fila esperada para {concepto} — se omite.")
                no_encontrados.append(concepto)
                continue
            valor_viejo = data.get(concepto, {}).get(CAMPO_CORTE, {}).get("2026")
            label = data.get(concepto, {}).get("label", concepto)
            flecha = "→" if valor_viejo != valor_nuevo else "= (sin cambio)"
            print(f"   {label:52s} S/ {valor_viejo:>12,}  {flecha}  S/ {valor_nuevo:>12,}"
                  if valor_viejo is not None else
                  f"   {label:52s} (sin valor previo) {flecha} S/ {valor_nuevo:>12,}")
            cambios[concepto] = valor_nuevo

    opts = mef.leer_opciones()

    if not cambios:
        print("\nNo hay cambios para aplicar.")
        if opts.auto:
            sys.exit(1)   # en modo automatico "ninguna regla encontro nada" es un error, no un exito
        return

    if opts.auto:
        # MODO AUTOMATICO (nube): todo o nada. Si falta un archivo o una fila, o un valor se ve
        # absurdo, NO se toca el JSON y la corrida queda en rojo.
        problemas = []
        if faltantes:
            problemas.append(f"archivos no encontrados: {', '.join(faltantes)}")
        if no_encontrados:
            problemas.append(f"filas no encontradas: {', '.join(no_encontrados)}")
        for concepto, valor in cambios.items():
            if concepto not in data or "anual" not in data[concepto]:
                problemas.append(f"{concepto} no existe en {JSON_PATH.name}")
                continue
            viejo = data[concepto].get(CAMPO_CORTE, {}).get("2026")
            if viejo and valor < viejo * 0.5:
                problemas.append(f"{concepto}: {viejo:,} -> {valor:,} (cae mas de 50%, ¿archivo equivocado?)")
        if problemas:
            print("\n" + "=" * 60)
            print("  ⛔ JSON NO MODIFICADO (modo automatico)")
            for p in problemas:
                print(f"   - {p}")
            print("=" * 60)
            sys.exit(1)

        distintos = {c: v for c, v in cambios.items()
                     if data[c]["anual"].get("2026") != v or data[c].get(CAMPO_CORTE, {}).get("2026") != v}
        if not distintos:
            print("\n  = Sin cambios: los valores del JSON ya coinciden con los XLS. No se escribe nada.")
            return
        cambios = distintos
        resp = "s"
    else:
        print("\n" + "=" * 60)
        if faltantes:
            print(f"  ⚠️  {len(faltantes)} archivo(s) no encontrados: {', '.join(faltantes)}")
            print("     Esos conceptos NO se actualizarán.")
        resp = input(f"\n¿Aplicar estos {len(cambios)} cambios a {JSON_PATH}? [s/N]: ").strip().lower()
        if resp != "s":
            print("Cancelado. No se modificó el JSON.")
            return

    for concepto, valor in cambios.items():
        data[concepto]["anual"]["2026"] = valor
        data[concepto].setdefault(CAMPO_CORTE, {})["2026"] = valor

    JSON_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n✅ {JSON_PATH} actualizado con {len(cambios)} concepto(s).")

    if opts.nogh:
        print("Push omitido por --nogh.")
        return
    if not git_push_automatico():
        sys.exit(1)


if __name__ == "__main__":
    main()
