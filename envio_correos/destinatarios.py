"""Lectura y validación de la lista de destinatarios."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path

# Validación práctica: usuario@dominio.tld, sin espacios. La entrega real la confirma el servidor.
_CORREO = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")


class ErrorLista(ValueError):
    """La lista no se puede usar."""


@dataclass(frozen=True)
class Destinatario:
    fila: int
    correo: str
    datos: dict[str, str]
    adjunto: Path | None

    @property
    def nombre(self) -> str:
        return self.datos.get("nombre", "")


@dataclass(frozen=True)
class Rechazo:
    fila: int
    correo: str
    motivo: str


def correo_valido(correo: str) -> bool:
    return bool(_CORREO.fullmatch(correo))


def leer(ruta: Path, columna_adjunto: str = "archivo_qr") -> tuple[list[Destinatario], list[Rechazo]]:
    if not ruta.exists():
        raise ErrorLista(f"No existe el archivo {ruta}.")
    texto = ruta.read_text(encoding="utf-8-sig")
    lineas = texto.splitlines()
    if not lineas:
        return [], []
    separador = ";" if lineas[0].count(";") > lineas[0].count(",") else ","
    lector = csv.DictReader(lineas, delimiter=separador)
    lector.fieldnames = [c.strip().lower() for c in lector.fieldnames or []]
    if "correo" not in lector.fieldnames:
        raise ErrorLista(f"La lista no tiene la columna «correo». Columnas: {', '.join(lector.fieldnames)}.")

    validos: list[Destinatario] = []
    rechazos: list[Rechazo] = []
    vistos: set[str] = set()
    for numero, fila in enumerate(lector, start=2):
        datos = {k: (v or "").strip() for k, v in fila.items() if k}
        correo = datos.get("correo", "").lower()
        if not correo:
            rechazos.append(Rechazo(numero, "", "Fila sin correo."))
            continue
        if not correo_valido(correo):
            rechazos.append(Rechazo(numero, correo, "Correo con formato inválido."))
            continue
        if correo in vistos:
            rechazos.append(Rechazo(numero, correo, "Correo repetido en la lista."))
            continue
        adjunto = None
        if datos.get(columna_adjunto):
            adjunto = (ruta.parent / datos[columna_adjunto]).resolve()
            if not adjunto.exists():
                rechazos.append(Rechazo(numero, correo, f"No existe el adjunto {datos[columna_adjunto]}."))
                continue
        vistos.add(correo)
        datos["correo"] = correo
        validos.append(Destinatario(numero, correo, datos, adjunto))
    return validos, rechazos
