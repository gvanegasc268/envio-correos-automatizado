"""Informe de la corrida en CSV, escrito fila por fila.

Si la corrida se interrumpe, lo enviado hasta ese momento queda registrado y la
siguiente corrida no se lo vuelve a mandar a nadie.
"""

from __future__ import annotations

import csv
from collections import Counter
from datetime import datetime
from pathlib import Path

COLUMNAS = ["fecha_hora", "fila", "correo", "nombre", "estado", "intentos", "detalle"]
ENVIADO, FALLIDO, OMITIDO, RECHAZADO, PRUEBA = "enviado", "fallido", "omitido", "rechazado", "prueba"


class Informe:
    def __init__(self, ruta: Path):
        self.ruta = ruta
        self.conteo: Counter[str] = Counter()
        self._enviados = self._leer_enviados()
        ruta.parent.mkdir(parents=True, exist_ok=True)
        nuevo = not ruta.exists()
        self._archivo = ruta.open("a", encoding="utf-8", newline="")
        self._escritor = csv.DictWriter(self._archivo, fieldnames=COLUMNAS)
        if nuevo:
            self._escritor.writeheader()

    def _leer_enviados(self) -> set[str]:
        if not self.ruta.exists():
            return set()
        with self.ruta.open(encoding="utf-8", newline="") as archivo:
            return {f["correo"] for f in csv.DictReader(archivo) if f["estado"] == ENVIADO}

    def ya_enviado(self, correo: str) -> bool:
        return correo in self._enviados

    def registrar(self, fila: int, correo: str, nombre: str, estado: str, intentos: int = 0, detalle: str = "") -> None:
        self._escritor.writerow(
            {
                "fecha_hora": datetime.now().astimezone().isoformat(timespec="seconds"),
                "fila": fila,
                "correo": correo,
                "nombre": nombre,
                "estado": estado,
                "intentos": intentos,
                "detalle": detalle,
            }
        )
        self._archivo.flush()
        self.conteo[estado] += 1
        if estado == ENVIADO:
            self._enviados.add(correo)

    def cerrar(self) -> None:
        self._archivo.close()

    def __enter__(self) -> "Informe":
        return self

    def __exit__(self, *_: object) -> None:
        self.cerrar()
