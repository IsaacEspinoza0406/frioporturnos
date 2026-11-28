# FríoPorTurnos

**Propuesta de proyecto final · Fundamentos de Inteligencia Artificial**  
**Técnica · Algoritmo genético con simulación térmica**

## 1. Contexto de la problemática

Un centro de distribución agrupa paquetes refrigerados para una ronda de reparto en vehículo. La carga se coloca en un contenedor térmico de gran capacidad montado sobre el vehículo, con dos compartimentos y puertas independientes. La cantidad de paquetes, su tamaño y su urgencia cambian de una salida a otra. También cambia la temperatura exterior según la localidad, la fecha y la hora. En cada parada se retiran los pedidos de ese destino. Los demás permanecen en el contenedor hasta su entrega.

## 2. Problemática

Un contenedor puede quedar sobredimensionado para una ronda ligera o ser insuficiente cuando se acumulan decenas de paquetes de distintos tamaños. El exceso de aislamiento o refrigerante puede aumentar el costo, el peso y el espacio ocupado. Una configuración insuficiente puede dejar que un paquete se caliente demasiado o que se enfríe por debajo de su límite permitido. Cuando la carga excede la capacidad de transporte, también importa decidir qué paquetes se envían y cuáles quedan pendientes. Incluso si un paquete cabe y conserva su temperatura, la ronda puede llegar fuera del horario de recepción del cliente.

La pregunta del proyecto es **qué diseño de contenedor conviene generar y qué paquetes puede transportar en una ronda, dado el clima de referencia, las restricciones de carga y la prioridad de las entregas**.

## 3. Nombre largo

Sistema de optimización mediante algoritmos genéticos del diseño de un contenedor térmico de gran capacidad y la selección de paquetes para una ronda de reparto refrigerado.

## 4. Nombre corto

FríoPorTurnos.

## 5. Descripción del proyecto

Se desarrollará un simulador que reciba una lista de **1 a n paquetes** listos para salir del congelador, sus prioridades, una secuencia de paradas, las ventanas de recepción y el escenario climático. Cada individuo del algoritmo genético representará una propuesta de contenedor de carga con dos compartimentos y puertas independientes, junto con un orden de preferencia para cargar los paquetes. El algoritmo generará la geometría dentro de los rangos de diseño y del espacio de carga disponible en el vehículo. El contenedor se diseñará como un módulo de carga transportado por el vehículo.

La población inicial se generará aleatoriamente a partir de los rangos de diseño y el catálogo de materiales. Cada propuesta se evaluará con las mismas condiciones del escenario. La selección, el cruzamiento y la mutación producirán nuevas combinaciones. El sistema conservará los diseños válidos con mejor aptitud y mostrará cómo cambia el resultado al repetir la optimización con otro clima u otros pedidos.

Cada ejecución resuelve **una sola salida con varias paradas**. La secuencia y las horas previstas de entrega se fijan como entrada del escenario. Antes del acomodo, se comprueba si la hora prevista de cada entrega cae dentro de la ventana de recepción del cliente. Si queda fuera de la ventana, el paquete se marca como pendiente por horario y no ocupa espacio en el contenedor. Los pendientes siguen contando en la completitud y se omite su descarga. El reloj de la ronda conserva los tiempos de referencia. Por ejemplo, una parada prevista a las 15:45 no permite incluir un pedido cuyo cliente recibe de 15:00 a 15:30.

## 6. Variables de decisión

| Decisión que toma el algoritmo | Valores y efecto |
| --- | --- |
| Largo, ancho y alto exteriores | Tres valores reales. Largo de **120 a 220 cm**, ancho de **80 a 130 cm** y alto de **90 a 150 cm**. El algoritmo elige una medida para cada dimensión dentro de esos límites. |
| Posición relativa del divisor | Un valor real entre 0 y 1, limitado a posiciones construibles. Reparte el espacio interior entre ambos compartimentos. |
| Espesor del aislamiento | Tres valores reales en milímetros, uno para el cuerpo y uno para cada puerta. Afectan la transferencia de calor y el espacio disponible. |
| Masa de refrigerante por compartimento | Dos valores reales en kilogramos. Afectan la capacidad de enfriamiento, el peso inicial y el espacio disponible. |
| Material aislante | Un identificador del catálogo para el cuerpo y uno para cada puerta. Es una decisión categórica que afecta el costo, el peso y la transferencia de calor. |
| Preferencia de carga por paquete | Un valor real de 0 a 1 por paquete. El programa usa esas claves para ordenar el intento de acomodo de los paquetes con un horario compatible. |

