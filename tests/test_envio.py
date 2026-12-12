import smtplib
from email.message import EmailMessage

import pytest

from envio_correos.config import ConfigSMTP, ErrorConfiguracion
from envio_correos.envio import Enviador, ErrorPermanente, ErrorTransitorio, es_transitorio

CONFIG = ConfigSMTP("smtp.example.com", 587, "ninguna", "usuario", "clave", "Yo <yo@example.com>")


class SMTPFalso:
    """Imita smtplib.SMTP y falla según un guion."""

    conexiones = 0

    def __init__(self, guion):
        self.guion = list(guion)

    def __call__(self, host, puerto, timeout):
        SMTPFalso.conexiones += 1
        return self

    def ehlo(self): ...
    def starttls(self, context): ...
    def quit(self): ...
    def close(self): ...

    def login(self, usuario, clave):
        if self.guion and self.guion[0] == "auth":
            raise smtplib.SMTPAuthenticationError(535, b"bad credentials")

    def send_message(self, mensaje):
        paso = self.guion.pop(0) if self.guion else "ok"
        if isinstance(paso, Exception):
            raise paso


def mensaje():
    m = EmailMessage()
    m["To"] = "a@example.com"
    m.set_content("hola")
    return m


def enviador(guion, esperas):
    SMTPFalso.conexiones = 0
    return Enviador(CONFIG, max_intentos=3, espera_base=2, fabrica=SMTPFalso(guion), dormir=esperas.append)


def test_reintenta_desconexion_con_espera_exponencial_y_reconecta():
    esperas = []
    with enviador([smtplib.SMTPServerDisconnected("caída"), smtplib.SMTPResponseException(451, b"try again later")], esperas) as e:
        assert e.enviar(mensaje()) == 3
    assert esperas == [2, 4]
    assert SMTPFalso.conexiones == 3


def test_rechazo_permanente_no_se_reintenta():
    esperas = []
    rechazo = smtplib.SMTPRecipientsRefused({"a@example.com": (550, b"no such user")})
    with enviador([rechazo], esperas) as e, pytest.raises(ErrorPermanente):
        e.enviar(mensaje())
    assert esperas == []


def test_agota_reintentos():
    esperas = []
    fallas = [smtplib.SMTPServerDisconnected("caída")] * 3
    with enviador(fallas, esperas) as e, pytest.raises(ErrorTransitorio):
        e.enviar(mensaje())
    assert esperas == [2, 4]


def test_credenciales_malas_detienen_todo():
    with pytest.raises(ErrorConfiguracion):
        enviador(["auth"], []).conectar()


@pytest.mark.parametrize(
    "error, esperado",
    [
        (smtplib.SMTPResponseException(421, b"service not available"), True),
        (smtplib.SMTPResponseException(554, b"rejected"), False),
        (smtplib.SMTPRecipientsRefused({"a": (450, b"mailbox busy")}), True),
        (smtplib.SMTPRecipientsRefused({"a": (550, b"no such user")}), False),
        (TimeoutError(), True),
        (ValueError(), False),
    ],
)
def test_clasificacion_de_errores(error, esperado):
    assert es_transitorio(error) is esperado
