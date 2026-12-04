# Búsqueda y aptitud de Fase 3

La propuesta académica original fija el alcance. La búsqueda
usa exclusivamente el [evaluador térmico](../frioporturnos/thermal.py) construido
en Fase 2 y conserva sus [supuestos físicos](Modelo_Termico.md).

## Genotipo y decodificación

El orden de los reales es largo, ancho, alto (cm); fracción del divisor;
espesor de cuerpo, puerta 1 y puerta 2 (mm); refrigerante 1 y 2 (kg); claves de
preferencia de los paquetes en orden lexicográfico de identificador. Hay 9+n
reales y tres identificadores categóricos de material (cuerpo, puerta 1, puerta 2).

El rango dimensional es [120, min(220, vehículo_largo)], [80, min(130, vehículo_ancho)]
y [90, min(150, vehículo_alto)]. Un máximo menor al mínimo aborta el escenario.
Los espesores usan los intervalos del material elegido, sin discretización.
El material del cuerpo debe admitir también el espesor fijo del divisor tomado
de la configuración de entrada. Refrigerante y componentes se fijan por
`ThermalSettings`, igual para ambas búsquedas. El reparto del refrigerante tiene
masa total máxima igual a la disponibilidad del vehículo.

La fracción está en [10⁻⁶, 1−10⁻⁶]. Este margen numérico evita los extremos
degenerados; no supone una construcción viable ni impone tamaño mínimo de pedido.
La viabilidad interior y el volumen reservado se comprueban en el evaluador.

La decodificación usa las medidas del genotipo reparado, sin redondeo ni ajustes
posteriores a la evaluación. El evaluador deriva masa vacía, costo y dimensiones
del refrigerante. El resultado reporta tanto los genes como el candidato físico
evaluado. El material y espesor del divisor, prioridades, ventanas, recorrido,
temperaturas, parámetros térmicos y clima no evolucionan.

## Aptitud y restricciones

Para válidos, maximizar:

```text
F = wC × completitud_termica_pct / 100
    − wK × costo_MXN / referencia_costo_MXN
    − wM × masa_al_salir_kg / referencia_masa_kg
```

Los cinco parámetros son positivos. Los valores predeterminados son pesos 1,
0.2 y 0.2; costo de referencia 10000 MXN; masa de referencia igual al máximo
del escenario (100 kg en la demostración). Son referencias académicas fijas,
no precios reales ni estimaciones obtenidas de la población. Los cocientes
pueden superar uno y la aptitud válida puede ser negativa. Se modifican con
`optimization.fitness` en el JSON y se exportan en cada informe.

Cada candidato llama a `evaluate_complete`. Una excepción `InvalidDesign` se
registra como rechazo físico con el mensaje original. Si la evaluación termina,
se conserva la validez del evaluador; se anotan ausencia de carga y las primeras
violaciones térmicas por paquete. No se premia una completitud alta de un diseño
térmicamente inválido. Todos los inválidos tienen aptitud nula (`null`) y rango
de selección inferior al de cualquier válido. No se usa magnitud de violación
para ordenar inválidos. Los fallos de clima o entradas abortan con su error.

## Operadores y presupuesto

Un `random.Random(seed)` local controla todas las decisiones. Para crear un
individuo se eligen materiales equiprobables, dimensiones/espesores/claves
uniformes en sus rangos, masa total de refrigerante uniforme entre 0 y máximo,
y una fracción uniforme para repartirla. Es un muestreo explícito común a ambas
búsquedas; no se afirma que sea uniforme respecto de todos los diseños físicos.

El AG usa torneo de tres individuos con reemplazo. La selección compara primero
validez y después aptitud; los empates conservan el primer elemento obtenido.
Con probabilidad 0.9, cada real del hijo es `α a + (1−α) b`, con α uniforme
independiente por gen, y cada material se toma de uno de los dos padres al azar.
En otro caso se copia el primer padre. La mutación cambia cada real con
probabilidad 0.2 mediante ruido normal con desviación 0.1 del ancho de su
intervalo. Cada categoría también puede cambiar con probabilidad 0.2 a otra
opción admitida. Se recortan rangos según el nuevo material y se reduce
proporcionalmente la suma de refrigerante si supera el máximo. Esto no repara
acomodos ni resultados térmicos: los decide el evaluador existente.

Los dos mejores individuos se conservan como élites sin llamadas adicionales.
Los demás puestos provienen de hijos evaluados. El último grupo puede quedar
parcial para terminar exactamente en el presupuesto, incluso si este es menor
que una población. La población mínima configurable es 2; el elitismo debe ser
menor que el tamaño de población para permitir progreso.

