"""
mef_nube.py
-------------------------------------------------------------------
Motor COMUN de los scripts de INGRESOS del MEF (Consulta Amigable de
Ingresos). Lo usan los 3 scripts de descarga y los 2 de actualizacion de JSON.
ESTE ARCHIVO ES IDENTICO EN mpl-ingresos Y mpcix-ingresos (se copia tal cual).

Que resuelve (mismo criterio que ya funciona en los repos de EGRESOS):
  1. Espera REAL del servidor tras cada pivote (con_espera_postback): si el portal
     tarda 5-8 s o mas en responder, ya no se exporta la tabla anterior.
  2. Validacion del CONTENIDO de cada archivo antes de aceptarlo (tipo correcto,
     anio, municipalidad, filas esperadas, no duplicado).
  3. Los archivos se descargan a una carpeta TEMPORAL y solo se copian al repo si el
     grupo completo (4/4, 6/6, 5/5...) quedo validado: nunca se mezclan archivos nuevos
     con viejos ni se pisan datos buenos con una descarga mala.
  4. Rondas de reintento: hasta 3 vueltas, cada una con navegador NUEVO, solo para los
     archivos que faltan.
  5. Git en la nube: usuario bot, push con 'pull --rebase' y reintento si fue rechazado.

Banderas comunes a todos los scripts:
  --headless   sin ventana de navegador (obligatorio en la nube)
  --sin-pausa  no espera ENTER al terminar
  --nogh       descarga/valida sin tocar Git (en la nube publica el ultimo paso del workflow)
  --push       solo commit+push de la carpeta del script (sin descargar)
  --auto       (solo scripts actualizar_json_*) no pide confirmacion
Sin banderas el comportamiento en tu PC es el de siempre (ventana visible, pausa, push).

Codigos de salida: 0 = todo bien (o sin cambios) | 1 = algo fallo -> la corrida queda en ROJO.
"""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

RAIZ           = Path(__file__).resolve().parent.parent      # raiz del repo
PERU           = timezone(timedelta(hours=-5))
EN_ACTIONS     = os.environ.get("GITHUB_ACTIONS") == "true"
FRAME_SELECTOR = "#frame0"
RONDAS         = 3                                            # vueltas sobre los archivos que faltan
PAUSA_RONDAS   = int(os.environ.get("MEF_PAUSA_RONDAS", "60"))  # segundos entre rondas


# --------------------------------------------------------------------
# CONFIGURACION Y OPCIONES
# --------------------------------------------------------------------
def crear_config(anio, codigo, siglas, pasos_muni):
    """anio: FIJO a proposito (se cambia a mano en enero, junto con el dashboard).
    codigo: '140301-301238' (MPL) / '140101-301212' (MPC).
    pasos_muni: [(boton, fila), ...] TOTAL -> Nivel de Gobierno -> ... -> Municipalidad."""
    url = os.environ.get("MEF_URL_BASE") or (
        f"https://apps5.mineco.gob.pe/transparenciaingresos/Navegador/default.aspx?y={anio}")
    return SimpleNamespace(anio=str(anio), codigo=codigo, siglas=siglas,
                           pasos_muni=pasos_muni, url_base=url)


def leer_opciones(argv=None):
    a = sys.argv[1:] if argv is None else argv
    headless = "--headless" in a
    return SimpleNamespace(headless=headless,
                           sin_pausa=("--sin-pausa" in a) or headless,
                           nogh="--nogh" in a,
                           push="--push" in a,
                           auto="--auto" in a)


def ahora():
    return datetime.now(PERU)


def avisar_si_anio_desfasado(cfg):
    """El anio de consulta es FIJO a proposito. Si el calendario ya paso a otro anio,
    lo deja escrito en el log de cada corrida (no cambia el comportamiento)."""
    if int(cfg.anio) != ahora().year:
        print(f"[AVISO] El script consulta el anio {cfg.anio} pero ya estamos en {ahora().year}. "
              f"Cuando el dashboard este listo para {ahora().year}, cambia ANIO en los scripts.")


# --------------------------------------------------------------------
# GIT
# --------------------------------------------------------------------
def _git(*args):
    return subprocess.run(["git", *args], cwd=str(RAIZ), capture_output=True,
                          text=True, encoding="utf-8", errors="replace")


