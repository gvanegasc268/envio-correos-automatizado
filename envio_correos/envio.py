"""Conexión SMTP con reintentos: distingue fallas pasajeras de rechazos definitivos."""

from __future__ import annotations

import smtplib
import socket
import ssl
import time
from collections.abc import Callable
from email.message import EmailMessage

from .config import ConfigSMTP, ErrorConfiguracion


class ErrorPermanente(Exception):
    """El servidor rechazó el correo (5xx o destinatario inexistente). Reintentar no sirve."""


class ErrorTransitorio(Exception):
    """Se agotaron los reintentos de una falla pasajera (desconexión, timeout, 4xx)."""


def es_transitorio(error: Exception) -> bool:
    if isinstance(error, smtplib.SMTPRecipientsRefused):
        return all(400 <= codigo < 500 for codigo, _ in error.recipients.values())
    if isinstance(error, smtplib.SMTPResponseException):
        return 400 <= error.smtp_code < 500
    return isinstance(error, (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, socket.timeout, OSError))


class Enviador:
    """Mantiene una sola conexión para toda la corrida y la reabre si se cae."""

    def __init__(
        self,
        config: ConfigSMTP,
        max_intentos: int = 3,
        espera_base: float = 2.0,
        timeout: float = 30.0,
        fabrica: Callable[..., smtplib.SMTP] | None = None,
        dormir: Callable[[float], None] = time.sleep,
    ):
        self.config = config
        self.max_intentos = max_intentos
        self.espera_base = espera_base
        self.timeout = timeout
        self._fabrica = fabrica
        self._dormir = dormir
        self._smtp: smtplib.SMTP | None = None

    def __enter__(self) -> "Enviador":
        self.conectar()
        return self

    def __exit__(self, *_: object) -> None:
        self.cerrar()

    def conectar(self) -> None:
        c = self.config
        contexto = ssl.create_default_context()
        if self._fabrica:
            smtp = self._fabrica(c.host, c.puerto, timeout=self.timeout)
        elif c.seguridad == "ssl":
            smtp = smtplib.SMTP_SSL(c.host, c.puerto, timeout=self.timeout, context=contexto)
        else:
            smtp = smtplib.SMTP(c.host, c.puerto, timeout=self.timeout)
        try:
            smtp.ehlo()
            if c.seguridad == "starttls":
                smtp.starttls(context=contexto)
                smtp.ehlo()
            if c.usuario and c.clave:
                smtp.login(c.usuario, c.clave)
        except smtplib.SMTPAuthenticationError as error:
            smtp.close()
            raise ErrorConfiguracion(
                "El servidor rechazó el usuario o la clave. En Gmail se usa una contraseña de aplicación."
            ) from error
        self._smtp = smtp

    def cerrar(self) -> None:
        if self._smtp is None:
            return
        try:
            self._smtp.quit()
        except (smtplib.SMTPException, OSError):
            self._smtp.close()
        self._smtp = None

    def enviar(self, mensaje: EmailMessage) -> int:
        """Envía el mensaje y devuelve el número de intentos que tomó."""
        for intento in range(1, self.max_intentos + 1):
            try:
                if self._smtp is None:
                    self.conectar()
                self._smtp.send_message(mensaje)
                return intento
            except ErrorConfiguracion:
                raise
            except Exception as error:  # noqa: BLE001 - se clasifica abajo
                if not es_transitorio(error):
                    raise ErrorPermanente(str(error)) from error
                self.cerrar()
                if intento == self.max_intentos:
                    raise ErrorTransitorio(f"{type(error).__name__}: {error}") from error
                self._dormir(self.espera_base * 2 ** (intento - 1))
        raise AssertionError("inalcanzable")
