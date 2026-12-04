# FríoPorTurnos: mejoras para la presentación

Fecha: 2026-12-03. Estado: diseño aprobado en conversación; pendiente de revisión del documento.

## Objetivo y alcance

Preparar una demostración local, reproducible y comprensible del algoritmo genético, el acomodo de dos compartimentos, el comportamiento térmico y la comparación climática. Priorizar la presentación sin afirmar certificación física ni optimalidad. Preservar los cambios locales existentes y comprobarlos antes de editar archivos compartidos.

## Fase 0. Línea base

Ejecutar las suites Python y JavaScript; registrar fallos preexistentes. Reproducir el desempate NSGA-II. Medir el acomodo en rondas pequeñas, en escala-80 con el límite actual y en una variante que permita alta ocupación; registrar equipo, parámetros, carga y tiempos. Identificar informes, ejemplos y cifras guardadas que puedan quedar obsoletos.

## Fase 1. Resultados claros y corrección puntual

Mostrar directamente la gráfica de evolución del AG, etiquetando mejor aptitud de población y promedio de individuos válidos; explicar huecos y mantener los detalles secundarios desplegables. Incorporar colores accesibles, leyenda y etiquetas sin depender solo del color. Corregir el desempate NSGA-II después de reproducirlo: respetar rango y distancia de agrupamiento, prefiriendo mayor aptitud cuando proceda; probar aptitudes negativas y ausentes. Verificar que gráficas y tablas concuerdan con los informes.

## Fase 2. Acomodo y desempeño

Asignar una preferencia de compartimento por orden de parada y probar el otro si no cabe; documentar la regla concreta para números pares e impares de paradas. Para una sola parada no forzar ambos compartimentos. Conservar restricciones de ventana, masa y geometría y validar que las aperturas térmicas correspondan a la asignación real. La asignación es heurística y no garantiza reducción térmica.

Explorar posiciones bajas primero y exigir un umbral de soporte geométrico explícito, definido y documentado, con piso y superficies inferiores; decidir justificadamente si el refrigerante soporta carga. Probar piso, soporte completo y parcial, ausencia de soporte, contacto y traslapes. No afirmar resistencia estructural ni estabilidad dinámica.

Comparar el método actual con puntos candidatos o extremos deterministas, verificando límites, orientaciones, no solapamiento, soporte y calidad de carga. Registrar tiempo y cantidad cargada para ambas versiones. No prometer milisegundos ni equivalencia exacta entre heurísticas; fijar un objetivo práctico de demostración tras medir la línea base.

## Fase 3. Comparación climática sin conexión

Comparar primero los datos existentes de Tuxtla y Suchiapa: sus metadatos indican la misma celda ERA5. Preparar dos perfiles históricos distinguibles y disponibles localmente, con cobertura completa, fuente, fecha, zona horaria y carácter de reanálisis. Mantener misma carga, ruta y parámetros; si se cambian fechas, desplazar coherentemente horarios y ventanas y explicarlo. Separar perfiles sintéticos de históricos y no prometer cambio de ganador. Validar funcionamiento sin descargas en la demostración.

## Fase 4. Visor 3D

Añadir una tercera vista interactiva preservando la isométrica y el plano superior. Dibujar exterior, interiores, divisor, refrigerante y paquetes a partir de datos del informe, convirtiendo correctamente coordenadas locales por compartimento. Permitir rotación, zoom, restauración de cámara y selección de paquete con identificación, parada, prioridad, posición y datos térmicos disponibles. Diferenciar paredes y reservar una alternativa si WebGL no funciona.

Ofrecer color por parada, prioridad o estado térmico, con leyenda y señalización sin dato. Incorporar una línea de tiempo sincronizada con muestras y eventos: mostrar instante, aperturas registradas y entregas; ocultar o marcar pedidos tras su entrega. Definir y documentar la regla para muestras intermedias, sin inventar precisión ni movimiento físico no modelado.

Recomendada: Three.js local, previa revisión de versión, licencia, tamaño, CSP y compatibilidad; sin CDN en ejecución. Probar sin conexión, cambios de finalista y vista, ausencia de datos y controles accesibles.

## Fase 5. Cierre y verificación

Reevaluar demostraciones e informes afectados por el cambio de evaluador; regenerar o identificar explícitamente los históricos, revisar compatibilidad y documentar cambios de formato. Actualizar README, documentación y guion de exposición. Ejecutar suites, pruebas dirigidas de selección, geometría, soporte, asignación y eventos; comparar benchmarks; verificar cobertura climática, modos visuales, estados vacíos y operación sin red. Ensayar flujo completo y alternativa ante búsqueda lenta, sin finalistas o ausencia de WebGL.

## Entregas y dependencias

1. Línea base, gráfica, colores y NSGA-II.
2. Asignación por parada, soporte y rendimiento, con resultados regenerados cuando corresponda.
3. Par climático histórico local y reproducible.
4. Vista 3D y línea de tiempo sobre resultados coherentes.
5. Documentación, suites, benchmarks y ensayo sin conexión.

Las decisiones técnicas aún no cuantificadas (umbral de soporte, partición de paradas, muestras climáticas y objetivo de tiempo) deben resolverse con evidencia y documentarse antes de su implementación. El modelo es académico y no sustituye validación térmica o mecánica física.
