# Monitor de Cámaras IP RTSP para Linux

Sistema de visualización de cámaras IP en una cuadrícula con soporte para equipos de bajos recursos y operación continua 24/7.

## Tabla de Contenidos

1. [Descripción General](#descripción-general)
2. [Decisiones de Diseño](#decisiones-de-diseño)
3. [Arquitectura](#arquitectura)
4. [Stack Tecnológico](#stack-tecnológico)
5. [Estructura del Proyecto](#estructura-del-proyecto)
6. [Instalación](#instalación)
7. [Configuración](#configuración)
8. [Ejecución](#ejecución)
9. [Autostart en Servidor sin Monitor](#autostart-en-servidor-sin-monitor)
10. [Controles](#controles)
11. [Optimización de Rendimiento](#optimización-de-rendimiento)
12. [Reconnection y Tolerancia a Fallos](#reconnection-y-tolerancia-a-fallos)
13. [Diagnóstico](#diagnóstico)
14. [Problemas Comunes](#problemas-comunes)

---

## Descripción General

Sistema de monitoreo de cámaras IP que muestra múltiples flujos RTSP en una cuadrícula. Diseñado específicamente para:

- **Equipos de bajos recursos**: CPUs antiguas sin soporte para instrucciones modernas (SSE4, AVX)
- **Operación continua 24/7**: Sin memory leaks, reconexión automática, bajo consumo
- **Servidorheadless**: Funciona en Ubuntu Server con inicio automático en tty1

---

## Decisiones de Diseño

### PyQt5 en lugar de PySide6

**Decisión**: Usar PyQt5 en lugar de PySide6.

**Justificación**: PySide6 versión 6.5+ requiere CPU con soporte para instrucciones SSE4.2. Muchos equipos antiguos (Pentium E, Core 2 Duo, procesadores Intel de generación anterior al 2010) no disponen de estas instrucciones. PyQt5 tiene una API prácticamente idéntica y funciona en cualquier CPU con SSE2.

```python
# PySide6 >= 6.5 requiere SSE4.2 - INCOMPATIBLE con CPUs antiguas
# PyQt5 funciona con SSE2 mínimo - COMPATIBLE
from PyQt5 import QtWidgets
```

### PyAV en lugar de python-vlc

**Decisión**: Usar PyAV (binding oficial de ffmpeg) en lugar de python-vlc.

**Justificación**: VLC en Ubuntu viene compilado con `--disable-live555`, lo que significa que el módulo RTSP nativo está deshabilitado. Esto causa problemas con autenticación RTSP Digest, que es el método de autenticación estándar en equipos Dahua y muchos otros fabricantes de NVR/cámaras. ffmpeg/PyAV maneja Digest correctamente de forma nativa.

```python
# VLC de Ubuntu no maneja RTSP Digest correctamente
# PyAV usa ffmpeg que sí lo maneja
import av
container = av.open(url, options={"rtsp_transport": "tcp"})
```

### numpy del sistema (apt) en lugar de pip

**Decisión**: Instalar numpy desde apt en lugar de pip.

**Justificación**: Los wheels precompilados de numpy en PyPI a partir de la versión 1.22 están compilados con flags `-msse4.2`, lo que los hace incompatibles con CPUs que solo soportan SSE2/SSE3. La versión de numpy disponible en apt está compilada para el target x86_64 base sin instrucciones avanzadas, siendo compatible con cualquier CPU de 64 bits.

```bash
# INCORRECTO - wheel requiere SSE4
pip install numpy

# CORRECTO - paquete del sistema compatible con SSE2
sudo apt install python3-numpy
```

### Solo streams visibles activos

**Decisión**: Solo abrir streams RTSP de las cámaras visibles en pantalla.

**Justificación**: En un sistema con 16+ cámaras, abrir todos los streams simultáneamente consume recursos innecesarios. Dado que el usuario solo puede ver 4 cámaras a la vez (cuadrícula 2x2), tiene sentido económico de recursos abrir solo los streams activos. Al cambiar de página, se cierran los streams anteriores y se abren los nuevos.

**Beneficio**: Reduce uso de CPU, red y memoria proporcionalmente al número de cámaras.

### Substream (subtype=1) en lugar de mainstream

**Decisión**: Usar el substream de las cámaras en lugar del mainstream.

**Justificación**: El substream (generalmente 640x480 o 1280x720 a 15fps) está diseñado para visualización remota y consume significativamente menos ancho de banda y CPU que el mainstream (1080p+ a 25-30fps). Para monitoreo en vivo, la calidad del substream es más que suficiente.

```python
# URL con subtype=1 (substream)
rtsp://user:pass@ip:554/cam/realmonitor?channel=1&subtype=1
```

### TCP como transporte RTSP

**Decisión**: Usar TCP como protocolo de transporte RTSP.

**Justificación**: UDP es sensible a pérdida de paquetes en redes congestionadas o con problemas. TCP garantiza entrega ordenada y confiable. Para streams de vigilancia donde cada frame importa, la небольшая latencia adicional de TCP es un compromiso aceptable.

```python
options = {"rtsp_transport": "tcp"}
```

### Hilos separados por cámara

**Decisión**: Cada cámara corre en su propio hilo (QThread).

**Justificación**: Las operaciones de red y decodificación de video son bloqueantes. Si todas las cámaras compartieran un solo hilo, el bloqueo en una cámara afectaría a las demás. Tener hilos separados asegura aislamiento de fallos y permite que las reconexiones de una cámara no afecten a las otras.

### Backoff exponencial para reconexión

**Decisión**: Tiempo de reconexión comienza en 3 segundos y crece hasta 30 segundos máximo.

**Justificación**: Reconectar inmediatamente tras un fallo puede causar tormentas de reconexión si el problema es de red o del servidor. El backoff exponencial reduce la carga sobre el servidor NVR durante problemas de conectividad y evita consumo innecesario de recursos.

```python
retry_delay = 3.0  # inicio
retry_delay = min(retry_delay * 1.5, max_delay)  # crecimiento
max_delay = 30.0   # máximo
```

---

## Arquitectura

```
┌─────────────────────────────────────────────────────────────┐
│                        main.py                              │
│                    (Entry Point)                            │
└──────────────────────────┬──────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                      MainWindow                             │
│  ┌─────────────────────────────────────────────────────┐   │
│  │                  CameraWidget[0..n]                  │   │
│  │  ┌─────────┐  ┌─────────┐  ┌─────────┐  ┌─────────┐ │   │
│  │  │  Cam 1  │  │  Cam 2  │  │  Cam 3  │  │  Cam 4  │ │   │
│  │  │Player   │  │Player   │  │Player   │  │Player   │ │   │
│  │  │Thread   │  │Thread   │  │Thread   │  │Thread   │ │   │
│  │  └────┬────┘  └────┬────┘  └────┬────┘  └────┬────┘ │   │
│  └───────┼────────────┼────────────┼────────────┼──────┘   │
│          │            │            │            │           │
│          └────────────┴─────┬──────┴────────────┘           │
│                             │                               │
│                        PyAV/ffmpeg                          │
│                        (RTSP Decode)                        │
└─────────────────────────────┬───────────────────────────────┘
                              │
                    ┌─────────┴─────────┐
                    │      NVR/Cámaras   │
                    │   (RTSP Stream)   │
                    └───────────────────┘
```

### Flujo de datos

1. **Configuración**: `config.json` → `config.py` → `MainWindow`
2. **Inicialización**: `MainWindow` crea `CameraWidget` para cada cámara
3. **Visibilidad**: Solo las cámaras de la página actual tienen su stream activo
4. **Decodificación**: `CameraStreamThread` usa PyAV para abrir y decodificar el stream RTSP
5. **Display**: Frames decodificados se envían vía señales Qt al hilo GUI
6. **UI**: `CameraWidget` convierte el frame a QImage y lo muestra

---

## Stack Tecnológico

| Componente | Tecnología | Versión | Justificación |
|------------|------------|---------|---------------|
| Lenguaje | Python | 3.10+ | Runtime principal |
| GUI | PyQt5 | 5.15+ | Compatible con CPUs sin SSE4 |
| Video | PyAV | 11.0+ | Binding oficial de ffmpeg, soporta RTSP Digest |
| Arrays | numpy | del sistema | Compilado para SSE2 (no requiere SSE4) |
| Video | ffmpeg/libav | sistema | Decodificación de streams RTSP |
| Display | Xorg | sistema | Servidor X para GUI |
| Gestor de ventanas | Openbox | opcional | Ligero, para autostart |

### Hardware probado

| Componente | Especificación | Relevancia |
|------------|----------------|------------|
| CPU | Intel Pentium E5700 | Solo SSE2/SSE3, sin SSE4 |
| RAM | 4GB | Limitado, requiere optimización |
| GPU | Intel 4 Series | Integrada, sin aceleración por hardware |
| OS | Ubuntu Server 24.04 LTS | Servidorheadless |

---

## Estructura del Proyecto

```
project/
├── main.py           # Punto de entrada, crea QApplication y MainWindow
├── config.py         # Utilidades de configuración (carga JSON, construcción de URLs)
├── config.json       # Configuración de cámaras y credenciales
├── player.py         # CameraPlayer (máquina de estados) + CameraStreamThread (hilo)
├── ui.py             # CameraWidget (video individual) + MainWindow (cuadrícula)
├── requirements.txt  # Dependencias Python
└── venv/             # Entorno virtual con --system-site-packages
```

### main.py

Punto de entrada minimalista. Crea la aplicación Qt y la ventana principal en modo fullscreen.

### config.py

Provee funciones utilitarias:
- `load_config()`: Carga y parsea config.json
- `get_cameras()`: Retorna lista de cámaras configuradas
- `get_pages_count()`: Calcula paginación
- `build_rtsp_url()`: Construye URL RTSP con credenciales

### player.py

Contiene dos clases principales:

**CameraPlayer**: Administra el estado del stream y coordina el hilo.
- Estados: PLAYING, CONNECTING, ERROR, DISCONNECTED
- Emite señales: state_changed, frame_ready

**CameraStreamThread**: Hilo que maneja la conexión RTSP real.
- Abre stream con PyAV
- Decodifica frames en BGR24
- Implementa reconexión con backoff exponencial

### ui.py

**CameraWidget**: Widget individual para una cámara.
- QLabel para mostrar video
- Barra inferior con nombre y estado
- Maneja señales del player

**MainWindow**: Ventana principal.
- Cuadrícula 2x2 con paginación
- Selección de cámara con marco verde
- Controles de teclado
- Modo fullscreen

---

## Instalación

### 1. Dependencias del sistema

```bash
sudo apt update
sudo apt install -y \
    python3 \
    python3-venv \
    python3-pip \
    python3-numpy \
    libavformat-dev \
    libavcodec-dev \
    libavdevice-dev \
    libavutil-dev \
    libswscale-dev \
    ffmpeg \
    libxcb-xinerama0 \
    libxcb-cursor0 \
    xorg \
    openbox
```

**Nota**: `python3-numpy` es crítico - la versión de pip requiere SSE4.

### 2. Entorno virtual

```bash
cd /ruta/al/proyecto
python3 -m venv venv --system-site-packages
source venv/bin/activate
pip install --upgrade pip
pip install PyQt5 av
```

**Importante**: El flag `--system-site-packages` permite que el venv use numpy instalado por apt.

### 3. Verificar stream con ffmpeg

Antes de ejecutar la aplicación, verificar que el stream funciona:

```bash
timeout 10 ffmpeg -rtsp_transport tcp \
    -i "rtsp://usuario:%40password@192.168.1.100:554/cam/realmonitor?channel=1&subtype=1" \
    -t 5 -f null - 2>&1 | tail -5
```

Si se ven frames decodificándose, la configuración es correcta.

---

## Configuración

Editar `config.json`:

```json
{
  "credentials": {
    "username": "USUARIO",
    "password": "PASSWORD",
    "ip": "192.168.1.100",
    "port": 554
  },
  "cameras": [
    {"id": 1, "name": "Canal 01", "url": "rtsp://..."},
    {"id": 2, "name": "Canal 02", "url": "rtsp://..."}
  ]
}
```

### URL de las cámaras

Formato Dahua estándar:
```
rtsp://usuario:password@ip:554/cam/realmonitor?channel=X&subtype=Y
```

Parámetros:
- `channel`: Número de canal en el NVR (1-16 típicamente)
- `subtype`: 0 = mainstream, 1 = substream (recomendado)

### Caracteres especiales en password

Caracteres como `@`, `:`, `/` deben estar URL-encoded:
- `@` → `%40`
- `:` → `%3A`
- `/` → `%2F`

---

## Ejecución

```bash
source venv/bin/activate
python3 main.py
```

La aplicación inicia en modo fullscreen mostrando la primera página de cámaras.

---

## Autostart en Servidor sin Monitor

Para que la aplicación arranque automáticamente al encender el servidor (sin login manual):

### Opción A: .xinitrc (simple)

1. Crear `~/.xinitrc`:

```bash
#!/bin/sh
xset -dpms      # Desactivar DPMS (apagado de monitor)
xset s off      # Desactivar screensaver
xset s noblank  # No blank screen
cd /ruta/al/proyecto
./venv/bin/python main.py > /tmp/camera-viewer.log 2>&1
```

2. Hacer ejecutable:
```bash
chmod +x ~/.xinitrc
```

3. Editar `/etc/systemd/system/getty@tty1.service.d/override.conf`:
```ini
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin USUARIO --noclear %I $TERM
```

4. Agregar en `~/.bash_profile`:
```bash
if [ -z "$DISPLAY" ] && [ "$(tty)" = "/dev/tty1" ]; then
    exec startx
fi
```

### Opción B: Openbox autostart

1. Instalar Openbox:
```bash
sudo apt install -y openbox
```

2. Crear `~/.config/openbox/autostart`:
```bash
#!/bin/bash
xset -dpms off
xset s off
cd /ruta/al/proyecto
./venv/bin/python main.py > /tmp/camera-viewer.log 2>&1
```

3. Hacer ejecutable:
```bash
chmod +x ~/.config/openbox/autostart
```

---

## Controles

| Tecla | Acción |
|-------|--------|
| `1`-`9` | Cambiar a página 1-9 |
| `↑` `↓` `←` `→` | Mover selección entre cámaras |
| `F` | Alternar pantalla completa |
| `Esc` | Salir de pantalla completa |
| `Ctrl+Alt+Q` | Cerrar aplicación |

### Navegación por páginas

El sistema soporta hasta 32+ cámaras con paginación. Cada página muestra 4 cámaras (cuadrícula 2x2). Presionar `1`-`9` cambia directamente a esa página.

### Modo pantalla completa

Presionar `F` expande la cámara seleccionada a pantalla completa. Presionar `Esc` o `F` nuevamente vuelve a la cuadrícula.

---

## Optimización de Rendimiento

### Solo streams activos

Solo las cámaras visibles en la página actual tienen sus streams abiertos. Las demás están detenidas.

### Reutilización de hilos

Al cambiar de página:
1. Se detienen los streams de la página anterior
2. Se abren los streams de la nueva página
3. Los hilos de cámaras inactivas se destruyen

### Substream

Usar `subtype=1` reduce significativamente:
- Ancho de banda de red
- Uso de CPU en decodificación
- Uso de memoria

### Frame único por iteración

En `player.py:94-99`, después de decodificar un frame se emite inmediatamente al GUI y se sale del loop interno. Esto evita acumular múltiples frames en memoria y mantiene el stream "vivo" sin saturar el hilo GUI.

---

## Reconnection y Tolerancia a Fallos

### Estados del player

```
DISCONNECTED → CONNECTING → PLAYING
                         ↘ ERROR → (vuelve a CONNECTING tras delay)
```

### Backoff exponencial

```
Intento 1: 3 segundos
Intento 2: 4.5 segundos
Intento 3: 6.75 segundos
...
Máximo: 30 segundos
```

### Señales Qt

El hilo de decodificación (`CameraStreamThread`) se comunica con el hilo GUI mediante señales Qt (thread-safe):
- `state_changed`: Cambio de estado del stream
- `frame_ready`: Nuevo frame disponible

---

## Diagnóstico

### Verificar soporte de CPU

```bash
grep -oE 'sse[0-9_]+|avx[a-z0-9_]*' /proc/cpuinfo | sort -u
```

Si solo aparece `sse2` y `sse3`, el CPU no soporta instrucciones modernas. Usar numpy de apt.

### Verificar conectividad de red

```bash
nc -zv 192.168.1.100 554
ping -c 3 192.168.1.100
```

### Verificar autenticación RTSP

```bash
timeout 5 bash -c 'exec 3<>/dev/tcp/192.168.1.100/554; \
    echo -e "OPTIONS rtsp://192.168.1.100:554 RTSP/1.0\r\nCSeq: 1\r\n\r\n" >&3; \
    cat <&3'
```

Respuesta esperada:
```
RTSP/1.0 401 Unauthorized
WWW-Authenticate: Digest realm="...", nonce="..."
```

Si el servidor responde con Digest, ffmpeg/PyAV lo maneja. VLC no.

### Ver log en vivo

```bash
tail -f /tmp/camera-viewer.log
```

---

## Problemas Comunes

### `Fatal Python error: Illegal instruction`

**Causa**: Paquete instalado desde pip requiere instrucciones CPU no soportadas (SSE4, AVX).

**Solución**:
```bash
sudo apt install python3-numpy
python3 -m venv venv --system-site-packages
pip install PyQt5 av
```

### `qt.qpa.xcb: could not connect to display`

**Causa**: No hay display X11 disponible.

**Solución**: Ejecutar desde tty local o configurar DISPLAY:
```bash
export DISPLAY=:0
```

### `Failed to setup RTSP session` en VLC

**Causa**: VLC en Ubuntu está compilado sin soporte live555, no maneja RTSP Digest.

**Solución**: Usar PyAV/ffmpeg (esta aplicación) en lugar de VLC.

### `externally-managed-environment` con pip

**Causa**: Python en Ubuntu 24.04 tiene restricciones de pip del sistema.

**Solución**: Usar entorno virtual (ver sección Instalación).

### Cámara muestra "ERROR" permanentemente

1. Verificar URL con ffmpeg
2. Verificar credenciales en el NVR
3. Verificar que el canal existe
4. Revisar `/tmp/camera-viewer.log`

---

## Notas de Mantenimiento

### Agregar más cámaras

1. Editar `config.json` agregando entradas en `cameras`
2. La paginación se calcula automáticamente

### Cambiar cuadrícula

En `ui.py`:
```python
GRID_COLS = 2  # Columnas
GRID_ROWS = 2  # Filas
CAMERAS_PER_PAGE = GRID_COLS * GRID_ROWS
```

### Cambiar puertos o protocolos

En `player.py:79-83`:
```python
options = {
    "rtsp_transport": "tcp",      # o "udp"
    "max_delay": "500000",        # 500ms timeout
    "stimeout": "5000000",        # 5s socket timeout
}
```

---

*Documentación generada para sistema de monitoreo de cámaras IP en Linux*