La búsqueda aleatoria sigue muestreando independientemente con el mismo
generador de individuos. Para una semilla común comparte exactamente la población
inicial con el AG. Ambas usan un presupuesto de **llamadas al evaluador**, no
de tiempo de CPU: una propuesta inválida temprana o repetida también consume una
llamada. No hay caché, rechazo gratuito ni reevaluaciones ocultas de los élites.
Los costos computacionales de las llamadas pueden diferir. Las auditorías son
explícitas y ajenas al presupuesto; no retroalimentan ninguna búsqueda.

## Archivo, historial y reproducibilidad

Se consideran todos los válidos de toda la corrida, no solo la última generación.
Se ordenan por aptitud y, ante empate, por primera evaluación. Se conservan los
tres mejores con identidad física distinta. La identidad es SHA-256 de una
representación canónica de la configuración evaluada sin preferencias y del
acomodo ordenado por identificador. Se normalizan números equivalentes, sin
redondear ni agrupar diseños cercanos. Dos juegos de claves que producen la
misma configuración y posiciones cuentan como un único finalista.

El historial registra mejor y media de aptitud de los válidos de la población,
cantidad de válidos, nuevas evaluaciones y acumuladas, y mejor aptitud global.
Incluye élites conservados en las estadísticas de población. Con cero válidos
la media y el mejor son `null`, no cero. Para búsqueda aleatoria se registran
lotes del mismo tamaño nominal. El registro por evaluación distingue llamadas
repetidas, validez, restricciones, genes, métricas e identidad física.

El contexto copia los insumos para mantenerlos fijos durante la corrida. Un
SHA-256 vincula ronda, plantilla, catálogo, parámetros térmicos, aptitud, metadatos
y toda la serie de clima. El [verificador](../frioporturnos/verify_search.py)
comprueba esa huella y vuelve a evaluar cada genotipo finalista. Exige coincidencia
de configuración, acomodo, métricas, aptitud, eventos y todas las curvas.
Sus evaluaciones se reportan aparte como `verification_evaluations`.
Las pruebas confirman reproducibilidad exacta en Python 3.12.7 con la misma
semilla; no se promete identidad binaria entre versiones distintas de Python.

## Experimento de demostración

El [escenario separado](../examples/search_demo.json) tiene cuatro pedidos
compatibles y dos pendientes identificables. Se conservó el candidato inicialmente
insuficiente y se creó un [testigo viable](../examples/search_witness.json) sin
alterar la ronda. El testigo se verificó antes de las comparaciones y no se
inyectó en la población. Las semillas son 7, 19 y 41; población 20; presupuesto
120 por método y semilla. Se probaron 40 °C sintéticos y el perfil histórico local
de Suchiapa para el 15 de abril de 2025. Las comparaciones no desplazan fechas.

Los resultados medidos y comandos exactos están en el [README](../README.md).
La búsqueda aleatoria gana en el sintético con semilla 7; se conserva ese resultado.
Estos experimentos no demuestran superioridad general ni que se encontró el
óptimo global. La calidad térmica sigue dependiendo del modelo académico de
Fase 2. La Fase 4 podrá representar el acomodo, las curvas y la evolución sin
cambiar lo evaluado en estos informes. Esa interfaz no se implementa aquí.

## Variante evolutiva mejorada (`enhanced`)

Para mitigar las patologías de muestreo del algoritmo genético clásico (convergencia prematura, clones en el archivo de finalistas, pérdida de factibilidad ante límites estrictos y desacoplamiento de genes correlacionados), el sistema introduce la variante evolutiva opcional `enhanced`. La variante `classic` permanece como predeterminada, preservando la reproducibilidad bit a bit de los informes históricos de Fase 3 y 4.

### 1. Operadores de recombinación y selección
- **Cruce SBX (*Simulated Binary Crossover*):** Con probabilidad $p_c = 0.90$ y parámetro de distribución $\eta = 2.0$, simula la distribución de probabilidad de recombinación de un cruce monomodal en variables continuas.
- **Co-adaptación de espesores y materiales:** El espesor de pared y puertas hereda el valor del padre del cual provino el material categórico, evitando recortar arbitrariamente espesores con intervalos incompatibles entre materiales disímiles.
- **Mezcla simplex de refrigerante:** La masa total y la fracción de refrigerante se mapean a un simplex continuo $[m_1, m_2]$ con cota superior $m_1 + m_2 \le M_{\max}$. El cruce opera en este simplex decodificado y normaliza el resultado, garantizando conservación estricta de la restricción física sin penalización destructiva.
- **Torneo sin reemplazo:** La selección por torneo ($k=3$) extrae candidatos sin reemplazo durante la ronda de emparejamiento. Si la población contiene al menos dos individuos con genotipo disímil, el algoritmo prohíbe el auto-emparejamiento ($P_1 \neq P_2$), eliminando la pérdida de diversidad por clonación inadvertida durante el cruce.

