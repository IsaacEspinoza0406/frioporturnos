# Cómo verificar la entrega sin internet

Primero, arranque, guion y enlaces en el [README](../README.md). Candidata local,
sin instalación ni publicación. Necesita Python 3.11, un navegador moderno y
datos IANA de zonas horarias; Node.js 22 es necesario para la suite JS y el
ensayo automatizado del navegador, no para usar la aplicación.

## Paquete, revisión y manifiesto

Desde un checkout Git limpio de la revisión a entregar:

```sh
python3.11 scripts/empacar_entrega.py /ruta/nueva/frioporturnos-local.tar.gz --revision HEAD
shasum -a 256 /ruta/nueva/frioporturnos-local.tar.gz
tar -xzf /ruta/nueva/frioporturnos-local.tar.gz -C /ruta/a/directorio-limpio
```

El tar se genera con orden, permisos y marcas de tiempo fijos. `MANIFIESTO.json`
identifica el commit y los SHA-256 de los archivos. No se incluye `.git`, la
caché climática original, perfiles de otros años ni salidas de nuevas corridas.
Se conservan dentro los históricos que la aplicación sirve y la suite necesita,
etiquetados como históricos. Véase el [inventario](inventario-entrega.md).

## Comprobación macOS, sin cambiar la red del usuario

Desde la copia extraída; usa rutas de evidencia nuevas fuera de ella:

```sh
export PYTHONDONTWRITEBYTECODE=1
/usr/bin/sandbox-exec -f scripts/solo_loopback_macos.sb python3.11 \
  scripts/comprobar_entrega.py --out /ruta/evidencia/offline --estres-ligero
/bin/sh scripts/validar_visor_macos.sh /ruta/evidencia/visor
```

El perfil de macOS bloquea conexiones IP salientes excepto loopback, sin
bloquear IPC Unix que utiliza Chrome. Se comprueba el bloqueo mediante una
conexión TCP externa denegada por el sistema (no basta un timeout) y se
comprueba que `127.0.0.1` sigue operativo. La prueba inicia el mismo módulo
que el README, inspecciona el encabezado CSP y los recursos locales, ejecuta
y exporta los casos por HTTP, y corre el verificador CLI con `--replay`.
El JSON exportado por el navegador también se reproduce.

El visor se comprueba en dos perfiles nuevos de Chrome: WebGL y WebGL
deshabilitado. El test usa aceleración WebGL disponible al navegador,
incluido SwiftShader; no mide la GPU de otros equipos. Chrome se inicia con
`--no-sandbox` **solo en este proceso de prueba sin salida de red** porque
macOS no permite inicializar su aislamiento interno bajo el perfil padre.
No se deshabilita CSP ni se altera Chrome instalado. El usuario abre el sitio
local con su navegador normalmente. El script registra peticiones de la
página, errores JS, violaciones CSP, selección por teclado y capturas de SVG/3D.

En otro sistema puede desconectarse de Wi‑Fi/Ethernet conservando loopback y
repetir el guion y replay. El bloqueo y el flujo completo de esta entrega se
validan en el equipo documentado; no son una prueba multiplataforma.

## Ensayos adicionales

```sh
python3.11 scripts/benchmark_entrega.py
python3.11 scripts/comparar_entrega.py
python3.11 scripts/medir_casos_presentacion.py
python3.11 -m frioporturnos.verify_search /ruta/evidencia/offline/estres-ligero-80.json \
  --replay --export /ruta/evidencia/auditoria-ligera.json \
  --trace-jsonl /ruta/evidencia/traza-ligera.jsonl --run 1 --rank 1
```

`benchmark_entrega.py --root /ruta/al/arbol-auditado` ejecuta exactamente
la misma entrada de 80/80 del informe de auditoría en esa otra revisión.
`--direct-sample 1` es el individuo fijo original, aunque ahora se descarte.
El JSON principal conserva eventos, extremos y márgenes exactos al recortar
muestras ordinarias. NDJSON emite todos los pasos de un finalista y el
verificador comprueba que la reevaluación coincide con el informe.
