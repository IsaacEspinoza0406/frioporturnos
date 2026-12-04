# Evidencia de aceptación de la candidata

Las cifras son estimaciones del simulador. Los archivos de evidencia se
entregan aparte del paquete de código; los comandos se reproducen desde el
[README](../README.md) y la [guía offline](entrega-offline.md).

## Demostraciones nuevas

Resultados del primer finalista salvo el caso de ambas puertas
(finalista 3). Los intervalos de ambiente son de la ronda completa;
los de paquetes son desde su salida a su entrega.

| Caso | Ambiente °C | Paquetes °C | Costo MXN | Masa al salir kg | Cargados / entregados / solicitados | Completitud ponderada |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Toluca 15/04/2025 | 20,10 a 24,10 | −20,00 a −11,94 | 2 539,16 | 35,47 | 4 / 4 / 4 | 100 % |
| Tuxtla 15/04/2025 | 29,10 a 32,50 | −20,00 a −10,20 | 2 539,16 | 35,47 | 4 / 4 / 4 | 100 % |
| Centro 11:00 | 22,80 a 28,30 | −20,00 a −11,32 | 2 539,16 | 35,47 | 4 / 4 / 4 | 100 % |
| Centro 11:45 | 22,80 a 28,30 | −20,00 a −12,19 | 2 960,13 | 36,89 | 3 / 3 / 4 | 75 % |
| Escala heterogénea, límite 110 kg | 22,80 a 28,30 | −20,00 a −14,00 | 2 302,73 | 109,05 | 20 / 20 / 80 | 33,61 % |
| Dos paradas, C1 y C2 | 22,80 a 28,30 | −20,00 a 20,42 | 2 901,69 | 32,24 | 2 / 2 / 2 | 100 % |

El par de clima cambia solo el perfil elegido y conserva todas las horas
locales y UTC; semilla 41, población 20, 120 intentos. El margen del primer
finalista cae de **1,9384 a 0,1951 °C** aunque no cambian carga, entrega, costo
ni masa. En el horario solo se cambia la llegada; `Pedido-01` queda fuera por
`horario`. En escala, los otros 60 se clasifican como pendientes por
`masa`. En puertas se registran Parada-A/C1 a las **10:40 local** y
Parada-B/C2 a las **11:20 local**.
Cada retiro tiene paso, puerta y verificación de apoyo remanente en el JSON.

## Estrés sintético y prueba térmica

- **Entrada ligera 80/80**: 80 cajas de 16 × 16 × 16 cm de 0,01 kg cada una,
  rango ±40 °C, 12 h, límite total de 110 kg, cuatro intentos, Aguascalientes.
  Candidato 1: **80 cargados, 80 evaluados, 80 entregados, 31,875 kg**, 80
  retiros verificados. Los tres finalistas superaron el cupo: 200 162 puntos
  conservados, incluidos eventos, y 208 196 pasos omitidos por finalista.
  La corrida completó los cuatro intentos y el replay reprodujo sus
  finalistas. El JSON HTTP de tres finalistas mide 109 703 725 bytes; este
  caso límite es voluminoso deliberadamente y no sustituye la demo realista.
- **Convergencia en el mismo diseño**: margen con paso máximo 60/30/5/1 s:
  +0,005524/−0,000505/−0,005462/−0,006249 °C. Cambia el dictamen a partir
  de 30 s; entre 5 y 1 s la diferencia es 0,000787 °C. No se usa este caso
  como solución defendible. Los límites inclusivos no se relajan: se informa
  el margen firmado y se advierte al usuario cerca de cero.
- **Balance**: en ese ensayo el residuo máximo de paso fue inferior a
  4×10⁻¹¹ J y el de apertura inferior a 8×10⁻¹² J; se agotaron 18 kJ
  por cámara sin reserva negativa. Son balances del modelo, no validación
  con sensores. Las regresiones también cubren una integración no
  completada con estado no evaluado.

## Comparación de algoritmos

`comparar_entrega.py`, escenario de recuperación térmica con extracto
real de Hermosillo, semilla 7, 19 y 41, presupuesto **120 por método y
semilla**, población 20. Evaluador, política `preference_genes` y población
inicial iguales; la secuencia aleatoria completa coincide entre variantes.
La tabla muestra válidos/120 y aptitud escalar máxima observada (no
la aptitud del representante NSGA-II).

| Método | Semilla 7 | Semilla 19 | Semilla 41 |
| --- | --- | --- | --- |
| Aleatoria en los tres pares | 0 / — | 0 / — | 1 / 0,76532 |
| AG clásico | 0 / — | 0 / — | 0 / — |
| AG mejorado | 29 / 0,78641 | 14 / 0,71092 | 16 / 0,73628 |
| NSGA-II | 6 / 0,75916 | 22 / 0,74972 | 4 / 0,71854 |

El frente conjunto no dominado tiene 3, 2 y 1 vectores de objetivos por
semilla. El mejorado alcanza los 3 de la semilla 7, NSGA-II los 2 de la
19, y la aleatoria el único de la 41. Estas son métricas empíricas con la
misma escala en cada par, no comparaciones contra un frente óptimo. Los
detalles registran los frentes por método, duplicados, no evaluados y
objetivos. Las pruebas del catálogo comparan además bi-nivel con aleatoria
usando la misma política fija, sin exigir que gane.

## Rendimiento con la carga exacta de auditoría

M1 macOS arm64, Python 3.11.15. Mediana y p95 en segundos (p95 por rango
más cercano; muestras pequeñas). Se conserva el mismo request y los mismos
genes, no se escoge una ronda más fácil ni se cambia el límite sintético de 1 000 kg.

| Medición | n | Base mediana / p95 | Candidata mediana / p95 |
| --- | ---: | ---: | ---: |
| Evaluación directa de la auditoría (individuo 1) | 12 | 0,1472 / 0,1584 | 0,1238 / 0,1383 |
| Corrida pareada 8 AG + 8 aleatoria | 5 | 2,5449 / 3,0200 | 2,6022 / 2,7419 |
| Evaluación directa adicional del mismo individuo 8 en ambos evaluadores | 12 | 0,0781 / 0,0923 | 0,0814 / 0,0832 |

El individuo 1 de auditoría cargaba y evaluaba 80/80; la candidata **rechaza
su acomodo** por corredor obstruido y no integra su térmica. Su menor
tiempo directo no mide aceleración térmica. La mediana de corrida subió
≈2,3 %, con p95 menor en esta muestra; el trabajo ahora incluye geometría y
reevaluación de trazas fuera del presupuesto. El individuo 8, válido en
ambos y con 80/80, muestra un costo de mediana de ≈4 % en esta muestra corta.
El JSON de la comparación exacta pasó de **8 061 843 a 1 004 246 bytes**:
la base guardó tres finalistas por método y la candidata solo un finalista
aleatorio 80/80 (el AG tuvo ocho acomodos rechazados; la aleatoria siete).
No se presenta ese ahorro como compresión. El estrés ligero de 12 h es
otro caso y su JSON mucho mayor se conserva como evidencia separada.

Los tres benchmarks preexistentes se repitieron: recuperación 5,172 → 2,038 s,
escala bi-nivel 8,471 → 5,959 s y Pareto 3,281 → 1,914 s (una corrida de cada;
sin inferencia estadística). La línea base leyó los snapshots descargados;
los extractos actuales conservan esas temperaturas en las ventanas usadas.
Cambian geometría/crowding y conteos; no son algoritmos semánticamente
idénticos. La muestra de auditoría de acomodo preliminar está en la matriz.
