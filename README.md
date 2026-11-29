# FríoPorTurnos

FríoPorTurnos es un proyecto de Fundamentos de Inteligencia Artificial que usa un algoritmo genético para diseñar un contenedor térmico de dos compartimentos y decidir qué pedidos cargar en una ronda de reparto. Busca reducir el costo y la masa y aumentar las entregas según su prioridad. Mantener cada pedido cargado dentro de su rango térmico desde la salida hasta su entrega es una condición de validez.

La aplicación permite explorar hasta tres diseños válidos y distintos, visualizar el acomodo de los paquetes y los pedidos pendientes con sus motivos, revisar las curvas térmicas y comparar el algoritmo genético con una búsqueda aleatoria bajo el mismo presupuesto de evaluaciones.

## Ejecutar la aplicación

Requiere Python 3.10 o posterior. Desde la raíz del proyecto, ejecuta:

```sh
python3 -m frioporturnos.webapp
```

En Windows usa `python` si tu instalación no reconoce `python3`. En macOS, si `python3 --version` muestra 3.9, ejecuta el comando con un intérprete compatible instalado, por ejemplo `python3.11`. Abre [127.0.0.1:8000](http://127.0.0.1:8000/) en el navegador. Si iniciaste la app desde la terminal, mantenla abierta y usa `Ctrl+C` para detenerla. El servidor escucha solo en tu equipo. La app no requiere internet ni dependencias externas.

## Configurar y simular una ronda

1. Abre **Configurar ronda**. Elige Suchiapa o Tuxtla Gutiérrez y el intervalo de la ruta en el histórico de 2025. Las horas se interpretan en la zona local indicada por el perfil. Si el viaje cruza medianoche, indica la fecha siguiente donde corresponda.
2. Agrega y ordena las paradas; fija sus horas y duración de apertura. Agrega o duplica pedidos y captura dimensiones, masa, prioridad, destino, ventana de recepción y temperaturas. Una prioridad mayor pesa más en la completitud; el algoritmo decide el orden de carga.
3. Indica el espacio útil y el límite de masa del **contenedor cargado**, incluida la mercancía, el aislamiento y el refrigerante. Selecciona el refrigerante y cuánto hay disponible. En **Catálogo** puedes consultar las propiedades y su procedencia sin editarlas.
4. Ejecuta el algoritmo genético o compáralo con búsqueda aleatoria. Las dos búsquedas comparten presupuesto y condiciones iniciales. Examina los finalistas y descarga el informe JSON. Para contrastar el clima, repite la misma ronda con otra fecha o localidad desde los resultados.

Las rondas web pueden durar hasta 24 horas y requieren cobertura horaria completa. La última muestra de 2025 es el 31 de diciembre a las 23:00; no se extrapola más allá. Una ronda bien formada puede terminar sin finalistas. Las demos guardadas conservan el catálogo original; las rondas propias usan el ampliado. Descarga los informes que quieras conservar antes de reiniciar el servidor.

## Casos de demostración

- **A. Diseño inicial frente al optimizado:** compara el diseño inicial, que falla por calor, con uno optimizado válido para los mismos pedidos, horarios y clima histórico de Suchiapa.
- **B. Tres diseños para una ronda:** explora tres finalistas distintos con el clima histórico de Suchiapa y semilla 41. Cada uno alcanza 82.35 % de completitud ponderada y entrega 4 de 6 pedidos.

Los resultados guardados están identificados; también puedes ejecutar nuevas búsquedas y descargar el JSON del resultado visible.

La simulación térmica, los parámetros de materiales y los costos son académicos; no constituyen una certificación física.

## Documentación técnica

- [Modelo térmico](docs/Modelo_Termico.md)
- [Búsqueda y función de aptitud](docs/Busqueda.md)
- [Especificación de la configuración web](docs/superpowers/specs/2026-11-29-configuracion-web-local-design.md)

Desde la raíz, `python3 -m unittest discover -s tests -v` ejecuta la suite. Para reevaluar los finalistas de una descarga de una ronda personalizada, usa `python3 -m frioporturnos.verify_search informe.json --export auditoria.json`. Esta verificación de software no calibra el modelo térmico con mediciones físicas.