**Escala del escenario.** Los rangos propuestos permiten un volumen exterior geométrico de **0.864 a 4.29 m³** antes de descontar las paredes, el divisor, el aislamiento y el refrigerante. Son parámetros iniciales de simulación. El máximo de cada dimensión puede reducirse según el espacio disponible en el vehículo. Si el vehículo admite 200 cm de largo, por ejemplo, el algoritmo trabaja de 120 a 200 cm en ese eje.

Con **n paquetes**, un individuo tiene **9 + n valores reales y 3 identificadores de material**. Las claves de preferencia las cambia el algoritmo. La urgencia y la ventana de recepción de cada pedido vienen de la entrada y permanecen fijas durante la ejecución.

El programa reserva el espacio del refrigerante e intenta acomodar cada paquete siguiendo el orden de preferencia. Comprueba largo, ancho y alto, y que los objetos no se superpongan. Puede usar primero el compartimento que corresponda mejor al orden de entrega e intentar el otro si el paquete no cabe. Los paquetes sin espacio quedan pendientes. El acomodo producido determina qué puerta se abre en cada entrega.

## 7. Variables a optimizar

- **Costo estimado de configuración (MXN).** Suma del costo de los materiales según el volumen utilizado, el costo de los componentes fijos y el costo del refrigerante usado en la salida, con los valores del catálogo.
- **Masa total al salir (kg).** Suma del contenedor, el aislante, el refrigerante y los paquetes cargados. Sirve para evaluar la carga que añade el módulo al vehículo y se complementa con los límites de tamaño y masa del escenario.
- **Completitud ponderada del envío (%).** Suma de las prioridades de los paquetes que caben, conservan su rango térmico y tienen un horario de entrega compatible, dividida entre la suma de las prioridades de todos los paquetes solicitados, multiplicada por 100. Los pendientes reducen la completitud, especialmente cuando tienen prioridad alta. También se reporta la cantidad de paquetes entregados sobre el total.

## 8. Objetivos de optimización

- **Minimizar** el costo estimado de configuración.
- **Minimizar** la masa total al salir.
- **Maximizar** la completitud ponderada del envío.

La **conservación del rango térmico** es una restricción obligatoria. Desde la salida hasta la entrega, cada paquete cargado debe permanecer dentro de su intervalo de temperatura permitido en la simulación. También se comprueba que haya al menos un paquete cargado, que puertas y divisores sean compatibles con la geometría y que el contenedor respete el espacio de carga y la masa máxima del escenario, así como el refrigerante disponible. Los diseños que incumplan estas condiciones quedan fuera de los finalistas.

Para ordenar los diseños válidos se normalizarán el costo y la masa con referencias fijas para el escenario. La función de aptitud premiará la completitud y descontará el costo y la masa normalizados, con pesos positivos definidos antes de iniciar. Como ejemplo académico, las prioridades podrían valer 5, 3 y 1. Si dos diseños dejan pendiente un solo paquete, dejar uno de prioridad 5 reduce más la completitud que dejar uno de prioridad 1.

## 9. Base de conocimiento

- **Catálogo de materiales.** Conductividad térmica, densidad, costo por unidad de volumen y rangos de espesor. Se pueden incluir espumas aislantes disponibles como opciones de simulación y registrar si cada valor proviene de una ficha técnica o es un supuesto.
- **Catálogo de clima histórico.** Temperaturas exteriores horarias de **2025** para Tuxtla Gutiérrez y Suchiapa, propuestas como localidades iniciales. El sistema consultará la fecha y las horas del perfil histórico elegido, en horario local, y usará los valores durante toda la simulación. Por ejemplo, para un escenario de Suchiapa del 15 de abril de 14:00 a 17:00 se utilizará ese tramo del 15 de abril de 2025. El dataset se podrá sustituir para evaluar otro periodo o localidad.
- **Catálogo de refrigerante y componentes.** Densidad, costo y capacidad de enfriamiento estimada del refrigerante, además de geometría, masa y costo de los componentes fijos.
- **Reglas de simulación.** Acomodo, transferencia de calor, efecto de aperturas, cálculo de costo, evaluación térmica y cálculo de aptitud.

Los catálogos permanecen fijos durante una ejecución. Contienen las propiedades de las opciones disponibles. **Las configuraciones del contenedor las genera el algoritmo.** Para el clima se propone usar series horarias de reanálisis como referencia, identificadas por fuente, lugar y periodo. Son insumos para simular y comparar, sin representar una medición en el interior del contenedor ni un pronóstico para una entrega futura.

## 10. Entradas al sistema

