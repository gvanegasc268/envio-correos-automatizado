"""Arma cada correo: texto plano, HTML y el QR incrustado y adjunto."""

from __future__ import annotations

import mimetypes
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, TemplateError, select_autoescape

from .config import ConfigSMTP
from .destinatarios import Destinatario


class ErrorPlantilla(ValueError):
    """La plantilla no se pudo llenar con los datos de un destinatario."""


class Plantilla:
    """Plantilla de correo: ``<nombre>.html`` y ``<nombre>.txt`` en la misma carpeta.

    Usa ``StrictUndefined``: si a un destinatario le falta un dato que la plantilla
    usa, falla antes de enviar en lugar de mandar un «Hola ,».
    """

    def __init__(self, carpeta: Path, nombre: str, asunto: str):
        entorno = Environment(
            loader=FileSystemLoader(carpeta),
            autoescape=select_autoescape(["html"]),
            undefined=StrictUndefined,
            keep_trailing_newline=True,
        )
        try:
            self._html = entorno.get_template(f"{nombre}.html")
            self._texto = entorno.get_template(f"{nombre}.txt")
        except TemplateError as error:
            raise ErrorPlantilla(f"No se encontró la plantilla «{nombre}» en {carpeta}: {error}") from error
        self._asunto = entorno.from_string(asunto)

    def llenar(self, datos: dict[str, str]) -> tuple[str, str, str]:
        try:
            return self._asunto.render(datos).strip(), self._texto.render(datos), self._html.render(datos)
        except TemplateError as error:
            raise ErrorPlantilla(f"Falta un dato para la plantilla: {error}") from error


def construir(
    destinatario: Destinatario,
    plantilla: Plantilla,
    config: ConfigSMTP,
    datos_comunes: dict[str, str],
) -> EmailMessage:
    id_imagen = make_msgid(domain="qr.local") if destinatario.adjunto else None
    datos = {**datos_comunes, **destinatario.datos, "qr_cid": id_imagen[1:-1] if id_imagen else ""}
    asunto, texto, html = plantilla.llenar(datos)

    mensaje = EmailMessage()
    mensaje["From"] = config.remitente
    mensaje["To"] = formataddr((destinatario.nombre, destinatario.correo))
    mensaje["Subject"] = asunto
    mensaje["Date"] = formatdate(localtime=True)
    mensaje["Message-ID"] = make_msgid(domain=config.correo_remitente.split("@")[-1])
    if config.responder_a:
        mensaje["Reply-To"] = config.responder_a
    mensaje.set_content(texto)
    mensaje.add_alternative(html, subtype="html")

    if destinatario.adjunto:
        contenido = destinatario.adjunto.read_bytes()
        tipo, _ = mimetypes.guess_type(destinatario.adjunto.name)
        principal, secundario = (tipo or "application/octet-stream").split("/")
        # Incrustado en el HTML (se ve en el cuerpo) y adjunto (se puede descargar o imprimir).
        mensaje.get_payload()[1].add_related(contenido, principal, secundario, cid=id_imagen)
        mensaje.add_attachment(contenido, principal, secundario, filename=destinatario.adjunto.name)
    return mensaje
