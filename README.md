# FríoPorTurnos

FríoPorTurnos es un proyecto de Fundamentos de Inteligencia Artificial que usa un algoritmo genético para diseñar un contenedor térmico de dos compartimentos y decidir qué pedidos cargar en una ronda de reparto. Busca reducir el costo y la masa y aumentar las entregas según su prioridad. Mantener cada pedido cargado dentro de su rango térmico desde la salida hasta su entrega es una condición de validez.

La aplicación permite explorar hasta tres diseños válidos y distintos, visualizar el acomodo de los paquetes y los pedidos pendientes con sus motivos, revisar las curvas térmicas y comparar el algoritmo genético con una búsqueda aleatoria bajo el mismo presupuesto de evaluaciones.

## Ejecutar la aplicación

Requiere Python 3.10 o posterior. Desde la raíz del proyecto, ejecuta:

```sh
python3 -m frioporturnos.webapp
```

En Windows usa `python` si tu instalación no reconoce `python3`. En macOS, si `python3 --version` muestra 3.9, ejecuta el comando con un intérprete compatible instalado, por ejemplo `python3.11`. Abre [127.0.0.1:8000](http://127.0.0.1:8000/) en el navegador. Si iniciaste la app desde la terminal, mantenla abierta y usa `Ctrl+C` para detenerla. El servidor escucha solo en tu equipo y no requiere dependencias externas. Las simulaciones usan perfiles ya guardados y funcionan sin conexión. La preparación de perfiles es por separado; consulta la [guía del clima local](docs/clima-capitales-local.md).

## Configurar y simular una ronda

1. En **Ronda**, elige la capital de referencia. El selector identifica las capitales cuyo perfil no está disponible en el equipo.
2. Agrega y ordena las paradas; fija sus horas y duración de apertura. Agrega pedidos o duplícalos de uno en uno y captura dimensiones, masa, prioridad, destino, ventana de recepción y temperaturas. Una prioridad mayor pesa más en la completitud; el algoritmo decide el orden de carga. A partir de 10 pedidos puedes buscar por identificador o filtrar por parada sin cambiar el contenido de la ronda.
3. Indica el espacio útil y el límite de masa del **contenedor cargado**, incluida la mercancía, el aislamiento y el refrigerante. Selecciona el refrigerante y cuánto hay disponible. En **Catálogo** puedes consultar las propiedades y su procedencia sin editarlas.
4. Ejecuta el algoritmo genético o compáralo con búsqueda aleatoria. Las dos búsquedas comparten presupuesto y condiciones iniciales. El indicador cuenta evaluaciones reales; cancelar termina después de la evaluación en curso, conserva el resultado anterior y no genera un informe parcial. Si no hay finalistas, se muestran las restricciones observadas, no una prueba de inexistencia. Examina los finalistas y descarga el informe JSON. Para contrastar el clima, repite la misma ronda con otra fecha o capital descargada desde los resultados.

El borrador se guarda en este navegador al editar la ronda. Tras recargar, usa **Restaurar borrador** para recuperarla; **Nueva ronda** permite descartarla. Cambiar de capital conserva los horarios locales y valida las fechas y la zona elegida. El borrador no incluye resultados ni se comparte entre navegadores o puertos.

Las rondas web pueden durar hasta 24 horas y requieren cobertura horaria completa, incluida la muestra necesaria para interpolar. Las horas se introducen en la zona IANA de cada capital; las horas inexistentes por horario estacional se rechazan y las repetidas requieren seleccionar el desfase. La simulación usa instantes UTC y no extrapola ni rellena huecos. ERA5 es un reanálisis modelado, no una medición directa en la capital ni un pronóstico. Los perfiles descargados se guardan fuera de Git en `.local-data/climates/`, con snapshots versionados y metadatos de fuente, cobertura y huella; el repositorio incluye además extractos horarios limitados de Toluca y Hermosillo para la comparación de 2025. Las demos guardadas mantienen los perfiles históricos anteriores; Suchiapa no se ofrece como capital para nuevas rondas. Descarga los informes que quieras conservar antes de reiniciar el servidor.

## Configuraciones para comparar

En **Ejecutar → Configuraciones para comparar**, selecciona un par y una configuración. La interfaz explica el objetivo, qué cambia y qué observar. **Cargar en mi ronda** copia los datos en el editor para revisarlos, modificarlos y optimizarlos; solicita confirmación si hay una ronda o un borrador por reemplazar. El texto indica si la configuración fue modificada. Tras recargar, **Restaurar borrador** recupera la configuración y su referencia.

Hay seis pares (horario, capacidad, prioridad, clima, temperatura y escala), un escenario de dos compartimentos, una prueba adicional de validación y el grupo `08 · Rendimiento algorítmico` con tres casos para demostrar recuperación térmica desde 0 % válidos, escala de 80 pedidos bi-nivel y frente de Pareto NSGA-II. Los casos de rendimiento proponen explorar esos comportamientos, pero sus cifras históricas no han sido verificadas de nuevo con el evaluador actual y no garantizan un resultado. Los pares emplean la misma semilla y presupuesto; el escenario de entrada inválida se rechaza antes de ejecutar, mientras que una búsqueda sin finalistas sí produce un diagnóstico. Los resultados dependen de los datos, las versiones de los perfiles y el presupuesto; no se promete optimalidad ni que toda modificación produzca otro ganador.

El par climático Toluca–Hermosillo del 15 de abril de 2025 funciona sin descarga previa gracias a los extractos incluidos en `data/climate/capitals/`. Otras configuraciones requieren perfiles descargados, como el de Aguascalientes; si falta alguno, pueden cargarse para inspección, pero no ejecutarse hasta prepararlo. Los perfiles descargados están fuera de Git y no se descargan desde la interfaz. Los extractos incluidos cubren únicamente del 14 al 16 de abril de 2025 en UTC; para otras fechas se necesita un perfil con cobertura suficiente. Una descarga local, si existe, tiene prioridad sobre el extracto incluido. Consulta la [guía del clima local](docs/clima-capitales-local.md). Los ejemplos heredados de Suchiapa permanecen separados.

## Casos de demostración

Los casos guardados son **resultados históricos**, generados con una versión anterior del evaluador. Al abrirlos, la interfaz informa si sus finalistas se reproducen con el evaluador actual; esta comprobación no repite la búsqueda ni reevalúa la referencia guardada. Si indica incompatibilidad, ejecuta una búsqueda nueva para mostrar resultados del modelo actual.

- **A. Diseño inicial frente al optimizado:** compara los resultados guardados para los mismos pedidos, horarios y clima histórico de Suchiapa.
- **B. Tres diseños para una ronda:** muestra finalistas históricos con el clima de Suchiapa y semilla 41. La completitud y las entregas guardadas no son una predicción del evaluador actual.

Puedes ejecutar nuevas búsquedas y descargar el JSON del resultado visible.

La simulación térmica, los parámetros de materiales y los costos son académicos; no constituyen una certificación física.

## Documentación técnica

- [Modelo térmico](docs/Modelo_Termico.md)
- [Búsqueda y función de aptitud](docs/Busqueda.md)
- [Guion de demostración y alternativas](docs/guion-demo-mejoras.md)
- [Casos de rendimiento algorítmico](docs/casos-rendimiento-algoritmico.md)
- [Especificación de la configuración web](docs/superpowers/specs/2026-11-29-configuracion-web-local-design.md)
- [Perfiles climáticos horarios de capitales](docs/clima-capitales-local.md)

Desde la raíz, `python3 -m unittest discover -s tests -v` ejecuta la suite. Si tienes Node.js, `node --test tests/*.test.cjs` verifica el borrador, los escenarios y el resumen de restricciones. Para reevaluar los finalistas de una descarga de una ronda personalizada, usa `python3 -m frioporturnos.verify_search informe.json --export auditoria.json`. Esta verificación de software no calibra el modelo térmico con mediciones físicas.
