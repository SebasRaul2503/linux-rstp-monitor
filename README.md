# Dahua Camera Viewer

Visor de cámaras IP Dahua desde NVR para Linux. Optimizado para equipos de bajos recursos.

## Características

- Cuadrícula 3x3 con paginación dinámica (1-32+ cámaras)
- Solo abre streams de cámaras visibles
- Reconexión automática con backoff exponencial
- Backend basado en PyAV/ffmpeg (compatible RTSP Digest)
- Pensado para correr 24/7 en hardware antiguo

## Hardware probado

- CPU: Pentium E5700 (SSE2/SSE3, sin SSE4)
- RAM: 4GB
- GPU: Intel 4 Series
- OS: Ubuntu Server 24.04 LTS x86_64

## Stack técnico

- **Python 3.12** (en venv)
- **PyQt5** (no PySide6 — incompatible con CPUs antiguas)
- **PyAV** (binding de ffmpeg, maneja RTSP Digest correctamente)
- **numpy** (de apt — pip wheels requieren SSE4)

## Requisitos

- Ubuntu Server 24.04 LTS x86_64
- Python 3.10+ (probado en 3.12)
- Xorg
- Openbox (opcional, para autostart)

## Instalación

### 1. Instalar dependencias del sistema

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip python3-numpy \
    libavformat-dev libavcodec-dev libavdevice-dev libavutil-dev libswscale-dev \
    ffmpeg libxcb-xinerama0 libxcb-cursor0 xorg openbox
```

### 2. Crear entorno virtual con acceso a paquetes del sistema

**Importante**: numpy y PyAV precompilados desde pip requieren SSE4, que CPUs antiguas (Pentium E, Core 2 Duo, etc.) no soportan. Usamos `--system-site-packages` para que el venv reutilice `numpy` instalado por apt (compilado para x86_64 con SSE3).

```bash
cd /opt/ttv-realtime/camera-viewer
python3 -m venv venv --system-site-packages
source venv/bin/activate
pip install --upgrade pip
pip install PyQt5 av
```

### 3. Configurar cámaras

Edita `config.json` y reemplaza credenciales e IPs:

```json
{
  "credentials": {
    "username": "TU_USUARIO",
    "password": "TU_PASSWORD",
    "ip": "192.168.18.100",
    "port": 554
  }
}
```

Caracteres especiales en password deben estar URL-encoded (`@` → `%40`).

### 4. Verificar que un stream funciona

Antes de ejecutar la app, confirma que ffmpeg puede leer el stream:

```bash
timeout 10 ffmpeg -rtsp_transport tcp -i "rtsp://usuario:%40password@192.168.18.100:554/cam/realmonitor?channel=1&subtype=1" -t 5 -f null - 2>&1 | tail -5
```

Si ves frames decodificándose, la URL está bien.

## Ejecución manual

```bash
cd /opt/ttv-realtime/camera-viewer
source venv/bin/activate
python3 main.py
```

## Autostart con Xorg

### Opción A: usando .xinitrc (más simple)

Crea `~/.xinitrc`:

```bash
#!/bin/sh
xset -dpms
xset s off
xset s noblank
cd /opt/ttv-realtime/camera-viewer
./venv/bin/python main.py > /tmp/camera-viewer.log 2>&1
```

```bash
chmod +x ~/.xinitrc
```

Para iniciar: `startx` desde tty1.

### Opción B: Openbox autostart

```bash
sudo apt install -y openbox
```

Edita `~/.config/openbox/autostart`:

```bash
#!/bin/bash
xset -dpms off
xset s off
cd /opt/ttv-realtime/camera-viewer
./venv/bin/python main.py > /tmp/camera-viewer.log 2>&1
```

```bash
chmod +x ~/.config/openbox/autostart
```

### Autologin (opcional)

Edita `/etc/systemd/system/getty@tty1.service.d/override.conf`:

```ini
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin TU_USUARIO --noclear %I $TERM
```

```bash
sudo systemctl daemon-reload
```

En `~/.bash_profile`:

```bash
if [ -z "$DISPLAY" ] && [ "$(tty)" = "/dev/tty1" ]; then
    exec startx