def nombre_bot():
    repo = os.environ.get("GITHUB_REPOSITORY", "").split("/")[-1] or RAIZ.name
    return f"{repo}-bot"


def preparar_git_ci():
    """En GitHub Actions no hay usuario de git: se define uno para poder hacer commit."""
    if EN_ACTIONS:
        bot = nombre_bot()
        _git("config", "user.name", bot)
        _git("config", "user.email", f"{bot}@users.noreply.github.com")
        _git("config", "core.autocrlf", "input")   # igual que Git en Windows: CRLF -> LF al commitear


def git_publicar(rutas, mensaje):
    """add (solo las rutas dadas) -> commit -> push origin main.
    Si el push es rechazado (el repo avanzo) hace pull --rebase y reintenta UNA vez.
    Retorna True si quedo publicado o no habia cambios; False si algo fallo."""
    preparar_git_ci()
    rutas = [str(r).replace("\\", "/") for r in rutas if (RAIZ / r).exists()]
    print("\n" + "-" * 60)
    print("  GIT -- Publicando en GitHub Pages")
    print("-" * 60)
    if not rutas:
        print("  [ERROR] no existe ninguna de las rutas a publicar")
        return False

    print("  -> git add...", end=" ", flush=True)
    r = _git("add", "--", *rutas)
    if r.returncode != 0:
        print("FALLO\n     " + (r.stderr or r.stdout).strip()[:400])
        return False
    print("OK")

    if _git("diff", "--cached", "--quiet", "--", *rutas).returncode == 0:
        print("  -> (sin cambios que commitear: los archivos son iguales a los ya subidos)")
        return True

    print("  -> git commit...", end=" ", flush=True)
    r = _git("commit", "-m", mensaje, "--", *rutas)
    if r.returncode != 0:
        print("FALLO\n     " + (r.stderr or r.stdout).strip()[:400])
        return False
    print("OK")
    if r.stdout.strip():
        print("     " + r.stdout.strip().splitlines()[0])

    print("  -> git push...", end=" ", flush=True)
    r = _git("push", "origin", "main")
    salida = r.stdout + r.stderr
    if r.returncode != 0 and any(t in salida for t in ("rejected", "fetch first", "non-fast-forward")):
        print("rechazado (el repo avanzo). Integro con pull --rebase y reintento...")
        r = _git("pull", "--rebase", "origin", "main")
        if r.returncode == 0:
            r = _git("push", "origin", "main")
        else:
            _git("rebase", "--abort")
        salida = r.stdout + r.stderr
    if r.returncode != 0:
        print("FALLO\n     " + salida.strip()[:400])
        return False
    print("OK")
    print(f'\n  OK -- GitHub Pages actualizado. Commit: "{mensaje}"')
    return True


# --------------------------------------------------------------------
# CLICS CON REINTENTO (polling + escalada a doble clic) -- mismo motor de siempre
# --------------------------------------------------------------------
def fl(page):
    return page.frame_locator(FRAME_SELECTOR)


def clic_con_reintento(f, page, rol=None, nombre=None, intentos=3,
                       verificar=None, exacto=True, espera_verificacion=18):
    """Clic con reintentos, escalando a DOBLE clic desde el 2do intento. Polling cada 1 s
    hasta `espera_verificacion` s: no confunde 'el servidor tarda' con 'el clic no sirvio'."""
    locator = f.get_by_role(rol, name=nombre, exact=exacto)
    for intento in range(intentos):
        try:
            locator.click(timeout=10000)
            if intento > 0:
                time.sleep(0.3)
                locator.click(timeout=10000)
        except Exception as e:
            print(f"  [AVISO] '{nombre}' no fue accionable a tiempo "
                  f"({e.__class__.__name__}), reintentando...")
            time.sleep(2)
            continue
        try:
            page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        if verificar is None:
            time.sleep(0.8)
            return
        for _ in range(espera_verificacion):
            try:
                if verificar():
                    return
            except Exception:
                pass
            time.sleep(1)
        print(f"  [REINTENTO clic {intento + 1}/{intentos}] '{nombre}' "
              f"no surtio efecto tras {espera_verificacion}s, reintentando...")
    raise RuntimeError(
        f"El clic en '{nombre}' no surtio efecto tras {intentos} intentos "
        f"(ni con doble clic, ni con {espera_verificacion}s de espera cada uno). Revisar manualmente.")


