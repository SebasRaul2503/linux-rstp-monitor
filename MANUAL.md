# Manual de Usuario - Monitor de Cámaras IP

## Controles

| Tecla | Acción |
|-------|--------|
| `1` - `9` | Cambiar a página específica |
| `↑` `↓` `←` `→` | Mover selección entre cámaras |
| `F` | Pantalla completa / Volver a cuadrícula |
| `Esc` | Salir de pantalla completa |

## Navegación

### Cambiar de página

Presiona un número del `1` al `9` para ir directamente a esa página. El indicador en la esquina inferior izquierda muestra la página actual (por ejemplo: "Página 1/4").

### Mover la selección

Usa las flechas del teclado para mover el marco verde de selección entre las cámaras visibles. La selección es solo visual y no afecta el stream.

## Pantalla Completa

1. Selecciona una cámara con las flechas
2. Presiona `F` para ver esa cámara en pantalla completa
3. Presiona `Esc` o `F` para volver a la cuadrícula

## Estados de las cámaras

Cada cámara muestra su estado en la barra inferior:

| Estado | Significado |
|--------|-------------|
| `OK` | Stream activo y funcionando |
| `Conectando...` | Intentando establecer conexión |
| `ERROR` | Error de conexión (verificar red/credenciales) |
| `Desconectado` | Sin conexión, intentando reconectar |
| `Detenido` | Camera no visible en esta página |

## Solución de Problemas

### Una cámara muestra "ERROR"

1. Verifica que el NVR esté encendido y accesible por red
2. Verifica que las credenciales sean correctas
3. Espera unos segundos, el sistema intenta reconectar automáticamente

### Todas las cámaras muestran "ERROR"

1. Verifica la conexión de red del servidor
2. Verifica que el NVR esté encendido
3. Reinicia la aplicación si el problema persiste

### La imagen se congela ocasionalmente

Es normal durante breves momentos. El sistema intentará reconectar automáticamente.

## Apagar el sistema

Para apagar el servidor, cierra la aplicación y luego apaga el equipo normalmente.