fi
```

## Controles

| Tecla | Acción |
|-------|--------|
| 1-9 | Cambiar a página 1-9 |
| ↑↓←→ | Mover selección |
| F | Pantalla completa / Volver a cuadrícula |
| Esc | Salir de pantalla completa |
| Ctrl+Alt+Q | Cerrar aplicación |

## Estructura del proyecto

```
camera-viewer/
├── main.py        # Entry point
├── config.py      # Lectura de config.json
├── config.json    # 18 cámaras Dahua
├── player.py      # PyAV stream manager con reconexión
├── ui.py          # PyQt5 grid 3x3
├── requirements.txt
├── venv/          # venv con --system-site-packages
└── README.md
```

## Rendimiento

- Solo streams visibles están activos (página actual)
- Cambiar página cierra streams anteriores
- Cada cámara corre en su propio thread
- Frames se entregan al hilo GUI vía señales Qt
- Reconexión con backoff exponencial (3s → 30s)
- `subtype=1` (substream) reduce uso de CPU/red

## Diagnóstico

### Verificar soporte de CPU

```bash
grep -oE 'sse[0-9_]+|avx[a-z0-9_]*' /proc/cpuinfo | sort -u
```

Si solo ves `sse2` y `sse3`, tu CPU no soporta instrucciones modernas. Usa siempre paquetes de apt, no wheels de pip para numpy.

### Verificar conectividad con NVR

```bash
nc -zv 192.168.18.100 554
ping -c 3 192.168.18.100
```

### Verificar autenticación RTSP

```bash
timeout 5 bash -c 'exec 3<>/dev/tcp/192.168.18.100/554; echo -e "OPTIONS rtsp://192.168.18.100:554 RTSP/1.0\r\nCSeq: 1\r\n\r\n" >&3; cat <&3'
```

Respuesta esperada:
```
RTSP/1.0 401 Unauthorized
WWW-Authenticate: Digest realm="...", nonce="..."
```

Si el NVR pide Digest (no Basic), ffmpeg/PyAV lo manejan automáticamente. VLC con `--disable-live555` (Ubuntu) no.

### Ver log en vivo

```bash
tail -f /tmp/camera-viewer.log
```

## Problemas conocidos

### `Fatal Python error: Illegal instruction` al iniciar

Causa: paquete instalado desde pip requiere instrucciones CPU no soportadas (SSE4, AVX).

Solución: usar versiones de apt:
```bash
sudo apt install python3-numpy
python3 -m venv venv --system-site-packages
```

### `qt.qpa.xcb: could not connect to display`

No hay display X11. Ejecutar desde tty local (no SSH) o:
```bash
export DISPLAY=:0
```

### `Failed to setup RTSP session` en VLC

VLC en Ubuntu viene compilado con `--disable-live555`, no soporta RTSP Digest correctamente. Usa PyAV/ffmpeg (que es lo que hace esta app).

### `externally-managed-environment` con pip

Usa entorno virtual, no instales paquetes del sistema con pip (ver Instalación).

### Cámara muestra "ERROR" permanentemente

1. Verifica URL con ffmpeg (sección "Verificar que un stream funciona")
2. Verifica credenciales en el NVR
3. Verifica que la cámara existe en ese channel
4. Revisa `/tmp/camera-viewer.log`

## Notas técnicas

### Por qué PySide6 y no PyQt5

PySide6 ≥ 6.5 requiere CPU con SSE4.2. PyQt5 funciona en CPUs antiguas. La API es prácticamente idéntica.

### Por qué PyAV y no python-vlc

- VLC en Ubuntu está compilado sin `live555` (módulo RTSP nativo), no maneja correctamente RTSP Digest de Dahua
- ffmpeg (y por extensión PyAV) maneja Digest perfectamente
- PyAV es el binding oficial de ffmpeg para Python

### Por qué numpy de apt

Wheels de numpy ≥ 1.22 en PyPI están compilados con `-msse4.2`. numpy de apt usa el target x86_64 base (SSE2).