import pytest

from envio_correos import destinatarios as dst

from .conftest import LISTA


def test_lista_de_ejemplo():
    validos, rechazos = dst.leer(LISTA)
    assert len(validos) == 6
    assert [(r.fila, r.motivo) for r in rechazos] == [(8, "Correo con formato inválido.")]
    assert all(d.adjunto and d.adjunto.exists() for d in validos)


def test_detecta_repetidos_vacios_y_adjuntos_faltantes(tmp_path):
    lista = tmp_path / "lista.csv"
    lista.write_text(
        "Nombre;Correo;archivo_qr\n"
        "Ana;ANA@example.com;\n"
        "Ana bis;ana@example.com;\n"
        "Sin correo;;\n"
        "Luis;luis@example.com;no_existe.png\n",
        encoding="utf-8",
    )
    validos, rechazos = dst.leer(lista)
    assert [d.correo for d in validos] == ["ana@example.com"]
    assert [r.motivo for r in rechazos] == [
        "Correo repetido en la lista.",
        "Fila sin correo.",
        "No existe el adjunto no_existe.png.",
    ]


@pytest.mark.parametrize("correo", ["a@b.co", "nombre.apellido+tag@dominio.com.co", "o'neil@example.org"])
def test_correos_validos(correo):
    assert dst.correo_valido(correo)


@pytest.mark.parametrize("correo", ["sin-arroba.com", "a@b", "a b@c.com", "a@b..com", "@example.com"])
def test_correos_invalidos(correo):
    assert not dst.correo_valido(correo)


def test_lista_sin_columna_correo(tmp_path):
    lista = tmp_path / "lista.csv"
    lista.write_text("nombre,email\nAna,ana@example.com\n", encoding="utf-8")
    with pytest.raises(dst.ErrorLista):
        dst.leer(lista)
