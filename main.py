"""Analizador de caída libre y tiro oblicuo desde un video."""
import argparse
import csv
import io
import json
from pathlib import Path
import sys

import numpy as np
from calibracion import calibrar_video, convertir_datos
from cinematica import (ajustar_vertical, ajustar_horizontal, propagar_calibracion,
                        magnitudes_lanzamiento, evaluar_resistencia_aire)
from comparacion import comparar_modelo, cargar_datos_grupo7_json, comparar_con_grupo7
from deteccion import procesar_video_yolo, procesar_video_manual, procesar_video_opencv
from visualizacion import generar_graficos, mostrar_resultados_video
from video import obtener_metadatos, seleccionar_intervalo, resolver_fps, seleccionar_experimento


EXPERIMENTOS = {
    "caida": ("caida_libre.mp4", "Caída libre"),
    "oblicuo": ("tiro_oblicuo.mp4", "Tiro oblicuo — básquet"),
}


def preparar_experimento(args):
    """Vincula video, modelo y salida antes de iniciar cualquier medición."""
    if args.video is None and args.tipo is None:
        if not args.mostrar:
            raise ValueError("Indique --tipo caida o --tipo oblicuo al usar --no-mostrar.")
        args.tipo = seleccionar_experimento()
        if args.tipo is None:
            return False
    if args.video is None:
        args.video = str(Path(__file__).with_name(EXPERIMENTOS[args.tipo][0]))
    conocido = next((tipo for tipo, (nombre, _) in EXPERIMENTOS.items()
                     if Path(args.video).name.lower() == nombre), None)
    if args.tipo is None:
        if conocido is None:
            raise ValueError("Para otro video, indique --tipo caida o --tipo oblicuo.")
        args.tipo = conocido
    elif conocido is not None and conocido != args.tipo:
        raise ValueError("El tipo elegido no corresponde al video. Revise el archivo y --tipo.")
    if args.salida is None:
        args.salida = Path("resultados") / Path(EXPERIMENTOS[args.tipo][0]).stem
    print(f"Experimento: {EXPERIMENTOS[args.tipo][1]} | Video: {args.video}")
    return True


def _serializar(valor):
    if isinstance(valor, np.ndarray):
        return valor.tolist()
    if isinstance(valor, np.generic):
        return valor.item()
    raise TypeError(f"No se puede serializar {type(valor)}")


def guardar_json(ruta, datos):
    with Path(ruta).open("w", encoding="utf-8") as archivo:
        json.dump(datos, archivo, indent=2, ensure_ascii=False, default=_serializar, allow_nan=False)


def cargar_timestamps_csv(ruta):
    """Lee un timestamp por fila (segundos); tolera un encabezado en la primera fila."""
    valores = []
    contenido = Path(ruta).read_bytes()
    if contenido.startswith((b"\xff\xfe", b"\xfe\xff")):
        texto_csv = contenido.decode("utf-16")
    else:
        try:
            texto_csv = contenido.decode("utf-8-sig")
        except UnicodeDecodeError:
            texto_csv = contenido.decode("cp1252")
    with io.StringIO(texto_csv, newline="") as archivo:
        for numero, fila in enumerate(csv.reader(archivo)):
            if not fila or not fila[0].strip():
                continue
            texto = fila[0].strip()
            try:
                valor = float(texto)
            except ValueError:
                if len(fila) == 1 and "," in texto and "." not in texto:
                    try:
                        valor = float(texto.replace(",", "."))
                    except ValueError:
                        valor = None
                    if valor is not None:
                        if not np.isfinite(valor):
                            raise ValueError(f"Timestamp no finito en la fila {numero+1} del CSV.")
                        valores.append(valor)
                        continue
                if not valores:
                    continue
                raise ValueError(f"Timestamp inválido en la fila {numero+1} del CSV: {texto!r}.")
            if not np.isfinite(valor):
                raise ValueError(f"Timestamp no finito en la fila {numero+1} del CSV.")
            valores.append(valor)
    if len(valores) < 2 or np.any(np.diff(valores) <= 0):
        raise ValueError("El CSV debe contener al menos dos timestamps en segundos, estrictamente crecientes.")
    return np.asarray(valores, dtype=float)


