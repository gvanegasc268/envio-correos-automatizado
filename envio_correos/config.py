"""Configuración del servidor SMTP, leída del entorno o de un archivo .env local."""

from __future__ import annotations

import os
from dataclasses import dataclass
from email.utils import parseaddr
from pathlib import Path

SEGURIDADES = ("starttls", "ssl", "ninguna")


class ErrorConfiguracion(ValueError):
    """Falta un dato de configuración o no es válido. Detiene la corrida completa."""


@dataclass(frozen=True)
class ConfigSMTP:
    host: str
    puerto: int
    seguridad: str
    usuario: str | None
    clave: str | None
    remitente: str
    responder_a: str | None = None

    @property
    def correo_remitente(self) -> str:
        return parseaddr(self.remitente)[1]


def cargar_env(ruta: Path = Path(".env")) -> None:
    """Carga variables CLAVE=valor sin pisar las que ya existen en el entorno."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


def desde_entorno() -> ConfigSMTP:
    def requerido(nombre: str) -> str:
        valor = os.environ.get(nombre, "").strip()
        if not valor:
            raise ErrorConfiguracion(f"Falta la variable {nombre}. Revise .env.ejemplo.")
        return valor

    seguridad = os.environ.get("SMTP_SEGURIDAD", "starttls").strip().lower()
    if seguridad not in SEGURIDADES:
        raise ErrorConfiguracion(f"SMTP_SEGURIDAD debe ser una de: {', '.join(SEGURIDADES)}.")
    puerto_defecto = {"starttls": "587", "ssl": "465", "ninguna": "25"}[seguridad]
    try:
        puerto = int(os.environ.get("SMTP_PUERTO", puerto_defecto))
    except ValueError as error:
        raise ErrorConfiguracion("SMTP_PUERTO debe ser un número.") from error

    remitente = requerido("REMITENTE")
    if "@" not in parseaddr(remitente)[1]:
        raise ErrorConfiguracion("REMITENTE debe tener la forma «Nombre <correo@dominio>».")

    return ConfigSMTP(
        host=requerido("SMTP_HOST"),
        puerto=puerto,
        seguridad=seguridad,
        usuario=os.environ.get("SMTP_USUARIO") or None,
        clave=os.environ.get("SMTP_CLAVE") or None,
        remitente=remitente,
        responder_a=os.environ.get("RESPONDER_A") or None,
    )