def clic_fila_con_checkpoint(f, page, texto_fila, intentos=3, espera_verificacion=18):
    """Clic en una fila del navegador de dimensiones y confirma que su radio quedo MARCADO."""
    for intento in range(intentos):
        f.get_by_role("cell", name=texto_fila).click()
        if intento > 0:
            time.sleep(0.3)
            f.get_by_role("cell", name=texto_fila).click()
        try:
            page.wait_for_load_state("networkidle", timeout=5000)
        except Exception:
            pass
        time.sleep(1)
        for _ in range(espera_verificacion):
            try:
                fila = f.locator(f"tr:has-text('{texto_fila}')").first
                if fila.locator("input:checked").count() > 0:
                    return
            except Exception:
                pass
            time.sleep(1)
        print(f"  [REINTENTO {intento + 1}/{intentos}] '{texto_fila}' no se "
              f"marco, volviendo a clickear (doble clic)...")
    raise RuntimeError(f"El nivel '{texto_fila}' no quedo marcado (radio) tras {intentos} intentos. "
                       f"Revisar manualmente.")


def con_espera_postback(page, accion, host="mineco.gob.pe", timeout_ms=20000):
    """Ejecuta `accion` (un clic) y espera la RESPUESTA REAL del servidor (el POST del postback),
    tarde lo que tarde (hasta timeout_ms); luego networkidle y +2 s de repintado.
    Espera 'blanda': si no llega respuesta, avisa y sigue (decide la validacion del archivo);
    si el clic falla de verdad, el error se propaga."""
    t0 = time.time()
    try:
        with page.expect_response(
                lambda r: r.request.method == "POST" and host in r.url, timeout=timeout_ms):
            accion()
    except Exception as e:
        if "Timeout" not in e.__class__.__name__:
            raise
        print(f"  [AVISO] el portal no respondio al clic en {timeout_ms // 1000}s; "
              f"se continua igual (la validacion del archivo decidira)")
        return False
    espera = time.time() - t0
    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except Exception:
        pass
    time.sleep(2)
    print(f"  -> el portal respondio a los {espera:.1f}s")
    return True


# --------------------------------------------------------------------
# NAVEGACION Y EXPORTACION
# --------------------------------------------------------------------
def abrir_portal(page, cfg):
    print(f"  -> Cargando {cfg.url_base}")
    page.goto(cfg.url_base)
    try:
        page.wait_for_load_state("networkidle", timeout=5000)
    except Exception:
        pass
    f = fl(page)
    clic_con_reintento(f, page, rol="cell", nombre="TOTAL", intentos=3)
    return f


def bajar_pasos(f, page, pasos):
    """TOTAL ya clickeado. Por cada (boton, fila): abre el nivel, espera que la fila sea visible
    y la marca confirmando el radio."""
    for etiqueta_boton, texto_fila in pasos:
        print(f"  -> {etiqueta_boton} | {texto_fila}")
        clic_con_reintento(
            f, page, rol="button", nombre=etiqueta_boton, intentos=3,
            verificar=lambda tf=texto_fila: f.get_by_role("cell", name=tf).first.is_visible())
        time.sleep(1)    # margen extra: el servidor del MEF a veces es lento
        clic_fila_con_checkpoint(f, page, texto_fila, intentos=3)


def pivotar(f, page, boton, exacto=True):
    """Clic en un boton de dimension SIN fila (Fuente, Rubro, Municipalidad...) esperando al servidor."""
    con_espera_postback(page, lambda: clic_con_reintento(
        f, page, rol="button", nombre=boton, intentos=3, exacto=exacto))
    time.sleep(1.5)


def verificar_breadcrumb(f, ultimo_texto, espera=18):
    """Tras avanzar de nivel, el ultimo nivel seleccionado debe verse en el breadcrumb (.History)."""
    ultimo_texto = ultimo_texto.rstrip(":")
    for _ in range(espera):
        try:
            if ultimo_texto in f.locator(".History").inner_text(timeout=3000):
                return
        except Exception:
            pass
        time.sleep(1)
    raise RuntimeError(f"Despues del clic final, el nivel '{ultimo_texto}' ya no aparece en el "
                       f"breadcrumb tras {espera}s. Archivo NO exportado, revisar manualmente.")


