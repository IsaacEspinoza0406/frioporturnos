# Guion breve de demostración

## Preparación

En la raíz, inicia `python3.11 -m frioporturnos.webapp` y abre
`http://127.0.0.1:8000/`. Mantén el servidor abierto. Antes de exponer,
ensaya una búsqueda real y descarga su JSON; comprueba las condiciones de
red de la sala. Los perfiles incluidos de Toluca y Hermosillo son extractos
históricos de abril de 2025 y no requieren descarga adicional para su ronda
preparada. No sustituyen el perfil de todas las fechas.

## Recorrido sugerido

1. Explica la ronda, sus paradas, ventanas y prioridades. La búsqueda decide
   dimensiones y carga bajo restricciones; no garantiza un óptimo global.
2. Ejecuta el AG y muestra su progreso y la gráfica de mejor aptitud y
   promedio de individuos válidos. Si la búsqueda no encuentra finalistas,
   explica el diagnóstico; esto no demuestra que no existan soluciones.
3. Abre un finalista y muestra los dos compartimentos y los pedidos pendientes.
   La primera mitad de las paradas prefiere C1 y el resto C2; si no cabe, se
   intenta el otro. No se obliga a utilizar ambas cámaras.
4. Cambia entre vista isométrica, plano superior y 3D. La leyenda permite
   clasificar por parada, prioridad o estado térmico. Mueve la línea de tiempo,
   selecciona un pedido y señala las entregas y aperturas registradas. El color
   térmico usa la última muestra disponible, no una medición en tiempo real.
   Al ocultar entregas no se recalcula la estabilidad de los paquetes restantes.
5. Compara los perfiles históricos preparados con la misma ronda y parámetros.
   Aclara que son horas locales y que las zonas horarias de ambas ciudades son
   distintas; no se garantiza que cambie el ganador.
6. Explica los límites: ERA5 es un reanálisis, el modelo térmico y los costos
   son académicos, y el apoyo geométrico no certifica la resistencia mecánica.
   El refrigerante se idealiza como bloque o bandeja portante.

## Alternativas

- Si WebGL no funciona, utiliza la perspectiva isométrica o el plano superior.
- Si una búsqueda tarda, usa un presupuesto menor y describe el compromiso;
  no presentes una búsqueda incompleta como terminada.
- Los resultados guardados anteriores se identifican con su procedencia y
  pueden no reproducirse con el evaluador actual. No representan automáticamente
  una nueva búsqueda ni una nueva evaluación de la referencia inicial.
- Si falta un perfil o su cobertura no incluye la ronda, selecciona uno
  disponible o prepara la cobertura antes de la exposición.
