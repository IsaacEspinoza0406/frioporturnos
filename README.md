# FríoPorTurnos

FríoPorTurnos es un proyecto de Fundamentos de Inteligencia Artificial que usa un algoritmo genético para diseñar un contenedor térmico de dos compartimentos y decidir qué pedidos cargar en una ronda de reparto. Busca reducir el costo y la masa y aumentar las entregas según su prioridad. Mantener cada pedido cargado dentro de su rango térmico desde la salida hasta su entrega es una condición de validez.

La aplicación permite explorar hasta tres diseños válidos y distintos, visualizar el acomodo de los paquetes y los pedidos pendientes con sus motivos, revisar las curvas térmicas y comparar el algoritmo genético con una búsqueda aleatoria bajo el mismo presupuesto de evaluaciones.

## Ejecutar la aplicación

Requiere Python 3.10 o posterior; se verificó con Python 3.12.7. Desde la raíz del proyecto, en PowerShell:

```powershell
python -m frioporturnos.webapp
```

Abre http://127.0.0.1:8000/ en tu navegador y mantén la terminal abierta. Usa `Ctrl+C` para detener la aplicación. La demo usa datos climáticos y resultados guardados locales: funciona sin internet y sin instalar paquetes externos.

## Casos de demostración

- **A. Diseño inicial frente al optimizado:** compara el diseño inicial, que falla por calor, con uno optimizado válido para los mismos pedidos, horarios y clima histórico de Suchiapa.
- **B. Tres diseños para una ronda:** explora tres finalistas distintos con el clima histórico de Suchiapa y semilla 41. Cada uno alcanza 82.35 % de completitud ponderada y entrega 4 de 6 pedidos.

Los resultados guardados están identificados; también puedes ejecutar nuevas búsquedas y descargar el JSON del resultado visible.

La simulación térmica, los parámetros de materiales y los costos son académicos; no constituyen una certificación física.

## Documentación técnica

- [Modelo térmico](docs/Modelo_Termico.md)
- [Búsqueda y función de aptitud](docs/Busqueda.md)