def exportar(f, page, ruta):
    """Clic en 'Exportar' (con reintento a doble clic) y guarda el archivo en `ruta`."""
    print(f"  -> Exportando {Path(ruta).name}")
    descarga = None
    for intento in range(2):
        try:
            with page.expect_download(timeout=15000) as info:
                f.get_by_role("link", name="Exportar").click()
                if intento > 0:
                    print("  [REINTENTO Exportar] no se disparo la descarga, reintentando con doble clic...")
                    time.sleep(0.3)
                    f.get_by_role("link", name="Exportar").click()
            descarga = info.value
            break
        except Exception:
            if intento == 1:
                raise RuntimeError("El clic en 'Exportar' no disparo la descarga tras 2 intentos. "
                                   "Revisar manualmente.")
    descarga.save_as(str(ruta))


# --------------------------------------------------------------------
# DEFINICION DE TAREAS  (nombre, reglas_de_validacion, funcion_que_descarga)
# --------------------------------------------------------------------
def tarea_pivote(cfg, nombre, boton, tipo):
    """fuente / rubro / generica: baja hasta la municipalidad y pivota."""
    def hacer(page, ruta):
        f = abrir_portal(page, cfg)
        bajar_pasos(f, page, cfg.pasos_muni)
        time.sleep(1.5)
        print(f"  -> Pivotando a '{boton}'")
        pivotar(f, page, boton)
        exportar(f, page, ruta)
    return (nombre, {"tipo": tipo}, hacer)


def tarea_ranking(cfg, nombre="ranking.xls"):
    """Baja hasta el Departamento y pulsa 'Municipalidad' SIN marcar fila -> lista las 38."""
    def hacer(page, ruta):
        f = abrir_portal(page, cfg)
        bajar_pasos(f, page, cfg.pasos_muni[:3])      # Nivel Gob. -> Gob.Loc. -> Departamento
        time.sleep(1.5)
        print("  -> Boton 'Municipalidad' (sin seleccionar fila)")
        pivotar(f, page, "Municipalidad")
        exportar(f, page, ruta)
    return (nombre, {"tipo": "ranking"}, hacer)


def tarea_rubro(cfg, c):
    """Archivos de Rubro 08 / 09. c = {"nombre", "pasos", "boton_final_sin_fila", "valida"}."""
    def hacer(page, ruta):
        f = abrir_portal(page, cfg)
        pasos = cfg.pasos_muni + c["pasos"]
        bajar_pasos(f, page, pasos)
        if c.get("boton_final_sin_fila"):
            con_espera_postback(page, lambda: clic_con_reintento(
                f, page, rol="button", nombre=c["boton_final_sin_fila"], intentos=3))
            verificar_breadcrumb(f, pasos[-1][1])
        else:
            try:
                page.wait_for_load_state("networkidle", timeout=5000)
            except Exception:
                pass
        time.sleep(1.5)
        exportar(f, page, ruta)
    return (c["nombre"], c["valida"], hacer)


# --------------------------------------------------------------------
# VALIDACION DEL CONTENIDO (compuerta antes de aceptar cada archivo)
# --------------------------------------------------------------------
def _norm(s):
    """MAYUSCULAS sin tildes: compara sin depender de la codificacion del archivo."""
    s = unicodedata.normalize("NFD", s)
    return "".join(ch for ch in s if unicodedata.category(ch) != "Mn").upper()


def _leer(ruta):
    b = Path(ruta).read_bytes()
    try:
        return b, b.decode("utf-8")
    except UnicodeDecodeError:
        return b, b.decode("latin-1")


def _limpiar(x):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", x).replace("&nbsp;", " ")).strip()


def _filas(t):
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S):
        cs = [_limpiar(x) for x in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S)]
        if cs:
            out.append(cs)
    return out


def _detalle(filas):
    """Filas de datos: la 1a celda empieza con un codigo ('1: PREDIAL', '140301-301238: MUNICIPALIDAD...').
    Las de cabecera/breadcrumb ('Municipalidad 140301-...') empiezan con una palabra."""
    return [c[0] for c in filas if c and re.match(r"^(\d{6}-\d+|\d+):", c[0])]


