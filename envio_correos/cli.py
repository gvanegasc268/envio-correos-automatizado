"""Línea de comandos: ``python -m envio_correos``.

Por defecto corre en modo de prueba: arma todos los correos y los guarda como
vista previa, sin conectarse a ningún servidor. Solo envía con ``--enviar``.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
import time
from pathlib import Path

from . import config as cfg
from . import destinatarios as dst
from .envio import Enviador, ErrorPermanente, ErrorTransitorio
from .informe import ENVIADO, FALLIDO, OMITIDO, PRUEBA, RECHAZADO, Informe
from .mensaje import ErrorPlantilla, Plantilla, construir

CARPETA_PLANTILLAS = Path(__file__).resolve().parents[1] / "plantillas"


def leer_datos(pares: list[str]) -> dict[str, str]:
    datos = {}
    for par in pares:
        if "=" not in par:
            raise cfg.ErrorConfiguracion(f"--dato espera clave=valor y recibió «{par}».")
        clave, valor = par.split("=", 1)
        datos[clave.strip()] = valor.strip()
    return datos


def config_prueba() -> cfg.ConfigSMTP:
    """En modo de prueba no hace falta servidor: basta con un remitente para armar los correos."""
    try:
        return cfg.desde_entorno()
    except cfg.ErrorConfiguracion:
        return cfg.ConfigSMTP("localhost", 25, "ninguna", None, None, "Remitente de prueba <prueba@example.com>")


def vista_previa(carpeta: Path, numero: int, destinatario: dst.Destinatario, mensaje) -> None:
    base = f"{numero:03d}-{destinatario.correo}"
    (carpeta / f"{base}.eml").write_bytes(bytes(mensaje))
    html = mensaje.get_body(preferencelist=("html",)).get_content()
    if destinatario.adjunto:
        imagen = carpeta / "img" / destinatario.adjunto.name
        imagen.parent.mkdir(exist_ok=True)
        shutil.copyfile(destinatario.adjunto, imagen)
        html = re.sub(r'src="cid:[^"]+"', f'src="img/{destinatario.adjunto.name}"', html)
    (carpeta / f"{base}.html").write_text(html, encoding="utf-8")


def main(argumentos: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="envio_correos", description="Envío masivo de correos personalizados.")
    parser.add_argument("--destinatarios", type=Path, required=True, help="CSV con al menos la columna correo.")
    parser.add_argument("--plantilla", default="invitacion", help="Nombre de la plantilla en plantillas/.")
    parser.add_argument("--plantillas", type=Path, default=CARPETA_PLANTILLAS, help="Carpeta de plantillas.")
    parser.add_argument("--asunto", required=True, help="Asunto; admite variables, p. ej. «Hola {{ nombre }}».")
    parser.add_argument("--dato", action="append", default=[], help="Dato común a todos: clave=valor. Repetible.")
    parser.add_argument("--enviar", action="store_true", help="Envía de verdad. Sin esta opción solo arma la vista previa.")
    parser.add_argument("--limite", type=int, help="Máximo de correos a enviar en esta corrida.")
    parser.add_argument("--pausa", type=float, default=1.0, help="Segundos entre correos (límite del proveedor).")
    parser.add_argument("--intentos", type=int, default=3, help="Intentos por correo ante fallas pasajeras.")
    parser.add_argument("--salida", type=Path, default=Path("salida"), help="Carpeta del informe y la vista previa.")
    parser.add_argument("--env", type=Path, default=Path(".env"), help="Archivo con la configuración SMTP.")
    args = parser.parse_args(argumentos)

    try:
        cfg.cargar_env(args.env)
        config = cfg.desde_entorno() if args.enviar else config_prueba()
        datos_comunes = leer_datos(args.dato)
        plantilla = Plantilla(args.plantillas, args.plantilla, args.asunto)
        validos, rechazos = dst.leer(args.destinatarios)
        # Se arman todos antes de enviar el primero: un dato faltante detiene la corrida sin haber mandado nada.
        mensajes = [(d, construir(d, plantilla, config, datos_comunes)) for d in validos]
    except (cfg.ErrorConfiguracion, dst.ErrorLista, ErrorPlantilla) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 2

    if args.limite is not None:
        mensajes = mensajes[: args.limite]

    modo = "ENVÍO" if args.enviar else "PRUEBA (no se envía nada)"
    print(f"Modo: {modo}")
    print(f"Destinatarios válidos: {len(validos)} · rechazados: {len(rechazos)}")

    nombre_informe = "informe_envios.csv" if args.enviar else "informe_prueba.csv"
    with Informe(args.salida / nombre_informe) as informe:
        for rechazo in rechazos:
            informe.registrar(rechazo.fila, rechazo.correo, "", RECHAZADO, detalle=rechazo.motivo)

        if not args.enviar:
            carpeta = args.salida / "vista_previa"
            carpeta.mkdir(parents=True, exist_ok=True)
            for numero, (destinatario, mensaje) in enumerate(mensajes, start=1):
                vista_previa(carpeta, numero, destinatario, mensaje)
                informe.registrar(destinatario.fila, destinatario.correo, destinatario.nombre, PRUEBA)
            print(f"Vista previa en {carpeta.resolve()}")
        else:
            pendientes = [(d, m) for d, m in mensajes if not informe.ya_enviado(d.correo)]
            for destinatario, _ in mensajes:
                if informe.ya_enviado(destinatario.correo):
                    informe.registrar(destinatario.fila, destinatario.correo, destinatario.nombre, OMITIDO,
                                      detalle="Ya se había enviado en una corrida anterior.")
            try:
                with Enviador(config, max_intentos=args.intentos) as enviador:
                    for posicion, (destinatario, mensaje) in enumerate(pendientes, start=1):
                        try:
                            intentos = enviador.enviar(mensaje)
                            informe.registrar(destinatario.fila, destinatario.correo, destinatario.nombre, ENVIADO, intentos)
                        except (ErrorPermanente, ErrorTransitorio) as error:
                            informe.registrar(destinatario.fila, destinatario.correo, destinatario.nombre, FALLIDO,
                                              enviador.max_intentos if isinstance(error, ErrorTransitorio) else 1,
                                              str(error))
                        print(f"  {posicion}/{len(pendientes)} {destinatario.correo}", flush=True)
                        if posicion < len(pendientes):
                            time.sleep(args.pausa)
            except (cfg.ErrorConfiguracion, OSError) as error:
                print(f"Error: no se pudo usar el servidor SMTP: {error}", file=sys.stderr)
                return 2

        resumen = " · ".join(f"{estado}: {n}" for estado, n in sorted(informe.conteo.items()))
        print(f"Resumen: {resumen}")
        print(f"Informe: {informe.ruta.resolve()}")
        return 1 if informe.conteo[FALLIDO] else 0