def analizar_datos(datos, calibracion, fps, inicio, *, tipo="caida", y_piso=0., g_referencia=9.81,
                   tiempos_por_cuadro=None):
    """API sin interfaz gráfica. Devuelve filas convertidas e informe serializable."""
    if not np.isfinite(fps) or fps <= 0:
        raise ValueError("Los FPS físicos deben ser positivos y finitos.")
    if len(datos) < 6:
        raise ValueError("Se necesitan al menos 6 posiciones del mismo objeto durante el vuelo.")
    cuadros = np.asarray([d["fotograma"] for d in datos], dtype=float)
    if (not np.all(np.isfinite(cuadros)) or np.any(cuadros != np.floor(cuadros))
            or np.any(np.diff(cuadros) <= 0) or cuadros[0] < inicio):
        raise ValueError("Los fotogramas deben ser enteros, únicos, ordenados y posteriores al inicio.")
    filas = convertir_datos(datos, calibracion)
    if tiempos_por_cuadro is None:
        t = (cuadros-inicio)/fps
        fps_informe = fps
    else:
        marcas = np.asarray(tiempos_por_cuadro, dtype=float)
        if (marcas.ndim != 1 or len(marcas) <= int(cuadros[-1]) or not np.all(np.isfinite(marcas))
                or np.any(np.diff(marcas) <= 0)):
            raise ValueError("El CSV debe tener un timestamp finito y creciente para cada cuadro hasta el final del tramo.")
        t = marcas[cuadros.astype(int)] - marcas[inicio]
        pasos = np.diff(marcas[inicio:int(cuadros[-1])+1])
        fps_informe = float(1/np.median(pasos)) if len(pasos) else fps
    x = np.array([d["x_m"] for d in filas])
    y = np.array([d["y_m"] for d in filas])
    sx = np.array([d["sigma_x_ind_m"] for d in filas])
    sy = np.array([d["sigma_y_ind_m"] for d in filas])
    # Sin incertidumbre de localización declarada, se estima a partir de residuos.
    sx = None if np.all(sx == 0) else sx
    sy = None if np.all(sy == 0) else sy
    vert = ajustar_vertical(t, y, sy)
    hor = ajustar_horizontal(t, x, sx)
    aire = evaluar_resistencia_aire(t, x, sx)
    vert, hor, cov = propagar_calibracion(vert, hor, calibracion)
    comparacion = comparar_modelo(vert, hor, tipo, g_referencia)
    advertencias = comparacion["observaciones"]
    if sx is None or sy is None:
        advertencias.append("Sin error de localización en algún eje: su incertidumbre se estimó por los residuos.")
    if cuadros[0] != inicio:
        advertencias.append("No hay detección en el inicio: las condiciones iniciales son extrapoladas.")
    if np.hypot(hor["vx"], vert["v0y"]) <= 2*np.hypot(hor["sigma_vx"], vert["sigma_v0y"]):
        advertencias.append("Rapidez inicial compatible con cero: el ángulo de lanzamiento no es significativo.")
    try:
        magnitudes = magnitudes_lanzamiento(vert, hor, y_piso, semilla=42, cov_conjunta=cov)
    except ValueError as exc:
        magnitudes = None
        advertencias.append(f"No se informan magnitudes de vuelo: {exc}")
    for fila, tiempo in zip(filas, t):
        fila.update(tiempo_s=float(tiempo),
                    x_ajuste_m=float(hor["x0"]+hor["vx"]*tiempo),
                    y_ajuste_m=float(vert["y0"]+vert["v0y"]*tiempo-.5*vert["g"]*tiempo**2),
                    vx_ajuste_m_s=float(hor["vx"]),
                     vy_ajuste_m_s=float(vert["v0y"]-vert["g"]*tiempo),
                     rapidez_m_s=float(np.hypot(hor["vx"], vert["v0y"]-vert["g"]*tiempo)),
                     ax_ajuste_m_s2=0., ay_ajuste_m_s2=float(-vert["g"]))
    informe = {"tipo": tipo, "cantidad_datos": len(filas), "fps_fisicos": fps_informe,
               "fotograma_t0": inicio, "duracion_s": float(t[-1]-t[0]),
               "eje_y": "positivo hacia arriba", "y_piso_m": y_piso, "calibracion": calibracion,
               "vertical": vert, "horizontal": hor, "covarianza_conjunta": cov,
               "magnitudes": magnitudes, "comparacion": comparacion,
               "desaceleracion_horizontal": aire,
               "supuestos": ["Cámara fija, vertical alineada y perpendicular al plano del movimiento.",
                             ("Tiempos tomados del CSV; se supone que corresponden a los cuadros desde el 0." if tiempos_por_cuadro is not None else "FPS constantes y tiempo de adquisición conocido; sin incertidumbre temporal."),
                             "Ajuste ideal sin resistencia del aire; no identifica automáticamente el tipo de movimiento.",
                             "El nivel final del centro del objeto se considera conocido exactamente."]}
    if tipo == "oblicuo":
        informe["fuente_tiempo"] = "timestamps por cuadro (CSV)" if tiempos_por_cuadro is not None else "FPS indicados"
    return filas, informe


