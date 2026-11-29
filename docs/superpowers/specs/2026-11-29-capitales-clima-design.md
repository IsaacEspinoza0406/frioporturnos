# Clima horario de capitales mexicanas

## Objetivo

Para nuevas rondas, ofrecer exclusivamente las capitales de las 32 entidades federativas de México, con datos históricos horarios desde el 1 de enero de 2020 hasta la última fecha con cobertura completa disponible en el proveedor. Usar ERA5 de Open-Meteo como reanálisis histórico, identificándolo como estimación fundamentada en observaciones y modelos, no como medición directa ni pronóstico. No prometer valores «verificados» individualmente ni asumir que la última fecha disponible coincide con hoy.

## Ciudades y periodos

Un catálogo versionado fija los 32 identificadores, nombres de capital, entidad, coordenadas representativas y zona horaria IANA, con fuente de coordenadas y sin duplicados. Ciudad de México es la capital de la entidad Ciudad de México. Las coordenadas son puntos de referencia, no estaciones medidas ni ubicaciones de clientes. Las opciones sintéticas y Suchiapa no serán perfiles seleccionables para una nueva ronda; las demostraciones antiguas siguen funcionando con sus datos inmutables.

Ofrecer todas las capitales, indicando cobertura y si cada perfil está descargado. Ningún perfil será anunciado como disponible si no se ha validado y almacenado. El límite de fechas se obtiene de los datos efectivamente descargados, no de una fecha codificada ni de la documentación de la API. No extrapolar ni rellenar con valores inventados. La disponibilidad reciente puede ser preliminar y revisarse posteriormente por el proveedor.

## Descarga, actualización y modo local

Recuperar temperaturas horarias para los 32 puntos desde 2020 mediante la API histórica explícita de ERA5. Validar respuesta, unidades, muestras, coordenadas de cuadrícula y periodos completos; guardar fuente, modelo, URL o parámetros de solicitud, fecha de recuperación, versión y huella del contenido. La actualización se solicita explícitamente desde la web local, muestra progreso y errores por capital y no transmite pedidos ni datos de las rondas. Las simulaciones usan exclusivamente archivos ya almacenados, sin conexión. No sustituir ningún perfil válido con una descarga incompleta.

Una descarga fallida no se presenta como éxito. La interfaz señala última fecha disponible y error para cada capital; el resto de capitales sigue operativo. Mantener muestras anteriores inmutables o versionadas para que actualizar un perfil no invalide silenciosamente las simulaciones ya descargadas. Las demos históricas conservan exactamente sus datos y huellas anteriores. Evitar incluir archivos masivos o dependencias de datos binarios en Git sin verificar tamaño, integridad y límites del servidor.

## Zona horaria e integridad temporal

Usar la zona horaria IANA de cada capital, con las reglas históricas aplicables de 2020 en adelante. Guardar las muestras como instantes UTC inequívocos y convertir a la zona de la capital para mostrarlas. En un salto de horario inexistente se rechaza la hora explicando el motivo; si una hora local ocurre dos veces, se solicita al usuario identificar la ocurrencia o desfase. Nunca fusionar horas duplicadas ni desplazar inadvertidamente fechas históricas.

Validar cobertura de todos los instantes requeridos, incluida la muestra posterior para interpolación y viajes que crucen medianoche. Ante faltantes o periodos sin datos, mostrar error identificable en lugar de extrapolar. Las ventanas, paradas, salida y fin se interpretan con la misma zona y referencia temporal de la ronda. Repetir una ronda en otra ciudad o fecha conserva las horas locales previstas cuando sean válidas, y obliga a resolver horas ambiguas en lugar de elegir silenciosamente.

## Contrato web y resultados

La web muestra capital, estado, fuente, modelo, fecha de descarga, cobertura y zona horaria. Permite elegir fecha/hora dentro de la cobertura validada y actualizar los datos explícitamente. El informe conserva identidad y huella del perfil, las fechas locales y la zona o desfase necesarios para reconstruir los instantes, además de las entradas y resultados ya existentes.

Los metadatos o la comparación de climas nuevos no deben obligar a evaluar o cargar en memoria las 32 series completas. La carga de un perfil no debe convertir los datos históricos almacenados o búsquedas anteriores en otros valores, y no debe romper los casos A/B. Los mensajes deben diferenciar descarga fallida, perfil no descargado, hora inválida y ronda sin soluciones.

## Verificación de aceptación

- Catálogo de exactamente 32 capitales/entidades y puntos válidos, con zonas correspondientes; verificar que Suchiapa y perfiles sintéticos no estén en la lista de nuevas rondas y sigan funcionando las demos guardadas.
- Pruebas con respuestas simuladas para éxito, ausencia/null, filas duplicadas, fechas incompletas, error HTTP, interrupción y reemplazo atómico; probar que una falla conserva el perfil previo.
- Pruebas de límites de cobertura, interpolación y cruce de medianoche, incluidas zonas con reglas de horario de verano históricas, hora inexistente y hora repetida. Asegurar que se conserve el instante inequívoco.
- Descargar y comprobar fuentes y periodos realmente disponibles para las 32 capitales; reportar de forma explícita cualquier hueco o descarga no conseguida. No declarar el requisito completo si alguna ciudad carece del histórico validado.
- Ejecutar desde el navegador una ronda en capital con zona distinta a Ciudad de México y otra dentro de un periodo de horario estacional; verificar resultado y exportación. Desconectar el acceso al proveedor y comprobar simulación de un perfil previamente descargado.
- Reevaluar los finalistas de los informes nuevos y los 39 de las demos previas, ejecutar suite completa y verificar que la actualización posterior de datos no haga irreproducible un informe sin avisar.
- Seguir GitFlow: commits sin coautoría en develop, push, pruebas, integración remota a main, pull de main local y sincronización de develop.
