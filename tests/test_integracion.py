"""Corrida completa contra un servidor SMTP real que escucha en localhost."""

import csv
import email
from email import policy

from envio_correos.cli import main

from .conftest import LISTA

ARGUMENTOS = [
    "--destinatarios", str(LISTA),
    "--asunto", "Tu entrada para {{ evento }}",
    "--dato", "evento=Encuentro de Datos 2027",
    "--dato", "fecha=jueves 18 de febrero de 2027",
    "--dato", "lugar=Auditorio principal",
    "--pausa", "0",
]


def informe(ruta):
    with ruta.open(encoding="utf-8", newline="") as archivo:
        return list(csv.DictReader(archivo))


def test_envia_a_todos_y_no_repite_en_la_segunda_corrida(tmp_path, entorno_smtp):
    buzon, _ = entorno_smtp
    salida = tmp_path / "salida"
    env_inexistente = str(tmp_path / "sin.env")

    assert main([*ARGUMENTOS, "--enviar", "--salida", str(salida), "--env", env_inexistente]) == 0
    assert len(buzon.sobres) == 6
    recibido = email.message_from_bytes(buzon.sobres[0].content, policy=policy.default)
    assert recibido["Subject"] == "Tu entrada para Encuentro de Datos 2027"
    assert [p.get_filename() for p in recibido.iter_attachments()] == ["EVT-8QZVA-9DYEE.png"]

    filas = informe(salida / "informe_envios.csv")
    assert sorted(f["estado"] for f in filas) == ["enviado"] * 6 + ["rechazado"]

    assert main([*ARGUMENTOS, "--enviar", "--salida", str(salida), "--env", env_inexistente]) == 0
    assert len(buzon.sobres) == 6, "la segunda corrida no debe reenviar"
    segunda = informe(salida / "informe_envios.csv")[7:]
    assert sorted(f["estado"] for f in segunda) == ["omitido"] * 6 + ["rechazado"]


def test_modo_prueba_no_se_conecta(tmp_path, entorno_smtp):
    buzon, _ = entorno_smtp
    salida = tmp_path / "salida"

    assert main([*ARGUMENTOS, "--salida", str(salida), "--env", str(tmp_path / "sin.env")]) == 0

    assert buzon.sobres == []
    previas = sorted((salida / "vista_previa").glob("*.eml"))
    assert len(previas) == 6
    html = (salida / "vista_previa" / "001-laura.gomez@example.com.html").read_text(encoding="utf-8")
    assert 'src="img/EVT-8QZVA-9DYEE.png"' in html


def test_dato_faltante_no_envia_nada(tmp_path, entorno_smtp):
    buzon, _ = entorno_smtp
    sin_lugar = ARGUMENTOS[:8] + ARGUMENTOS[10:]
    assert "lugar=Auditorio principal" not in sin_lugar
    codigo = main([*sin_lugar, "--enviar", "--salida", str(tmp_path), "--env", str(tmp_path / "sin.env")])
    assert codigo == 2
    assert buzon.sobres == []