def crear_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chat", action="store_true", help="Abrir el chat de Física I con Gemini")
    parser.add_argument("video", nargs="?", help="Video; sin argumentos se abre el selector de experimentos")
    parser.add_argument("--tipo", choices=["caida", "oblicuo"], help="Selecciona el experimento y su video incluido")
    parser.add_argument("--metodo", choices=["auto", "opencv", "yolo", "manual"], default="auto")
    parser.add_argument("--roi", type=int, nargs=4, metavar=("X", "Y", "ANCHO", "ALTO"),
                        help="Rectángulo inicial del objeto en píxeles para OpenCV")
    parser.add_argument("--umbral-seguimiento", type=float, default=.65,
                        help="Semejanza mínima de la plantilla OpenCV (defecto: 0.65)")
    parser.add_argument("--inicio", type=int, help="Primer cuadro de vuelo (numeración desde 0)")
    parser.add_argument("--fin", type=int, help="Último cuadro de vuelo antes del impacto, inclusive")
    parser.add_argument("--longitud", type=float, help="Longitud real de la referencia en metros")
    parser.add_argument("--referencia", type=float, nargs=4, metavar=("X1", "Y1", "X2", "Y2"))
    parser.add_argument("--origen", type=float, nargs=2, metavar=("X", "Y"))
    parser.add_argument("--sigma-px", type=float, default=1., help="Error estimado de localización (1 sigma), en píxeles; defecto: 1")
    parser.add_argument("--sigma-longitud", type=float, default=0., help="Error 1 sigma de la referencia, metros")
    parser.add_argument("--sigma-origen-px", type=float, default=0.)
    parser.add_argument("--y-piso", type=float, default=0., help="Altura del centro al impactar respecto al origen (m)")
    parser.add_argument("--fps", type=float, help="FPS de adquisición física si difieren de los del archivo")
    parser.add_argument("--timestamps-csv", type=Path,
                        help="CSV con un timestamp en segundos por cuadro desde el cuadro 0 (opcional encabezado)")
    parser.add_argument("--factor-lento", type=float,
                        help="Factor de ralentización conocido; 4 para video a 0.25x, 1 para normal")
    parser.add_argument("--g-referencia", type=float, default=9.81)
    parser.add_argument("--masa", type=float, help="Masa medida de la pelota, en kg, para dinámica")
    parser.add_argument("--paso", type=int, default=1, help="Analizar cada N cuadros en modo manual")
    parser.add_argument("--confianza", type=float, default=.25)
    parser.add_argument("--modelo", help="Ruta de los pesos YOLO")
    parser.add_argument("--punto-objeto", type=float, nargs=2, help="Punto dentro de la caja del objeto inicial")
    parser.add_argument("--datos-csv", type=Path, help="Reutilizar CSV con fotograma,x,y en píxeles")
    parser.add_argument("--grupo7-json", type=Path, help="Comparar con mediciones o resultados JSON del Grupo 7")
    parser.add_argument("--salida", type=Path, help="Carpeta de salida (defecto: resultados/<experimento>)")
    parser.add_argument("--mostrar", action=argparse.BooleanOptionalAction, default=True,
                        help="Mostrar seguimiento y gráficos (use --no-mostrar para solo guardar)")
    return parser


