# Envío automatizado de correos personalizados

![pruebas](https://github.com/gvanegasc268/envio-correos-automatizado/actions/workflows/pruebas.yml/badge.svg)

Envía correos personalizados a una lista (CSV), cada uno con su propio adjunto (por ejemplo, el QR de una entrada), y deja un informe de entrega fila por fila. Está pensado para envíos reales: valida antes de enviar, reintenta lo que vale la pena reintentar y nunca le manda dos veces el mismo correo a la misma persona.

<img src="docs/img/correo.png" width="480" alt="Correo generado para un destinatario">

## Flujo

```
destinatarios.csv ──► validación ──► plantilla (Jinja2) ──► vista previa (.eml/.html)   modo prueba (por defecto)
                         │                                   └─► SMTP con reintentos ─► informe_envios.csv   con --enviar
                         └─► rechazados al informe (correo inválido, repetido, sin adjunto)
```

## Decisiones de diseño

| Riesgo en un envío masivo | Cómo se controla |
|---|---|
| Enviar por error a toda la lista | El modo por defecto es de **prueba**: arma cada correo y lo guarda como `.eml` y `.html`, sin conectarse a ningún servidor. Solo envía con `--enviar` |
| Correo con «Hola ,» porque faltaba un dato | Plantillas con `StrictUndefined`: **todos** los correos se arman antes de enviar el primero; si a uno le falta un dato, la corrida se detiene sin haber mandado nada |
| Reenviar a quien ya recibió si la corrida se cae a la mitad | El informe se escribe fila por fila; la siguiente corrida lee los `enviado` y los marca como `omitido` |
| Una caída de red tumba todo el envío | Reintentos con espera exponencial (2 s, 4 s…) y reconexión, solo para fallas pasajeras: desconexión, timeout y respuestas `4xx` |
| Reintentar algo que nunca va a funcionar | Los rechazos definitivos (`5xx`, buzón inexistente) se registran como `fallido` al primer intento |
| Credenciales malas | Se detecta en la conexión y detiene la corrida con un mensaje claro |
| Bloqueo del proveedor por volumen | Una sola conexión SMTP para toda la corrida, `--pausa` entre correos y `--limite` por corrida |
| Datos del destinatario que rompen el HTML | Autoescape de Jinja2 en la plantilla HTML |
| Imagen bloqueada por el cliente de correo | El QR va incrustado en el cuerpo (`cid:`) **y** como adjunto; además hay versión en texto plano |

## Uso

```bash
pip install -r requirements.txt
cp .env.ejemplo .env    # servidor SMTP y remitente; el .env no se sube al repositorio

# 1. Modo prueba: arma los correos y deja la vista previa en salida/vista_previa/
python -m envio_correos --destinatarios datos/destinatarios_ejemplo.csv \
    --asunto "Tu entrada para {{ evento }}" \
    --dato "evento=Encuentro de Datos 2027" \
    --dato "fecha=jueves 18 de febrero de 2027, 8:00 a. m." \
    --dato "lugar=Auditorio principal, Bogotá"

# 2. Envío real (mismos argumentos + --enviar)
python -m envio_correos ... --enviar --pausa 1
```

Salida del envío sobre la lista de ejemplo, que trae a propósito un correo mal escrito:

```
Modo: ENVÍO
Destinatarios válidos: 6 · rechazados: 1
  1/6 laura.gomez@example.com
  ...
  6/6 santiago.mora@example.com
Resumen: enviado: 6 · rechazado: 1
```

Al correrlo otra vez con la misma lista:

```
Resumen: omitido: 6 · rechazado: 1
```

`salida/informe_envios.csv`:

| fecha_hora | fila | correo | estado | intentos | detalle |
|---|---|---|---|---|---|
| 2026-12-11T20:23:21-05:00 | 8 | mateo.vargas@example | rechazado | 0 | Correo con formato inválido. |
| 2026-12-11T20:23:21-05:00 | 2 | laura.gomez@example.com | enviado | 1 | |
| 2026-12-11T20:23:21-05:00 | 3 | andres.rios@example.com | enviado | 1 | |
| … | | | | | |

El código de salida es `0` si todo salió, `1` si hubo fallidos y `2` si la corrida no pudo empezar (configuración, lista o plantilla). Así se puede programar en un cron o en un orquestador y alertar sobre el resultado.

## Lista de destinatarios

Un CSV (`,` o `;`) con al menos la columna `correo`. Cada columna queda disponible en la plantilla: `{{ nombre }}`, `{{ codigo }}`, `{{ ciudad }}`… La columna `archivo_qr` indica el adjunto de cada persona, con ruta relativa al CSV.

Es exactamente la salida de [generador-codigos-qr](https://github.com/gvanegasc268/generador-codigos-qr): un código único y un QR por persona, listos para enviar.

## Plantillas

`plantillas/<nombre>.html` y `plantillas/<nombre>.txt`. El HTML usa tablas y estilos en línea, que es lo que respetan Gmail, Outlook y los clientes móviles.

## Estructura

```
envio_correos/
  config.py         configuración SMTP desde el entorno o .env
  destinatarios.py  lectura y validación de la lista
  mensaje.py        plantillas Jinja2 y armado MIME (texto, HTML, imagen incrustada, adjunto)
  envio.py          conexión SMTP, clasificación de errores y reintentos
  informe.py        informe CSV incremental e idempotencia entre corridas
  cli.py            orquestación y modo prueba
plantillas/         invitacion.html, invitacion.txt
tests/              pytest, incluida una corrida contra un servidor SMTP real (aiosmtpd)
```

## Pruebas

```bash
pip install -r requirements-dev.txt
python -m pytest -q tests
```

27 pruebas: validación de la lista, estructura MIME del correo, escape de HTML, clasificación de errores SMTP, reintentos con espera exponencial y una corrida completa contra un servidor SMTP real en `localhost`, que comprueba que la segunda corrida no reenvía nada.

---

Gonzalo Vanegas · [gvanegasc268.github.io](https://gvanegasc268.github.io)