### 2. Mutación adaptativa y reflexión de fronteras
- **Reflexión en límites de caja:** Cuando la perturbación gaussiana supera los límites $[l_i, u_i]$, el valor no se trunca artificialmente en la frontera; se refleja hacia el interior del intervalo admisible ($x' = 2u - x$ o $x' = 2l - x$), evitando la acumulación de densidad probabilística en los bordes del espacio de diseño.
- **Escalado adaptativo por estancamiento:** La escala de desviación estándar $\sigma_g = \sigma_0 \cdot s(g)$ decae exponencialmente según las generaciones consecutivas sin mejora global en la mejor aptitud:
  $$s(g) = s_{\min} + (1 - s_{\min})\exp\left(-\frac{g_{\text{estancado}}}{\tau}\right)$$
  con $\sigma_0 = 0.10 \cdot (u_i - l_i)$, $s_{\min} = 0.25$ y $\tau = 5$ generaciones. Esto transiciona dinámicamente la búsqueda desde exploración amplia hacia refinamiento local (*fine-tuning*).

### 3. Gradiente de factibilidad ante escasez de válidos
- Cuando una generación no posee individuos físicamente válidos (frecuente en escenarios con vehículos restrictivos o refrigerante escaso), el algoritmo clásico clasifica a todos con aptitud nula (`null`) y realiza una deriva aleatoria no informada.
- La variante `enhanced` asigna un rango de selección negativo proporcional a la suma de violaciones de temperatura y exceso volumétrico:
  $$F_{\text{inviable}} = -\sum_{p \in \text{paquetes}} \max(0, T_p - T_{\max, p}) - \lambda_{\text{geom}} \Delta V$$
  Esto induce una presión de selección direccionada hacia la frontera del espacio factible, permitiendo recuperar poblaciones viables donde el algoritmo clásico colapsa.

### 4. Archivo finalista con nichos de diversidad fenotípica
- El archivo de finalistas (`FinalistArchive`) descarta soluciones redundantes mediante una distancia euclidiana métrica normalizada en el espacio fenotípico (dimensiones normalizadas, espesores y masas relativas de refrigerante):
  $$d(A, B) = \frac{1}{\sqrt{D}} \left\| \hat{x}_A - \hat{x}_B \right\|_2$$
- Un candidato válido sólo ingresa al archivo si $d(A, B) \ge d_{\min} = 0.08$ respecto a todos los miembros existentes con aptitud superior o igual, o si su aptitud supera la del miembro más cercano en el nicho. Esto garantiza que los finalistas reportados ofrezcan alternativas de ingeniería genuinamente diferenciadas y no variantes idénticas a escala milimétrica.

### 5. Presupuesto sugerido y activación
- CLI: `--variant enhanced --budget 500` en [`frioporturnos/optimize.py`](../frioporturnos/optimize.py).
- API Web / Editor: Parámetro `"algorithm_variant": "enhanced"` en la solicitud JSON enviada a `/api/solve`. Se expone el botón de presupuesto sugerido (500 evaluaciones) en la interfaz gráfica.

### 6. Desacoplamiento algorítmico bi-nivel (`packing_policy`)
- **Evolución estándar (`preference_genes`, predeterminado):** Los $n$ genes de empaque $r_{9 \dots 9+n-1} \in [0, 1]$ evolucionan conjuntamente con la caja mediante mutación y cruce, ordenándose con `argsort`.
- **Modo bi-nivel (`bilevel`):** Desacopla la optimización continua de la estiba combinatoria 3D. Se calcula un vector de claves de preferencia determinista y voraz $k_p^* \in [0.02, 1.0]$ ordenado por $(-\text{prioridad}, -\text{volumen}, \text{id})$. Los operadores SBX y mutación actúan estrictamente sobre los 9 genes físicos y 3 materiales, reduciendo la dimensionalidad activa de $12 + n$ a 12 variables constantes y eliminando la deriva neutral en el ordenamiento de carga.
- Activación en CLI: `--packing-policy bilevel`. En API JSON: `"packing_policy": "bilevel"`.