def ejecutar(args):
    # Validar antes de abrir selectores, videos o iniciar una medición.
    from dinamica_video import validar_parametros, agregar_dinamica, lineas_dinamica
    validar_parametros(args.masa, args.g_referencia)
    if args.fps is not None and args.factor_lento is not None:
        raise ValueError("Indique --fps o --factor-lento, no ambos.")
    if args.fps is not None and (not np.isfinite(args.fps) or args.fps <= 0):
        raise ValueError("Los FPS físicos deben ser positivos y finitos.")
    if args.factor_lento is not None and (not np.isfinite(args.factor_lento) or args.factor_lento < 1):
        raise ValueError("El factor de cámara lenta debe ser finito y al menos 1.")
    if args.paso < 1 or not np.isfinite(args.y_piso):
        raise ValueError("El paso debe ser positivo y el nivel del piso finito.")
    if (args.inicio is None) != (args.fin is None):
        raise ValueError("Indique --inicio y --fin juntos, o no indique ninguno.")
    if not args.mostrar and (args.metodo != "auto" or args.datos_csv):
        faltantes = [nombre for nombre in ("inicio", "fin", "longitud", "referencia", "origen")
                     if getattr(args, nombre) is None]
        if faltantes:
            raise ValueError("Con --no-mostrar indique: " + ", ".join("--"+n for n in faltantes))
        if not args.datos_csv:
            if args.metodo == "manual":
                raise ValueError("El modo manual necesita ventanas; quite --no-mostrar o use --datos-csv.")
            if args.metodo == "opencv" and args.roi is None:
                raise ValueError("Con --no-mostrar y OpenCV indique --roi X Y ANCHO ALTO.")
            if args.metodo == "yolo" and args.punto_objeto is None:
                raise ValueError("Con --no-mostrar y YOLO indique --punto-objeto X Y.")
    if not preparar_experimento(args):
        print("Selección cancelada.")
        return None
    if args.metodo == "auto" and not args.datos_csv:
        if args.grupo7_json:
            raise ValueError("La comparación con Grupo 7 requiere --datos-csv o un método interactivo con los mismos ejes y calibración; no está disponible con los perfiles automáticos.")
        from automatico import ejecutar_automatico
        return ejecutar_automatico(args)
    datos_grupo7 = cargar_datos_grupo7_json(args.grupo7_json) if args.grupo7_json else None
    meta = obtener_metadatos(args.video)
    fps = resolver_fps(meta["fps"], args.fps, args.factor_lento, args.mostrar)
    print(f"Video: {meta['fotogramas']} cuadros, {meta['fps']:.3f} FPS. Tiempo físico: {fps:.3f} FPS.")
    if args.inicio is None:
        print("Seleccione inicio justo después de soltar/lanzar, y final antes del contacto.")
        inicio, fin = seleccionar_intervalo(args.video)
    else:
        inicio, fin = args.inicio, args.fin
    if not 0 <= inicio < fin < meta["fotogramas"]:
        raise ValueError("Intervalo fuera del video o final anterior al inicio.")
    referencia = None if args.referencia is None else [args.referencia[:2], args.referencia[2:]]
    cal = calibrar_video(args.video, args.longitud, args.origen,
                         puntos_referencia_px=referencia, sigma_px=args.sigma_px,
                         sigma_longitud_m=args.sigma_longitud,
                         sigma_origen_px=args.sigma_origen_px, fotograma=inicio)
    metodo = args.metodo
    if args.datos_csv:
        with args.datos_csv.open(encoding="utf-8-sig", newline="") as archivo:
            lector = csv.DictReader(archivo)
            if not {"fotograma", "x", "y"}.issubset(lector.fieldnames or []):
                raise ValueError("El CSV necesita columnas fotograma,x,y.")
            datos = [{"fotograma": int(f["fotograma"]), "x": float(f["x"]), "y": float(f["y"])} for f in lector]
        datos = [d for d in datos if inicio <= d["fotograma"] <= fin]
        metodo = "csv"
    else:
        if metodo == "yolo":
            try:
                import ultralytics  # noqa: F401
            except ImportError:
                if not args.mostrar:
                    raise ValueError("YOLO no está instalado. Instale requirements-yolo.txt o use --metodo opencv con --roi.")
                print("YOLO no está disponible. Se usará marcado manual (clic en el centro + Enter).")
                metodo = "manual"
        if metodo == "yolo":
            datos = procesar_video_yolo(args.video, inicio, fin, modelo_path=args.modelo,
                                        confianza=args.confianza, punto_objeto=args.punto_objeto)
        elif metodo == "opencv":
            print("Seleccione un rectángulo ajustado al objeto, incluyendo su contorno.")
            datos = procesar_video_opencv(args.video, inicio, fin, roi=args.roi,
                                          confianza=args.umbral_seguimiento, mostrar=args.mostrar)
        else:
            datos = procesar_video_manual(args.video, inicio, fin, args.paso)
    tiempos_por_cuadro = cargar_timestamps_csv(args.timestamps_csv) if args.timestamps_csv else None
    if tiempos_por_cuadro is not None and len(tiempos_por_cuadro) <= fin:
        raise ValueError(f"El CSV tiene {len(tiempos_por_cuadro)} timestamps y el cuadro final es {fin}; debe haber un valor por cada cuadro desde 0.")
    filas, informe = analizar_datos(datos, cal, fps, inicio, tipo=args.tipo,
                                    y_piso=args.y_piso, g_referencia=args.g_referencia,
                                    tiempos_por_cuadro=tiempos_por_cuadro)
    informe.update(video=str(Path(args.video).resolve()), metodo=metodo, fin=fin)
    informe.update(fps_reproduccion=meta["fps"], factor_lento=fps/meta["fps"])
    agregar_dinamica(filas, informe, args.masa, args.g_referencia)
    if datos_grupo7 is not None:
        informe["comparacion_grupo7"] = comparar_con_grupo7(filas, informe, datos_grupo7)
    if metodo in ("yolo", "opencv"):
        cobertura = len(datos)/(fin-inicio+1)
        informe["cobertura_deteccion"] = cobertura
        if cobertura < .8:
            informe["comparacion"]["observaciones"].append(f"Solo se siguió el objeto en el {cobertura:.1%} del intervalo.")
        if metodo == "opencv":
            informe["comparacion"]["observaciones"].append(
                "Seguimiento por semejanza visual: revise que la trayectoria corresponda al objeto.")
    args.salida.mkdir(parents=True, exist_ok=True)
    campos = list(dict.fromkeys(k for fila in filas for k in fila))
    with (args.salida / "mediciones.csv").open("w", newline="", encoding="utf-8") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=campos)
        escritor.writeheader()
        escritor.writerows(filas)
    guardar_json(args.salida / "resultados.json", informe)
    texto = resumen(informe) + "\n" + "\n".join(lineas_dinamica(filas[-1], informe))
    (args.salida / "resumen.txt").write_text(texto, encoding="utf-8")
    print(texto)
    print(f"Archivos guardados en: {args.salida.resolve()}")
    generar_graficos(filas, informe["vertical"], informe["horizontal"],
                     args.salida / "graficos.png", mostrar=False)
    if args.mostrar:
        mostrar_resultados_video(args.video, filas, informe, args.salida / "graficos.png", texto)
    return informe


