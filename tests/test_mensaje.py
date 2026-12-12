import pytest

from envio_correos import destinatarios as dst
from envio_correos.cli import CARPETA_PLANTILLAS
from envio_correos.config import ConfigSMTP
from envio_correos.mensaje import ErrorPlantilla, Plantilla, construir

from .conftest import LISTA

CONFIG = ConfigSMTP("localhost", 25, "ninguna", None, None, "Encuentro de Datos <eventos@example.com>")
COMUNES = {"evento": "Encuentro de Datos 2027", "fecha": "jueves 18 de febrero de 2027", "lugar": "Auditorio principal"}


def primero():
    validos, _ = dst.leer(LISTA)
    return validos[0]


def test_correo_completo_con_qr_incrustado_y_adjunto():
    destinatario = primero()
    plantilla = Plantilla(CARPETA_PLANTILLAS, "invitacion", "Tu entrada para {{ evento }}, {{ nombre }}")

    mensaje = construir(destinatario, plantilla, CONFIG, COMUNES)

    assert mensaje["Subject"] == "Tu entrada para Encuentro de Datos 2027, Laura Gómez"
    assert "laura.gomez@example.com" in mensaje["To"]
    texto = mensaje.get_body(preferencelist=("plain",)).get_content()
    html = mensaje.get_body(preferencelist=("html",)).get_content()
    assert "EVT-8QZVA-9DYEE" in texto and "EVT-8QZVA-9DYEE" in html

    partes = {p.get_content_type(): p for p in mensaje.walk()}
    assert {"text/plain", "text/html", "image/png", "multipart/related", "multipart/mixed"} <= set(partes)
    incrustada = next(p for p in mensaje.walk() if p.get_content_type() == "image/png" and p["Content-ID"])
    assert f'cid:{incrustada["Content-ID"][1:-1]}' in html
    adjuntos = [p.get_filename() for p in mensaje.iter_attachments()]
    assert adjuntos == ["EVT-8QZVA-9DYEE.png"]


def test_escapa_html_en_los_datos():
    destinatario = dst.Destinatario(2, "x@example.com", {"nombre": "<script>", "codigo": "EVT-1"}, None)
    plantilla = Plantilla(CARPETA_PLANTILLAS, "invitacion", "Hola")
    html = construir(destinatario, plantilla, CONFIG, COMUNES).get_body(preferencelist=("html",)).get_content()
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_falta_un_dato_falla_antes_de_enviar():
    plantilla = Plantilla(CARPETA_PLANTILLAS, "invitacion", "Hola")
    with pytest.raises(ErrorPlantilla):
        construir(primero(), plantilla, CONFIG, {"evento": "Sin fecha ni lugar"})