- Localidad, fecha o perfil histórico de referencia y hora de salida.
- Lista de paquetes con identificador, dimensiones, masa, temperatura inicial, límites mínimo y máximo de temperatura, prioridad, parada de entrega y ventana de recepción acordada con el cliente.
- Secuencia de paradas, hora prevista de entrega en cada una, duración del recorrido y tiempo estimado de las aperturas.
- Largo, ancho y alto disponibles en el espacio de carga del vehículo, masa máxima permitida para el contenedor cargado, refrigerante disponible y pesos de los objetivos.

## 11. Salidas esperadas del sistema

- **Gráficas de la mejor aptitud y la aptitud promedio por generación**, con la cantidad de diseños válidos para dar contexto cuando una generación tenga pocos.
- **Planos de los tres mejores individuos válidos y distintos**, con dimensiones, ubicación del divisor, material, espesor, refrigerante y acomodo de paquetes.
- **Curvas estimadas de temperatura por paquete para cada finalista**, con límites térmicos, marcas de apertura y momento de entrega.
- **Tabla comparativa** de costos, masa al salir, dimensiones, completitud ponderada y aptitud. Se identificarán los paquetes enviados y pendientes, con su prioridad y el motivo, por ejemplo, horario incompatible o falta de espacio.
- **Comparación entre escenarios climáticos** con la misma carga y ruta. Si una ejecución encuentra menos de tres diseños válidos, se muestran los encontrados y se indica cuántos faltaron.

## Cómo se evaluará una configuración

1. El programa consulta el perfil de temperatura exterior de la ronda.
2. Genera un contenedor con los genes del individuo, reserva el volumen del refrigerante y acomoda mediante las claves de carga los paquetes cuyo horario es compatible.
3. Simula la temperatura por intervalos. El modelo simplificado estima el intercambio de calor según superficie, material, espesor y diferencia de temperatura. Introduce una entrada adicional de calor o frío exterior al abrir la puerta correspondiente y descuenta del refrigerante la capacidad de enfriamiento utilizada.
4. Revisa durante el trayecto los límites térmicos de cada paquete hasta su entrega. Calcula costo, masa y completitud de los diseños válidos para ordenar sus resultados.
5. Usa esos resultados para seleccionar individuos, cruzar sus características y aplicar mutaciones que exploren otros valores.

La búsqueda crece al combinar dimensiones, espesores, refrigerante, materiales y prioridades de acomodo. Como ilustración, **cinco valores de prueba para cada uno de los nueve genes físicos y tres materiales posibles para cada una de las tres piezas producen 52 734 375 combinaciones físicas brutas**, antes de aplicar restricciones o considerar el orden de carga. El algoritmo explora una parte de ese espacio mediante un presupuesto de evaluaciones. Su desempeño puede compararse con una búsqueda aleatoria que use el mismo evaluador y presupuesto.

## Demostración para la presentación

Se compararán dos perfiles históricos de 2025, uno relativamente fresco y otro cálido, con la misma carga y la misma ruta. En un segundo escenario se simulará una ronda de **hasta 80 paquetes de tamaños y prioridades variados** para observar el acomodo y la selección bajo el límite del vehículo. También se mostrará qué pedidos quedan fuera por horario y qué cambia si se modifica la hora de una parada como entrada del escenario.

El proyecto se puede presentar íntegramente mediante simulación. Una maqueta a escala con cargas de prueba y sensores puede servir para ilustrar las aperturas independientes y contrastar el modelo con mediciones. Los resultados del proyecto describirán el comportamiento estimado bajo los supuestos del simulador.

## Guion breve para explicar al profesor

> FríoPorTurnos resuelve una sola ronda de reparto. Le damos una carga de paquetes con distintos tamaños y prioridades, el espacio disponible en el vehículo, una ruta con tiempos fijos, los horarios de recepción y un perfil de temperaturas históricas de 2025. El algoritmo genera configuraciones de un contenedor de gran capacidad y decide en qué orden intentar acomodar los paquetes que pueden entregarse a tiempo. Prueba dimensiones, materiales, espesores y refrigerante para buscar diseños que mantengan el rango térmico, cuesten menos, sean manejables y envíen la mayor parte de la carga prioritaria. Al final mostramos los tres mejores diseños, cómo se acomodan los paquetes, cuáles quedan pendientes y cómo evoluciona su temperatura. Si cambiamos el clima, volvemos a optimizar con esa nueva referencia.

## Referencias técnicas

- [Open-Meteo · Archivo de datos meteorológicos históricos y temperatura horaria de referencia](https://open-meteo.com/en/docs/historical-weather-api).
- [Optimización de una caja aislada usando un algoritmo genético y un modelo térmico](https://pubmed.ncbi.nlm.nih.gov/18272266/).