def tipo_real(detalle):
    """Tipo de un XLS principal segun sus filas de datos (misma idea que detectarTipo de app.js,
    pero sin caer en 'generica' por descarte: debe reconocerla de verdad)."""
    if not detalle:
        return None
    d0 = detalle[0]
    if re.match(r"^\d{6}-\d+:", d0):
        return "ranking"
    if re.match(r"^\d{2}:", d0):
        return "rubro"
    todo = _norm(" ".join(detalle))
    if re.search(r"RECURSOS DIRECTAMENTE|RECURSOS DETERMINADOS|OPERACIONES OFICIALES|RECURSOS ORDINARIOS", todo):
        return "fuente"
    if re.search(r"IMPUESTOS Y CONTRIBUCIONES|SALDOS DE BALANCE|ENDEUDAMIENTO", todo):
        return "generica"
    return None


def validar_xls(ruta, cfg, reglas):
    """None si el archivo es valido; si no, un texto con el problema.
    reglas: {"tipo": "fuente"|"rubro"|"generica"|"ranking"}  (archivos principales)
            {"rubro": "IMPUESTOS MUNICIPALES", "filas": [("inicia"|"contiene", "TEXTO"), ...]}  (rubro08/09)"""
    try:
        b, t = _leer(ruta)
    except OSError as e:
        return f"no se pudo leer: {e}"
    if len(b) < 5000:
        return f"tamano sospechoso ({len(b)} bytes)"
    plano = _norm(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)))
    if not re.search(rf"ANO DE EJECUCION:\s*{cfg.anio}\b", plano):
        return f"no dice 'Año de Ejecución: {cfg.anio}'"
    filas = _filas(t)
    detalle = _detalle(filas)
    esperado = reglas.get("tipo")

    if esperado != "ranking" and cfg.codigo not in t:
        return f"no aparece la municipalidad ({cfg.codigo})"

    if esperado:
        real = tipo_real(detalle)
        if real != esperado:
            return f"tipo esperado '{esperado}' pero el contenido es '{real}' (el pivote no se aplico)"
        if esperado == "ranking":
            munis = [d for d in detalle if re.match(r"^\d{6}-\d+:", d)]
            if len(munis) < 30:
                return f"el ranking trae solo {len(munis)} municipalidades"
            if not any(m.startswith(cfg.codigo) for m in munis):
                return f"el ranking no incluye {cfg.codigo}"
    else:
        rubro = reglas.get("rubro")
        if rubro and _norm(rubro) not in plano:
            return f"no esta filtrado por el rubro '{rubro}'"
        if not detalle:
            return "no trae filas de datos"
        dn = [_norm(d) for d in detalle]
        for modo, texto in reglas.get("filas", []):
            tn = _norm(texto)
            ok = any(d.startswith(tn) for d in dn) if modo == "inicia" else any(tn in d for d in dn)
            if not ok:
                return f"falta la fila esperada ({modo} '{texto}')"
    return None


# --------------------------------------------------------------------
# EJECUCION DE UN GRUPO DE ARCHIVOS (todo o nada)
# --------------------------------------------------------------------
def _hash(ruta):
    h = hashlib.md5()
    with open(ruta, "rb") as fb:
        for bloque in iter(lambda: fb.read(8192), b""):
            h.update(bloque)
    return h.hexdigest()


def _intentar(page, nombre, fn, intentos=2):
    """Hasta `intentos` intentos por archivo (el MEF a veces se cuelga). Deja captura si falla."""
    ultimo = None
    for n in range(1, intentos + 1):
        try:
            return fn()
        except Exception as e:
            ultimo = e
            print(f"  [ERROR intento {n}/{intentos}] {e}")
            if n < intentos:
                time.sleep(5)
    try:
        captura = RAIZ / f"error_{nombre}.png"
        page.screenshot(path=str(captura), full_page=True)
        print(f"  [DIAGNOSTICO] Captura: {captura}")
    except Exception:
        pass
    raise ultimo