### 7. Modelo de capacitancia térmica (`capacity_model`)
- **Fija (`fixed`, predeterminada):** $C_{\text{comp}} = 8\,000\text{ J/K}$ por compartimento. Conserva idénticas las huellas SHA-256 de auditoría histórica de Fase 3.
- **Dinámica (`dynamic`):** $C_{\text{comp}, i}$ se calcula dinámicamente según el volumen interior y la masa superficial interna de las paredes, escalando la inercia térmica en función del tamaño del contenedor diseñado.
- Activación en CLI: `--capacity-model dynamic`. En API JSON: `"capacity_model": "dynamic"`.

## Variante multiobjetivo Pareto (`nsga2`)

Para eliminar la dependencia de ponderaciones escalares arbitrarias ($w_1, w_2, w_3, C_{\text{ref}}, M_{\text{ref}}$) y encontrar el verdadero frente de soluciones no dominadas, el sistema incorpora el algoritmo multiobjetivo **NSGA-II** (*Non-dominated Sorting Genetic Algorithm II*, Deb et al., 2002).

### 1. Vector de objetivos en competencia
La optimización busca simultáneamente:
1. $f_1(\mathbf{x}) = \text{completitud\_termica\_pct} \in [0, 100]\%$ (**Maximizar**)
2. $f_2(\mathbf{x}) = \text{costo\_MXN} \in \mathbb{R}^+$ (**Minimizar**)
3. $f_3(\mathbf{x}) = \text{masa\_kg} \in \mathbb{R}^+$ (**Minimizar**)

### 2. Dominancia de Pareto restringida (*Feasibility-First*)
Un candidato $A$ domina a $B$ ($A \prec B$) según las reglas rigurosas de Deb:
1. Si $A$ es factible (válido térmicamente) y $B$ es inviable, $A \prec B$.
2. Si ambos son inviables, $A \prec B$ si su penalización de violación de restricciones es estrictamente menor: $\text{violation}(A) < \text{violation}(B)$.
3. Si ambos son factibles, $A \prec B$ si $A$ no es peor que $B$ en ningún objetivo ($f_1(A) \ge f_1(B)$, $f_2(A) \le f_2(B)$, $f_3(A) \le f_3(B)$) y es estrictamente mejor en al menos uno.

### 3. Ordenamiento rápido no dominado y distancia de agolpamiento
- **Partición en frentes de Pareto ($F_0, F_1, \dots$):** Algoritmo $O(M N^2)$ que descompone la población combinada $R_t = P_t \cup Q_t$ ($2N$ individuos) en capas jerárquicas de no dominancia.
- **Distancia de agolpamiento (*Crowding Distance*):** La distancia suma separaciones normalizadas vecino a vecino por objetivo; no es euclidiana. El eje constante no aporta distancia ni extremos. Si hay un extremo empatado, solo la primera evaluación del grupo recibe $\infty$ por ese eje. La contribución interior se reparte entre individuos con el mismo valor; permutar el registro no cambia esas distancias.
- **Operador de comparación agolpada ($\prec_n$):** En los torneos de selección, se prefiere menor rango de frente; a igual rango, mayor distancia de agolpamiento.

### 4. Selección ambiental elitista generacional $(\mu + \lambda)$
La población de la siguiente generación $P_{t+1}$ se llena frente por frente. El frente que supera la capacidad $N$ se trunca ordenando sus miembros por distancia de agolpamiento descendente, preservando tanto las soluciones extremas como las regiones con mayor dispersión y compromiso en el frente de Pareto.

### 5. Archivo de finalistas multiobjetivo
`FinalistArchive(use_pareto=True)` almacena las soluciones no dominadas globales de toda la búsqueda. Los hasta 3 finalistas exportados priorizan las alternativas del frente $F_0$ con máxima distancia de agolpamiento y diversidad fenotípica, brindando al ingeniero logístico un abanico claro de disyuntivas: máximo cumplimiento térmico, mínimo costo o menor masa transportada.

### 6. Activación y verificación
- CLI: `--variant nsga2` en [`frioporturnos/optimize.py`](../frioporturnos/optimize.py). Compatible con `--packing-policy bilevel` y `--capacity-model dynamic`.
- API Web / Editor: `"algorithm_variant": "nsga2"` en la solicitud JSON.
- Auditoría: Todos los informes generados con `nsga2` son auditables de forma independiente mediante [`frioporturnos/verify_search.py`](../frioporturnos/verify_search.py).

## Identidad aproximada y reproducción de auditoría

