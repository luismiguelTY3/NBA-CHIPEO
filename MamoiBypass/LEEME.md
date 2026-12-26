# Mamoi Bypass 2.4

Elige Personalizado en el centro. Cambia los valores con las barras o escribiendo números. Desmarca Vincular para cambiar el tono sin alterar la velocidad. El acceso Quitar 2.3× restablece la mezcla y aplica la velocidad inversa. Ajusta bajos, medios, agudos, volumen, techo del limitador y calidad OGG. Si desactivas el limitador con ganancias altas puede haber distorsión.

Sube un archivo para procesarlo. Pulsa Volver a procesar para probar otra mezcla sobre la última entrada original. Cada resultado tiene reproductor y descargas. Para los ajustes independientes se requiere FFmpeg con Rubber Band, incluido en la instalación probada de Windows.


Antes de subir una pista, elige el modo. Cada pista conserva el ajuste seleccionado al cargarla.

- **Sin efecto** es la opción inicial. Solo convierte el formato.
- **Quitar 2.3×** recupera el ritmo y tono de pistas aceleradas con el efecto anterior. No recupera frecuencias perdidas, volumen ni detalles descartados por la compresión. No lo uses en pistas a velocidad normal.
- **Aplicar 2.3×** conserva el efecto anterior y su indicador de reproducción.

Se generan WAV y OGG en los tres modos. Límite por entrada de 50 MiB y 8 minutos.