def resumen(informe):
    v, h = informe["vertical"], informe["horizontal"]
    lineas = ["RESULTADOS (incertidumbres de 1 sigma)",
              f"Experimento: {EXPERIMENTOS[informe['tipo']][1]}",
              "Ejes: x hacia la derecha; y hacia arriba.",
              f"FPS físicos: {informe['fps_fisicos']:g}; los tiempos corresponden al movimiento real.",
              f"Duración del tramo medido: {informe['duracion_s']:.4g} s",
              f"Posición inicial (ajuste): x = {h['x0']:.4g} m; y = {v['y0']:.4g} m",
              f"Aceleración (modelo): ax = 0 m/s²; ay = {-v['g']:.4g} m/s²",
              f"g = {v['g']:.4g} +/- {v['sigma_g']:.3g} m/s²",
              f"v0y = {v['v0y']:.4g} +/- {v['sigma_v0y']:.3g} m/s",
              f"vx = {h['vx']:.4g} +/- {h['sigma_vx']:.3g} m/s"]
    if "fuente_tiempo" in informe:
        lineas.insert(4, f"Fuente temporal: {informe['fuente_tiempo']}.")
    magnitudes = informe["magnitudes"]
    if magnitudes:
        for clave, unidad in [("v0", "m/s"), ("angulo", "grados desde +x"),
                              ("h_max", "m respecto al origen"), ("t_subida", "s"),
                              ("t_vuelo", "s"), ("alcance", "m")]:
            lineas.append(f"{clave} = {magnitudes[clave]:.4g} +/- {magnitudes['sigma_'+clave]:.3g} {unidad}")
        lineas.append("Tiempo de vuelo y alcance: predicciones ideales hasta el nivel final indicado.")
    comp = informe["comparacion"]["gravedad"]
    lineas.append(f"Diferencia relativa con g de referencia: {comp['error_porcentual']:.2f}%")
    lineas.append(f"Compatible a {comp['umbral_sigma']:g} sigma: {comp['compatible']}")
    lineas.extend("Observación: " + nota for nota in informe["comparacion"]["observaciones"])
    grupo = informe.get("comparacion_grupo7")
    if grupo:
        lineas.append("COMPARACIÓN CON GRUPO 7 (null/indeterminado: incertidumbre insuficiente)")
        trayectoria = grupo.get("trayectoria")
        if trayectoria:
            lineas.append(f"Trayectoria: {trayectoria['puntos_comparados']} puntos; "
                          f"RMSE x = {trayectoria['rmse_x_m']:.4g} m; "
                          f"RMSE y = {trayectoria['rmse_y_m']:.4g} m")
        for nombre, valor in grupo.get("parametros", {}).items():
            estado = "indeterminado" if valor["compatible"] is None else ("sí" if valor["compatible"] else "no")
            lineas.append(f"{nombre}: diferencia agente - Grupo 7 = {valor['diferencia']:.4g}; compatible a 2 sigma: {estado}")
    return "\n".join(lineas) + "\n"


def main():
    args = crear_parser().parse_args()
    try:
        if args.chat:
            from chat_fisica import main as abrir_chat
            abrir_chat()
        else:
            ejecutar(args)
    except (ValueError, OSError, ImportError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
