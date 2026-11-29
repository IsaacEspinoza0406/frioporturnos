# Perfiles horarios de las capitales

## Uso en la aplicación

1. Inicia el servidor local con `python3 -m frioporturnos.webapp` y abre `http://127.0.0.1:8000/`.
2. En **Configurar ronda**, selecciona una capital. Las opciones no disponibles no se pueden simular hasta almacenarse.
3. Pulsa **Descargar / actualizar esta capital** para un perfil o **Actualizar las 32 capitales** para el catálogo completo. La pantalla sondea el progreso y presenta cobertura/error por capital.
4. Después de una descarga válida, la cobertura mostrada es la realmente almacenada. Puedes ejecutar rondas offline; la simulación no consulta servicios externos.

La solicitud de actualización solo contiene el identificador público de la capital. Los pedidos, horarios, temperaturas y resultados no se transmiten al proveedor.

## Fuente, modelo y cobertura

Se solicita `temperature_2m` en °C al endpoint histórico de Open-Meteo con el modelo explícito `ERA5`, de resolución global de 0.25° y frecuencia horaria. ERA5 es un reanálisis: combina observaciones disponibles y modelos numéricos; no es una lectura de una estación en el centro de cada capital ni un pronóstico. Open-Meteo indica una demora típica de cinco días para ERA5, pero la aplicación no fija el límite con esa cifra: sondea días UTC recientes y acepta como última fecha únicamente el día cuyas 24 muestras pasan la validación.

Cada capital se descarga desde `2020-01-01` hasta la última fecha UTC completa encontrada para esa capital. Se verifican el modelo/unidades, el punto de cuadrícula devuelto, secuencia horaria ordenada, duplicados, valores nulos y cobertura integral. Un perfil incompleto no reemplaza el vigente. La API no promete ausencia de revisiones: futuras actualizaciones pueden publicar otra versión.

Los archivos están bajo `.local-data/climates/<clave-interna>/`: `current.json` apunta a un snapshot inmutable cuyo nombre es su huella SHA-256. La clave es un identificador interno de catálogo, no una clave oficial de INEGI. Las actualizaciones guardan primero el snapshot y sustituyen el puntero de forma atómica. Esta carpeta se excluye de Git; el tamaño de las series no debe agregarse al repositorio.

## Tiempo e informes

Las muestras persistidas son instantes UTC con zona explícita. Las horas de captura se interpretan en la zona IANA asignada a la capital y se convierten a UTC antes de la simulación. La aritmética de la ruta avanza por instantes UTC; al mostrarla se convierte de vuelta a hora local y conserva el desfase. Una hora inexistente por un salto DST es inválida. Una hora repetida requiere elegir el desfase, que queda en la descarga para poder reconstruir el instante exacto. Los perfiles históricos antiguos de las demostraciones siguen usando su formato local anterior.

## Licencia y atribución

Los datos de Open-Meteo se atribuyen a Open-Meteo y Copernicus/ECMWF conforme a CC BY 4.0. El perfil guarda el proveedor, modelo, URL/parámetros, fecha de descarga, cobertura, cuadrícula y huella de contenido para auditoría.

Fuentes oficiales:

- [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api)
- [Open-Meteo Terms](https://open-meteo.com/en/terms)