1. Extrae el ZIP completo en una carpeta nueva de Documentos. Si conservas copias .nox del editor anterior, mantén aquella versión para abrirlas. Se identifica el contenido sin depender de la extensión. Admite MP3, WAV, FLAC, M4A, AAC, OGG, Opus, WMA, AIFF, WebM y otros formatos según los decodificadores de FFmpeg. En contenedores multimedia toma la primera pista de audio. No admite listas de reproducción, archivos protegidos ni audio crudo sin información de formato.
2. Abre **INICIAR.cmd**. El iniciador crea un entorno .venv e instala los paquetes. La primera vez necesitas internet y Python 3.12 de 64 bits o posterior con pip. Si falta Python, puedes instalarlo desde [Python para Windows](https://www.python.org/downloads/windows/).
3. Deja abierta la consola. La página se abre en el navegador. Si necesitas entrar manualmente, usa [la dirección local](http://127.0.0.1:5085/). Pulsa Ctrl+C en la consola para cerrar la app.

Si prefieres instalarla manualmente, abre PowerShell en la carpeta donde está app.py.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: -r requirements.txt
.\.venv\Scripts\python.exe app.py
~~~

## Uso

- Selecciona o arrastra tu audio al recuadro de entrada. La conversión comienza de inmediato. Admite pistas de 0,1 segundos a 8 minutos y de hasta 50 MiB. Si arrastras más de una, se procesan en orden.
- En **Registro de sesión** verás la hora, el nombre de la entrada, el estado de cada solicitud, los ajustes aplicados, la duración y el tamaño de ambas salidas. Si hay un error, la cola continúa.
- Pulsa **Descargar OGG** o **Descargar WAV**. Puedes guardar ambos. Los enlaces funcionan solo en la pestaña actual. Descarga las pistas antes de recargar o cerrar la página. Las copias guardadas en tu computadora permanecen allí.
- El nombre de cada par sigue el patrón bypass_1798230673_t85c93.ogg y bypass_1798230673_t85c93.wav. La marca de tiempo en segundos y los seis caracteres finales se generan en cada conversión. El navegador puede añadir un número al descargar más de una vez el mismo archivo. Windows elige el icono según la aplicación predeterminada.

En Aplicar 2.3× el cuadro **Roblox Speed** muestra la velocidad de reproducción correspondiente. Puedes seleccionar el valor para copiarlo.

## Sonido y formatos

El modo Aplicar 2.3× acelera la reproducción a **2.3×**. El tono sube a la vez, aproximadamente **14,42 semitonos**. La ganancia está en **−5 dB** y un limitador de picos actúa sobre la mezcla antes de exportar. En el panel, st significa semitonos.

Una entrada de 84,1 segundos dura aproximadamente 36,57 segundos al salir. El tamaño varía según la duración, la música y el formato. Se conservan las pausas naturales a la nueva velocidad. Los créditos existentes de título, álbum y artista se copian cuando son legibles y el contenedor los admite. Conserva tus originales si necesitas la portada u otras etiquetas.

| Salida | Codificación | Canales | Frecuencia |
|---|---|---|---|
| OGG | Vorbis con tasa nominal de 256 kb/s y tasa efectiva variable | Estéreo | 48 kHz |
| WAV | PCM de 24 bits | Estéreo | 48 kHz |

En modo local el audio se procesa en tu PC. La aplicación usa una carpeta temporal por trabajo y la retira al terminar. Los enlaces de descarga consumen recursos del navegador mientras está abierta la sesión. Si conviertes muchas pistas largas, guarda los resultados y recarga para liberar recursos.

## Linux y macOS

Se recomienda Python 3.12. Para FFmpeg se necesitan los filtros asetrate, aresample y alimiter, y los codificadores pcm_s24le y libvorbis. La app busca una versión compatible en el sistema y en imageio-ffmpeg. En caso necesario, define NOX_FFMPEG con la ruta completa del ejecutable.

~~~sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
~~~

## Despliegue privado con Docker y Caddy

Usa un VPS con Docker, OpenSSL y Caddy 2.10 o posterior en el host. Apunta un dominio al servidor y sustituye audio.example.com en los dos archivos de configuración. Permite el acceso web a Caddy en los puertos 80 y 443. El ejemplo limita el puerto 5085 al host. La app web no incluye un formulario de acceso. Restringe el acceso externo en el proxy.

1. Desde la carpeta de Mamoi Bypass, ejecuta en Bash los siguientes comandos. Si ya existe una instancia de la versión anterior, usa un nombre de contenedor y un puerto de host libres y ajusta el proxy en consecuencia.

~~~bash
docker build --pull -t nox-audio:2 .
umask 077
printf 'NOX_HOSTS=audio.example.com\nNOX_SECRET=%s\n' "$(openssl rand -hex 32)" > "$HOME/nox-auto.env"
docker run -d --name nox-auto --restart unless-stopped \
  --env-file "$HOME/nox-auto.env" -p 127.0.0.1:5085:5085 \
  --memory=2g --cpus=2 --pids-limit=128 --cap-drop=ALL \
  --security-opt=no-new-privileges nox-audio:2
docker logs nox-auto
~~~

2. Genera una contraseña para el sitio con **caddy hash-password**. Copia el bloque de Caddyfile.example en la configuración de Caddy. Sustituye el dominio y el marcador del hash por los datos reales. Conserva la configuración de los demás sitios.
3. Valida y vuelve a cargar la configuración. Ajusta la ruta si corresponde. El nombre de usuario del ejemplo es estudio.

~~~bash
sudo caddy validate --config /etc/caddy/Caddyfile
sudo systemctl reload caddy
curl -u estudio https://audio.example.com/health
~~~

4. Verifica que ok sea true, entra por HTTPS y prueba las descargas. La instancia admite dos conversiones simultáneas. Ajusta los recursos y los límites del proxy a la carga. Comprueba las condiciones del proveedor para conversión de audio y subidas de hasta 51 MiB contando el formulario. Si lo usan terceros, establece límites de acceso y explica dónde se procesa su audio.

## Ayuda y pruebas

- **Puerto ocupado.** Cierra la otra instancia o cambia la variable PORT. El servicio necesita una conexión de bucle local permitida por el equipo.
- **Error de sesión.** Guarda las conversiones terminadas y recarga la página después de reiniciar el servidor.
- **Motor no disponible.** Confirma que tienes Python 3.12 o posterior y los códecs señalados arriba. En Windows puedes volver a instalar los paquetes con las instrucciones manuales.
- **Pruebas.** Desde la carpeta del proyecto ejecuta INICIAR.cmd pruebas en Windows o .venv/bin/python -m unittest discover -s tests -v en Linux. La suite usa tonos sintéticos y el motor de conversión real.

## Estructura

- app.py contiene el servidor Flask y Waitress. La ruta POST /api/convert recibe el campo audio y devuelve una respuesta multipart con los dos archivos. El navegador crea enlaces de descarga locales.
- engine.py comprueba y decodifica la entrada, procesa el audio una vez, calcula la forma de onda y genera los dos formatos.
- templates/index.html, static/style.css y static/studio.js implementan la interfaz, la cola y el registro. Los iconos proceden de Lucide. La licencia está en LICENCIA-ICONOS.txt.
- [Flask con Waitress](https://flask.palletsprojects.com/en/stable/deploying/waitress/) · [Filtros de FFmpeg](https://ffmpeg.org/ffmpeg-filters.html) · [Autenticación de Caddy](https://caddyserver.com/docs/caddyfile/directives/basic_auth) · [Proxy de Caddy](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy)
