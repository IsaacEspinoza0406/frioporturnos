# Perfiles horarios de las capitales

## Uso en la aplicación

En **Ronda**, selecciona una capital. La aplicación usa únicamente perfiles guardados en este equipo; desde la web no se descargan ni actualizan. Las capitales sin perfil preparado se identifican como no disponibles para simular.

En `data/climate/capitals/` se incluyen extractos para **todos** los presets.
La comparación principal usa Toluca y Tuxtla Gutiérrez el **15 de abril de 2025**,
ambas en `America/Mexico_City`: se mantienen exactamente los instantes UTC y
los horarios locales. A las 10:00, 11:00 y 12:00 locales, Toluca tiene 20,1,
22,6 y 24,1 °C; Tuxtla, 29,1, 31,1 y 32,5 °C. Hermosillo es un caso
adicional en otra zona IANA: conserva las horas locales, no los instantes UTC.
La ronda y la hora necesaria para interpolar deben estar dentro de la cobertura.

Si existe un puntero de descarga local para una capital, ese perfil tiene prioridad sobre el extracto incluido, incluso si su periodo o sus valores difieren. Si el puntero o su snapshot son inválidos, se informa el error y **no** se sustituye silenciosamente por el incluido. Reinicia el servidor al cambiar perfiles para evitar una versión previa en memoria.

Para habilitar una capital en una instalación nueva, o actualizarla fuera de la aplicación, ejecuta desde la raíz del proyecto:

```sh
python3.11 -m frioporturnos.prepare_climate --help
python3.11 -m frioporturnos.prepare_climate 01
```

El ejemplo prepara Aguascalientes. Solo este comando requiere internet y consulta exclusivamente datos climáticos públicos, sin pedidos ni datos de la ronda. Reinicia el servidor web y recarga la página tras preparar un perfil para que no se reutilice una versión previa en memoria.

## Fuente, modelo y cobertura

Se solicita `temperature_2m` en °C al endpoint histórico de Open-Meteo con el modelo explícito `ERA5`, de resolución global de 0.25° y frecuencia horaria. ERA5 es un reanálisis: combina observaciones disponibles y modelos numéricos; no es una lectura de una estación en el centro de cada capital ni un pronóstico. Open-Meteo indica una demora de varios días para ERA5, pero el comando de preparación no fija el límite con esa cifra: sondea días UTC recientes y acepta como última fecha únicamente el día cuyas 24 muestras pasan la validación.

Cada capital se descarga desde `2020-01-01` hasta la última fecha UTC completa encontrada para esa capital. Se verifican el modelo/unidades, el punto de cuadrícula devuelto, secuencia horaria ordenada, duplicados, valores nulos y cobertura integral. Un perfil incompleto no reemplaza el vigente. La API no promete ausencia de revisiones: futuras actualizaciones pueden publicar otra versión.

Los archivos descargados están bajo `.local-data/climates/<clave-interna>/`: `current.json` apunta a un snapshot inmutable cuyo nombre es su huella SHA-256. La clave es un identificador interno de catálogo, no una clave oficial de INEGI. Las actualizaciones guardan primero el snapshot y sustituyen el puntero de forma atómica. Esta carpeta se excluye de Git; el tamaño de las series completas no debe agregarse al repositorio.

Los extractos incluidos usan el mismo formato de puntero y snapshot verificado y conservan las muestras originales, la solicitud y fecha de recuperación. Su metadato `derived_from_sha256` identifica el snapshot completo de origen, mientras que `content_sha256` identifica el extracto. Fueron obtenidos de Open-Meteo Historical Weather API con el modelo ERA5, bajo la atribución indicada abajo.

## Tiempo e informes

Las muestras persistidas son instantes UTC con zona explícita. Las horas de captura se interpretan en la zona IANA asignada a la capital y se convierten a UTC antes de la simulación. La aritmética de la ruta avanza por instantes UTC; al mostrarla se convierte de vuelta a hora local y conserva el desfase. Una hora inexistente por un salto DST es inválida. Una hora repetida requiere elegir el desfase, que queda en la descarga para poder reconstruir el instante exacto. Los perfiles históricos antiguos de las demostraciones siguen usando su formato local anterior.

## Licencia y atribución

Los datos de Open-Meteo se atribuyen a Open-Meteo y Copernicus/ECMWF conforme a CC BY 4.0. El perfil guarda el proveedor, modelo, URL/parámetros, fecha de descarga, cobertura, cuadrícula y huella de contenido para auditoría.

Fuentes oficiales:

- [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
- [Licencia de datos de Open-Meteo](https://open-meteo.com/en/license): CC BY 4.0.
- [Copernicus/ECMWF: ERA5 horario en niveles de superficie](https://cds.climate.copernicus.eu/datasets/reanalysis-era5-single-levels?tab=overview), DOI 10.24381/cds.adbb2d47.
- [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Inventario de extractos activos

El puntero y snapshot son formato 1. La huella de contenido es la del JSON
canónico, distinto del SHA-256 de bytes que registra el manifiesto del kit.
La adaptación recorta la cobertura **sin modificar temperaturas ni unidades**.

| Capital | Zona IANA de presentación | Cobertura de horas UTC (incl.) | Recuperación UTC | SHA-256 de contenido |
| --- | --- | --- | --- | --- |

| Aguascalientes | `America/Mexico_City` | 2025-04-14T00:00:00Z – 2025-04-16T23:00:00Z | 2026-11-30T01:43:39.199952Z | `dc9644efbfe8ffb8d4a5e21455d4067d1084313d26cc15d0d91b0619050a53e7` |
| Tuxtla Gutiérrez | `America/Mexico_City` | 2025-04-14T00:00:00Z – 2025-04-16T23:00:00Z | 2026-11-30T01:44:17.185757Z | `d2af7843d7f4e86bb350654bebe987a24e136c6e417b09fba1655b68e3310c10` |
| Toluca de Lerdo | `America/Mexico_City` | 2025-04-14T00:00:00Z – 2025-04-16T23:00:00Z | 2026-11-30T01:45:43.580584Z | `23971a6381a8fdbfa384916dfaeb93f31ddf2f8d3f98a85da4616e454c97b2c0` |
| Hermosillo | `America/Hermosillo` | 2025-04-14T00:00:00Z – 2025-07-16T23:00:00Z | 2026-11-30T01:47:23.744515Z | `72550f9b9d78fa00efc30499456846ae9b08c5de5005452f44b7bb071e0eae7c` |

Los dos catálogos heredados son JSON locales de 8 760 muestras cada uno con
cobertura del 1 de enero al 31 de diciembre de 2025 (hora de Ciudad de México).
Recuperados el 28 de noviembre de 2026 UTC: Tuxtla a las 06:11:38, Suchiapa
a las 06:11:40. Conservan solicitud, coordenadas y licencia; SHA-256 de bytes:

- `tuxtla_2025.json`: `1f53f3a2c096711c5a00729d4fd45654dcd230aebc6ab775ea7aad1db083f1bc`.
- `suchiapa_2025.json`: `93dc1df5cdcc92c0d0297d3cfd256d49f5dd66c60077105e1544ab39709de541`.

La herramienta `scripts/extraer_clima_entrega.py` deriva los extractos
nuevos desde snapshots autenticados ya existentes, sin red. No reescribe
archivos originales. `current.json` del kit solo apunta a versiones incluidas.
