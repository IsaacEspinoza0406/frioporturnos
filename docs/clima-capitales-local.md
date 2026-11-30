# Perfiles horarios de las capitales

## Uso en la aplicación

En **Ronda**, selecciona una capital. La aplicación usa únicamente perfiles guardados en este equipo; desde la web no se descargan ni actualizan. Las capitales sin perfil preparado se identifican como no disponibles para simular.

Para habilitar una capital en una instalación nueva, o actualizarla fuera de la aplicación, ejecuta desde la raíz del proyecto:

```sh
python3 -m frioporturnos.prepare_climate --help
python3 -m frioporturnos.prepare_climate 01
```

El ejemplo prepara Aguascalientes. Solo este comando requiere internet y consulta exclusivamente datos climáticos públicos, sin pedidos ni datos de la ronda. Reinicia el servidor web y recarga la página tras preparar un perfil para que no se reutilice una versión previa en memoria.

## Fuente, modelo y cobertura

Se solicita `temperature_2m` en °C al endpoint histórico de Open-Meteo con el modelo explícito `ERA5`, de resolución global de 0.25° y frecuencia horaria. ERA5 es un reanálisis: combina observaciones disponibles y modelos numéricos; no es una lectura de una estación en el centro de cada capital ni un pronóstico. Open-Meteo indica una demora típica de cinco días para ERA5, pero el comando de preparación no fija el límite con esa cifra: sondea días UTC recientes y acepta como última fecha únicamente el día cuyas 24 muestras pasan la validación.

Cada capital se descarga desde `2020-01-01` hasta la última fecha UTC completa encontrada para esa capital. Se verifican el modelo/unidades, el punto de cuadrícula devuelto, secuencia horaria ordenada, duplicados, valores nulos y cobertura integral. Un perfil incompleto no reemplaza el vigente. La API no promete ausencia de revisiones: futuras actualizaciones pueden publicar otra versión.

Los archivos están bajo `.local-data/climates/<clave-interna>/`: `current.json` apunta a un snapshot inmutable cuyo nombre es su huella SHA-256. La clave es un identificador interno de catálogo, no una clave oficial de INEGI. Las actualizaciones guardan primero el snapshot y sustituyen el puntero de forma atómica. Esta carpeta se excluye de Git; el tamaño de las series no debe agregarse al repositorio.

## Tiempo e informes

Las muestras persistidas son instantes UTC con zona explícita. Las horas de captura se interpretan en la zona IANA asignada a la capital y se convierten a UTC antes de la simulación. La aritmética de la ruta avanza por instantes UTC; al mostrarla se convierte de vuelta a hora local y conserva el desfase. Una hora inexistente por un salto DST es inválida. Una hora repetida requiere elegir el desfase, que queda en la descarga para poder reconstruir el instante exacto. Los perfiles históricos antiguos de las demostraciones siguen usando su formato local anterior.

## Licencia y atribución

Los datos de Open-Meteo se atribuyen a Open-Meteo y Copernicus/ECMWF conforme a CC BY 4.0. El perfil guarda el proveedor, modelo, URL/parámetros, fecha de descarga, cobertura, cuadrícula y huella de contenido para auditoría.

Fuentes oficiales:

- [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
- [Open-Meteo Terms](https://open-meteo.com/en/terms)