def ejecutar_grupo(cfg, destino, tareas, opts, respaldo=False):
    """Descarga todas las `tareas` a una carpeta temporal, valida cada archivo y, SOLO si el grupo
    completo quedo bien, los copia a `destino`. Devuelve True/False."""
    from playwright.sync_api import sync_playwright

    destino = Path(destino)
    tmp = Path(tempfile.mkdtemp(prefix="mef_ingresos_"))
    aceptados = {}            # nombre -> ruta temporal
    hashes = {}               # md5 -> nombre (solo de los ACEPTADOS)
    pendientes = list(tareas)

    try:
        for ronda in range(1, RONDAS + 1):
            if ronda > 1:
                print(f"\n>>> RONDA {ronda}/{RONDAS}: reintento de {[n for n, _, _ in pendientes]} "
                      f"con navegador NUEVO tras {PAUSA_RONDAS}s de espera")
                time.sleep(PAUSA_RONDAS)

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=opts.headless, slow_mo=0 if opts.headless else 200)
                if opts.headless:
                    page = browser.new_page(viewport={"width": 1366, "height": 900}, locale="es-PE")
                else:
                    page = browser.new_page()
                page.set_default_timeout(30000)

                for i, (nombre, reglas, hacer) in enumerate(pendientes, 1):
                    print(f"\n[{i}/{len(pendientes)}] {nombre}")
                    print("-" * 40)
                    ruta = tmp / nombre
                    try:
                        ruta.unlink(missing_ok=True)
                        _intentar(page, nombre, lambda: hacer(page, ruta))
                        h = _hash(ruta)
                        if h in hashes:
                            print(f"  [ERROR] {nombre} salio IDENTICO a {hashes[h]} (md5 {h[:8]}...). "
                                  f"El pivote no registro.")
                            continue
                        problema = validar_xls(ruta, cfg, reglas)
                        if problema:
                            print(f"  [ERROR] {nombre} no paso la validacion: {problema}")
                            continue
                        hashes[h] = nombre
                        aceptados[nombre] = ruta
                        print(f"  [OK] {nombre} validado (md5 {h[:8]}...)")
                        time.sleep(2)     # respiro para el servidor del MEF
                    except Exception as e:
                        print(f"  [ERROR] {nombre}: {e}")

                pendientes = [t for t in tareas if t[0] not in aceptados]
                if (not pendientes or ronda == RONDAS) and not opts.sin_pausa:
                    input("\nPresiona ENTER para cerrar el navegador...")
                browser.close()

            if not pendientes:
                break

        print("\n" + "=" * 60)
        print("  RESUMEN DE DESCARGA")
        print("=" * 60)
        for n, _, _ in tareas:
            print(f"  {'OK ' if n in aceptados else 'X  '} {n}" + ("" if n in aceptados else "  <- revisar manualmente"))

        if pendientes:
            print(f"\n  {len(pendientes)} de {len(tareas)} archivo(s) fallaron: "
                  f"{', '.join(n for n, _, _ in pendientes)}")
            print(f"  NO se modifico nada de {destino.name}/ (todo o nada).")
            return False

        destino.mkdir(exist_ok=True)
        for n, _, _ in tareas:
            dst = destino / n
            if respaldo and dst.exists() and not EN_ACTIONS:
                bk = destino / "_respaldo_anterior" / n
                bk.parent.mkdir(exist_ok=True)
                shutil.copy2(dst, bk)
            shutil.copy2(aceptados[n], dst)
        print(f"\n  {len(tareas)}/{len(tareas)} archivos validados y guardados en {destino}")
        return True
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def correr(cfg, titulo, destino, tareas, mensaje_commit, respaldo=False):
    """Punto de entrada de los 3 scripts de descarga. Hace sys.exit con el codigo de salida."""
    opts = leer_opciones()
    destino = RAIZ / destino
    print("=" * 60)
    print(f"  Descarga XLS -- {titulo}")
    print(f"  {cfg.siglas} - {cfg.anio}")
    print(f"  Destino: {destino}")
    print(f"  Inicio : {ahora():%Y-%m-%d %H:%M:%S} (hora Peru) | nube={EN_ACTIONS}")
    print("=" * 60)
    avisar_si_anio_desfasado(cfg)

    if opts.push:
        print(f"Modo --push: solo commit+push de {destino.name}/ existente")
        sys.exit(0 if git_publicar([destino.relative_to(RAIZ)], mensaje_commit) else 1)

    if not ejecutar_grupo(cfg, destino, tareas, opts, respaldo=respaldo):
        print("\n" + "=" * 60)
        print("  GIT -- NO SE SUBIO NADA AL REPOSITORIO")
        print("=" * 60)
        print(f"  Descarga manual: {cfg.url_base}")
        sys.exit(1)

    if opts.nogh:
        print("\nPush omitido por --nogh.")
        sys.exit(0)
    sys.exit(0 if git_publicar([destino.relative_to(RAIZ)], mensaje_commit) else 1)
