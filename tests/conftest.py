import socket
from pathlib import Path

import pytest
from aiosmtpd.controller import Controller

RAIZ = Path(__file__).parents[1]
LISTA = RAIZ / "datos" / "destinatarios_ejemplo.csv"


class Buzon:
    """Servidor SMTP de verdad (aiosmtpd) que guarda lo que recibe."""

    def __init__(self):
        self.sobres = []

    async def handle_DATA(self, server, session, envelope):
        self.sobres.append(envelope)
        return "250 OK"


def puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def servidor_smtp():
    buzon = Buzon()
    controlador = Controller(buzon, hostname="127.0.0.1", port=puerto_libre())
    controlador.start()
    yield buzon, controlador.port
    controlador.stop()


@pytest.fixture
def entorno_smtp(monkeypatch, servidor_smtp):
    _, puerto = servidor_smtp
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("SMTP_PUERTO", str(puerto))
    monkeypatch.setenv("SMTP_SEGURIDAD", "ninguna")
    monkeypatch.setenv("REMITENTE", "Encuentro de Datos <eventos@example.com>")
    for variable in ("SMTP_USUARIO", "SMTP_CLAVE", "RESPONDER_A"):
        monkeypatch.delenv(variable, raising=False)
    return servidor_smtp