Los finalistas se deduplican por configuración y acomodo con valores numéricos redondeados a seis decimales en las unidades de entrada; la firma ignora las claves de preferencia, pero distingue material y posiciones. Esta resolución es una convención de visualización, no una tolerancia mecánica certificada. El identificador exacto original se conserva para trazabilidad. El conteo de diseños distintos del registro sigue usando identidad exacta y puede diferir de la cantidad de alternativas mostradas.

Para una comprobación más fuerte, el verificador CLI acepta `--replay`: vuelve a ejecutar cada búsqueda con la semilla y parámetros registrados y compara registros, historia y finalistas, además de reevaluar estos últimos. Consume de nuevo el presupuesto de cada método, no es prueba de realidad física y requiere la misma versión del programa, insumos y entorno numérico. Los informes antiguos o generados con otra versión pueden no reproducirse; sin `--replay` se comprueban finalistas y consistencia estructural disponible, no toda la evolución.

## Acomodo geométrico y compartimentos

Los pedidos se procesan por sus claves de preferencia; la primera mitad de las
paradas (redondeada hacia arriba) prefiere C1 y el resto C2. Si un pedido no
cabe en su compartimento preferido, se intenta el otro. Con una sola parada se
prefiere C1. La regla es heurística: no garantiza minimizar aperturas ni mejorar
la temperatura. La capacidad, masa y horario siguen siendo restricciones.

La heurística determinista explora puntos candidatos ordenados por altura, X e Y;
no es un empacador exhaustivo ni garantiza carga máxima. Se requiere apoyo
geométrico de la base completa (tolerancia absoluta de altura y tolerancia
relativa de fracción de área `1e-8`) en piso o en la
unión de superficies coplanares inferiores. El refrigerante se idealiza como
bloque rígido portante o con bandeja portante: esto es una hipótesis de la
simulación, **no** una validación de resistencia del refrigerante o de una
bandeja. No se calculan esfuerzos, vibración ni estabilidad durante el viaje.

## Descarga antes de aceptar un finalista

`unloading.py` usa el orden declarado de paradas. Una puerta se modela
como abertura rectangular a sección interior completa: C1 hacia −X,
C2 hacia +X. El paquete conserva posición transversal y orientación;
el prisma barrido hacia la abertura no puede tocar el volumen interior
de una caja que permanece ni de una reserva. Se admite contacto de caras.
Se verifica apoyo inicial de cada paquete y, tras cada retiro, se vuelven a
evaluar las bases afectadas y se hereda la evidencia de las demás.

Entre los pedidos de la parada actual se busca el primer retiro permitido
por puerta y por identificador estable. No mueve ninguna otra caja ni adelanta
entregas. Si ningún retiro es admisible, se descarta el acomodo con
puerta, parada, pedido y motivo. Una búsqueda fallida no descarta toda
maniobra real posible. El informe guarda dimensiones de abertura y paquete,
barrido, apoyo mínimo y bases revalidadas después de cada retiro.

## Conteos de la candidata

`evaluations_performed = valid_evaluations + invalid_evaluations + not_evaluated`.
Los duplicados consumen presupuesto y se cuentan como subconjunto. Cada
intento evalúa su candidato una vez; el fallo de integración queda
`not_evaluated`. `trace_reevaluations` son reevaluaciones **posteriores** de
archivo sin realimentar la búsqueda. El verificador y replay tienen conteos
propios. En NSGA-II, `representative` y `best_observed_fitness` no se
intercambian. `finalist_display_status` distingue completo, parcial y vacío.

### Medición histórica de referencia

`python3.11 scripts/benchmark_acomodo.py` comparó en un checkout Git el evaluador del commit
`0324a4c` con el del árbol auditado usando el escenario sintético, tres repeticiones y la
mediana. En una medición local en macOS arm64 con Python 3.11.15, sin
aislación de otros procesos, con 80 pedidos y límite 1000 kg, ambos cargaron
80: 0.791 s antes frente a 0.119 s después. Con límite de 110 kg cargaron 21:
0.00665 s antes frente a 0.00601 s después. Con 4 pedidos cargaron 4: 0.00037 s
antes frente a 0.00071 s después. Los tiempos varían con equipo y carga; la
implementación nueva aplica restricciones de soporte que la anterior no tenía,
por lo que no son algoritmos semánticamente equivalentes. Esta muestra no
representa todos los tamaños, geometrías ni comportamientos térmicos.

La medición de la candidata y la repetición exacta se documentan en [Evidencia](evidencia-candidata.md).
