# FríoPorTurnos — aplicación local y cuatro fases

Proyecto final de Fundamentos de Inteligencia Artificial. Fuente de verdad:
[propuesta actualizada](docs/FrioPorTurnos_Propuesta_Actualizada.md), único documento
encontrado en la revisión inicial. Se conserva sin modificaciones. No se encontraron
instrucciones AGENTS.md ni un stack previo. No se detectaron contradicciones que
impidan esta fase; las convenciones todavía no definidas se explicitan abajo.

## Ejecutar en PowerShell

Requiere Python 3.10 o posterior (verificado con 3.12.7). No requiere pip ni paquetes
externos. Desde la carpeta del proyecto:

Para abrir la aplicación de la exposición:

```powershell
python -m frioporturnos.webapp
```

Abre **http://127.0.0.1:8000/** en tu navegador. Mantén esa terminal abierta;
`Ctrl+C` detiene el servidor. Si el puerto está ocupado:

```powershell
python -m frioporturnos.webapp --port 8001
```

En ese caso abre http://127.0.0.1:8001/. Solo escucha en `127.0.0.1`. No requiere
internet, instalación de paquetes ni un servicio externo. Los comandos anteriores
de las Fases 1–3 siguen disponibles:

```powershell
python --version
python -m frioporturnos examples/synthetic.json
python -m frioporturnos examples/synthetic.json --json
python -m unittest discover -s tests -v
```

Entorno virtual opcional, sin instalar dependencias ni activar scripts:

```powershell
python -m venv --without-pip .venv
.\.venv\Scripts\python.exe -m frioporturnos examples/synthetic.json
```

Algunas distribuciones MSYS usan `.venv/bin/python.exe` en lugar de `Scripts`.
El intérprete instalado en esta máquina es `C:/msys64/ucrt64/bin/python.exe`;
`pip`, `py`, `pdftotext` y `rg` no estaban disponibles; Git y Node sí.
La terminal emite UTF-8, incluso al redirigir el resultado JSON.

## Estructura y API

- [models.py](frioporturnos/models.py): ronda, paradas, paquetes, vehículo y candidato.
- [evaluation.py](frioporturnos/evaluation.py): validación, geometría y acomodo determinista.
- [io.py](frioporturnos/io.py): conversión de JSON a modelos.
- [__main__.py](frioporturnos/__main__.py): terminal, salida legible o JSON.
- [synthetic.json](examples/synthetic.json): ronda y candidato completamente sintéticos.
- [test_phase1.py](tests/test_phase1.py): pruebas con unittest.

```python
from frioporturnos.io import load_inputs
from frioporturnos import evaluate, validate_geometry

ronda, candidato = load_inputs("examples/synthetic.json")
espacios = validate_geometry(candidato, ronda)
resultado = evaluate(ronda, candidato)
```

`InputError` indica entradas incoherentes; `InvalidDesign` indica un candidato
físicamente inviable. La terminal escribe el diagnóstico a stderr y devuelve 2.
Un resultado sin paquetes cargados queda señalado como no elegible para finalistas.
Ningún resultado de Fase 1 certifica validez térmica.

## Convenciones y decisiones técnicas

Unidades: dimensiones y coordenadas en cm; espesores en mm; masas en kg;
temperaturas en °C; aperturas en segundos. Fechas ISO 8601 completas sin offset,
interpretadas como horario local de America/Mexico_City; se permiten rondas que
crucen medianoche mediante sus fechas completas. Las paradas deben estar en
secuencia y entre salida y fin. No se recalculan horas ni se esperan ventanas.
Los extremos de las ventanas de recepción están incluidos.

Geometría rectangular: X es largo, Y ancho y Z alto. Cada compartimento tiene
origen local (0,0,0). Se suponen puertas en extremos opuestos de X y un divisor
transversal a X de espesor fijo explícito, que no añade un gen al futuro algoritmo.
El espesor del cuerpo incluye toda la pared lateral y el de cada puerta toda su
sección; no se descuenta dos veces una pared en los extremos:

```text
Lútil = Lexterior - (puerta1_mm + puerta2_mm + divisor_mm) / 10
Winterior = Wexterior - 2 * cuerpo_mm / 10
Hinterior = Hexterior - 2 * cuerpo_mm / 10
L1 = fracción * Lútil; L2 = (1 - fracción) * Lútil
```

La fracción debe estar estrictamente entre 0 y 1, todos los espacios deben ser
positivos y el refrigerante debe caber. Los rangos exteriores son inclusivos:
120–220, 80–130, 90–150 cm; además se aplica el máximo de cada eje del vehículo.
No se gira el contenedor dentro del vehículo. No se impone un tamaño mínimo de
compartimento adicional; un paquete que no cabe queda pendiente.

Cada refrigerante se representa mediante un bloque fijo de dimensiones explícitas
en el origen local. Masa cero exige bloque (0,0,0); masa positiva exige tres
dimensiones positivas. Se comprueba también la disponibilidad total. Las dimensiones
y masas sintéticas son independientes; su relación física se definirá en Fase 2.
La masa del contenedor vacío, incluidos cuerpo, puertas, divisor y aislante, se da
explícitamente como supuesto provisional. Masa al salir = contenedor + ambos
refrigerantes + paquetes cargados. El límite se aplica a esta suma completa.

Las preferencias son claves reales en [0,1], una por paquete: mayor clave primero;
empates por identificador ascendente. La prioridad es un peso estrictamente positivo
e independiente de la preferencia. Para cada paquete se comprueba primero horario,
después masa y después espacio; esta precedencia explica el motivo reportado cuando
coinciden varios impedimentos. Los pedidos pendientes no consumen carga, pero su
prioridad se conserva en el denominador.

Se intenta primero el compartimento 1 y después el 2. Se admiten las seis
permutaciones ortogonales de dimensiones, eliminando duplicados y ordenándolas
lexicográficamente. Las posiciones candidatas son el producto cartesiano de cero
y las caras superiores de los objetos ya colocados en cada eje, en orden X,Y,Z.
Se admite contacto entre caras y apilamiento; se rechaza toda intersección de
volumen. No hay tolerancia geométrica que permita exceder límites.
Esta heurística voraz no garantiza acomodo óptimo: «espacio» significa que no se
encontró una posición con esta regla. No modela soporte mecánico, extracción por
puertas ni reacomodos. Toda la carga sale junta; no se reutiliza espacio liberado
en paradas para cargar otros paquetes.

## Resultado esperado del ejemplo

Interiores: 58×90×100 y 87×90×100 cm. Refrigerante: dos bloques de 5 cm de alto.
`CABE` (prioridad 5) entra en compartimento 1, origen (0,0,5), tamaño 30×30×30.
`SIN_ESPACIO` (prioridad 3, cubo de 88 cm) no entra: los compartimentos tienen
58 y 87 cm de largo. Su volumen de 681472 cm³ es menor que el espacio libre total,
pero ninguna orientación resuelve esa limitación de longitud. Su horario y masa
son compatibles, de modo que el motivo es inequívoco.
`FUERA_HORARIO` (prioridad 1) tiene llegada 15:45 y ventana 15:00–15:30.
La cobertura preliminar es 5/9 = 55.56 %, con masa de salida de 29 kg.
Los datos no representan un perfil climático real ni una evaluación térmica.

## Verificación y estado local

Se ejecutaron `python -m unittest discover -s tests -v`, el ejemplo legible y el
ejemplo con `--json`. Las 14 pruebas cubren límites exteriores y del vehículo,
divisor e interiores positivos, ventanas inclusivas, espacio, refrigerante,
rotaciones, ausencia de traslapes y contención en ambos compartimentos, masa total,
preferencias y empates, datos inválidos, reproducibilidad y terminal.

La revisión inicial usó `Get-ChildItem`, `Get-Content`, `Get-Command`,
`python --version`, `python -m pip --version`, `git status --short -- .` y
`git log -5 --oneline -- .`. En aquella revisión inicial la carpeta pertenecía a
un repositorio superior. Actualmente FríoPorTurnos tiene su propio repositorio
Git en la raíz del proyecto; los commits se organizan por responsabilidad y se
validan sobre copias del árbol exacto del índice. Se conserva el historial,
incluidos los commits de propuesta, acomodo y catálogo. Las operaciones de este
proyecto no modifican el repositorio superior.

## Fase 2: evaluación completa

Se mantiene el comando y la API de Fase 1. La opción `--thermal` prepara un
candidato con masa y reservas derivadas, llama al **mismo** evaluador de horarios
y acomodo, y después simula los paquetes que efectivamente quedaron cargados.
No hay dependencias nuevas ni solicitudes de red durante una evaluación.

Comandos ejecutados y reproducibles desde PowerShell en la raíz del proyecto:

```powershell
# Referencia original: 1/3 paquetes, 29 kg, 55.56 % preliminar
python -m frioporturnos examples/synthetic.json

# Ambas fases, sin red (incluye validación de los archivos históricos locales)
python -m unittest discover -s tests -v

# Comparación controlada: ambientes SINTÉTICOS de 0 y 40 °C
python -m frioporturnos.compare --output-dir results

# Comparación HISTÓRICA: días de menor/mayor media horaria del tramo 14–17
python -m frioporturnos.compare --historical data/climate/suchiapa_2025.json --output-dir results

# Evaluación individual y exportación de series, eventos, reservas y contabilidad
python -m frioporturnos examples/thermal.json --thermal --climate examples/climate_fresh_synthetic.json --export results/fresh_individual.json
python -m frioporturnos examples/thermal.json --thermal --climate data/climate/suchiapa_2025.json --export results/historical_april15.json

# También puede emitirse todo el resultado estructurado en stdout
python -m frioporturnos examples/thermal.json --thermal --climate examples/climate_warm_synthetic.json --json

# Descarga explícita de ambos perfiles completos de 2025 (requiere internet)
python -m frioporturnos.download_climate
```

El descargador admite `--start 2025-01-01 --end 2025-12-31 --output-dir data/climate`.
Un periodo parcial produce archivos parciales con los mismos nombres; use otra
carpeta de salida para conservar los perfiles anuales. Solo reemplaza cada archivo
después de validarlo. Un error de descarga devuelve 1 y conserva cualquier archivo
previo; un error de datos/evaluación devuelve 2. Un diseño térmicamente inválido es
un resultado evaluado, con `design_valid: false`, y devuelve 0.

### Archivos y API de Fase 2

- [catalogs.py](frioporturnos/catalogs.py) y [catalogs.json](data/catalogs.json):
  catálogo validado, procedencia, volumen, masa y costo derivados.
- [climate.py](frioporturnos/climate.py): consulta horaria e interpolación local;
  [download_climate.py](frioporturnos/download_climate.py): descarga explícita.
- [thermal.py](frioporturnos/thermal.py): simulación y diagnóstico por paquete;
  [compare.py](frioporturnos/compare.py): comparaciones y exportaciones.
- [thermal.json](examples/thermal.json): escenario y configuración académicos.
  Las masas explícitas de refrigerante se conservan, sus dimensiones se calculan
  en Fase 2 y la masa explícita del contenedor se sustituye por la derivada.
- [test_phase2.py](tests/test_phase2.py): pruebas deterministas y validación offline
  de los perfiles históricos descargados.
- [Modelo_Termico.md](docs/Modelo_Termico.md): fórmulas, parámetros, alcance numérico
  y decisiones del modelo simplificado.

```python
from frioporturnos import ClimateProfile, evaluate_complete
from frioporturnos.io import load_inputs, load_thermal_settings

ronda, candidato = load_inputs("examples/thermal.json")
perfil = ClimateProfile.load("data/climate/suchiapa_2025.json")
resultado = evaluate_complete(ronda, candidato, perfil,
                              settings=load_thermal_settings("examples/thermal.json"))
```

El JSON incluye `temperature_series` por paquete, `compartment_series` con
temperatura ambiental y energía de refrigerante, `events` de aperturas/entregas,
`package_results` con primera desviación y `accounting` con desglose y procedencia.
`preliminary_weighted_coverage_pct` cuenta el acomodo; la nueva
`thermal_weighted_completeness_pct` solo cuenta paquetes que conservaron ambos
límites hasta la entrega. Todos los solicitados permanecen en el denominador.
Una sola violación invalida térmicamente el diseño completo; la completitud sigue
siendo un diagnóstico. Sin paquetes cargados, `design_valid` es falso.

### Catálogos, unidades y supuestos

Cada propiedad declara valor, unidad, naturaleza y fuente. Los materiales, el PCM,
la estructura y los parámetros térmicos iniciales son **supuestos académicos**,
sin ficha comercial ni valores físicos certificados. Los identificadores estables
son `ACADEMIC_FOAM_A`, `ACADEMIC_FOAM_B`, `ACADEMIC_PCM_M18` y `ACADEMIC_SHELL`.
Se rechazan unidades incompatibles, valores no finitos, intervalos invertidos,
materiales desconocidos y datos marcados como reales sin fuente.

Unidades adicionales: conductividad W/(m K), densidad kg/m³, aislamiento MXN/m³,
refrigerante MXN/kg y J/kg, energía J, capacidad térmica J/K, calor específico
J/(kg K), coeficiente de intercambio W/(m² K), conductancia W/K y costo MXN.

Se divide el aislamiento en volúmenes disjuntos de cuerpo, divisor y dos puertas.
Masa = suma de volumen × densidad + estructura fija; el refrigerante y los paquetes
se agregan una sola vez al salir. Costo = aislamiento + componentes + refrigerante.
El volumen del refrigerante es `masa / densidad`; se distribuye como una lámina en
todo el piso del compartimento y su altura es `volumen / área del piso`.
Su capacidad inicial es `masa × capacidad_J_kg`, usando **la misma masa**.

El modelo usa `Q = (k A / espesor) (Tambiente - Tcompartimento) Δt`, intercambio
entre compartimentos por el divisor, y `Qpaquete = h Apaquete (Tcomp - Tpaquete) Δt`.
La energía cambia la temperatura según `ΔT = Q/C`. El refrigerante extrae como
máximo su energía remanente, sin enfriar el nodo por debajo de su referencia de
−18 °C ni regenerarse. Las aperturas son pulsos de intercambio con el ambiente en
la hora prevista, afectan al paquete que sale y a los que permanecen en ese
compartimento; no alteran el reloj ni duplican duración de recorrido.

El paso es como máximo 60 s y se reduce para estabilidad y para coincidir con cada
entrega. La primera desviación se estima por cruce lineal dentro del paso; se
exportan tanto esa hora como la hora de detección. En pulsos se reporta la hora
del evento. La precisión temporal corresponde a este modelo discreto, no a una
medición física. Se comprueban también las temperaturas iniciales y la entrega.

### Clima histórico descargado

Fuente: [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api),
modelo **ECMWF ERA5**, variable `temperature_2m` en °C. Son datos de reanálisis,
no mediciones del contenedor ni un pronóstico. Atribución: Open-Meteo y Copernicus/
ECMWF; datos API bajo [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/),
según la [licencia del proveedor](https://open-meteo.com/en/licence).
Transformación local: se conservan temperaturas, se normalizan las fechas ISO
y se agregan metadatos; durante la simulación se interpola linealmente entre horas.

| Perfil local | Coordenadas solicitadas (grados) | Periodo local | Registros válidos |
| --- | --- | --- | --- |
| [Tuxtla Gutiérrez](data/climate/tuxtla_2025.json) | 16.7597, −93.1131 | 2025-01-01 00:00 a 2025-12-31 23:00 | 8760 |
| [Suchiapa](data/climate/suchiapa_2025.json) | 16.6250, −93.1000 | 2025-01-01 00:00 a 2025-12-31 23:00 | 8760 |

Zona: `America/Mexico_City`, UTC−06:00. Coordenadas elegidas como puntos
representativos del escenario, no ubicaciones precisas de clientes. Ambas
peticiones devolvieron la celda ERA5 (16.75, −93.0); la resolución espacial no
permite interpretar los perfiles como estaciones meteorológicas independientes.
Cada archivo registra URL exacta de petición, coordenadas solicitadas y de malla,
fecha de descarga UTC, modelo, fuente, unidad y periodo.

Se validaron continuidad horaria, ausencia de duplicados/nulos y totalidad del año.
El primer intento de descarga falló con `WinError 10013` (socket no permitido);
la descarga autorizada se completó para ambas localidades. No faltan archivos.

La consulta exige todas las horas desde el piso de la salida hasta el techo del
fin de ronda, aunque ya se haya descargado toda la carga o se cruce medianoche.
No se extrapola ni se rellenan huecos; `ClimateError` enumera los intervalos de
horas ausentes. Una ronda que termine después del 31 de diciembre de 2025 a las
23:00 necesita un perfil adicional que cubra las horas siguientes.

### Resultados verificados de Fase 2

Pasaron **37 pruebas**: las 14 originales y 23 de Fase 2. Incluyen catálogos,
contabilidad sin duplicados, relación masa-volumen-capacidad, clima faltante e
interpolación, cruce de medianoche, frío y calor iniciales y en ruta, agotamiento
sin regeneración, aperturas en ambos compartimentos, efecto sobre carga restante,
ausencia de aperturas para pedidos pendientes, exportación y refinamiento del paso.
Se probaron ambos perfiles históricos sin red y el descargador con una respuesta
sintética simulada y rechazos de datos inválidos, sin reemplazar archivos válidos.

Las cuatro comparaciones exportadas en [results/](results/) conservan ruta,
horarios relativos, pedidos y diseño. Para la comparación histórica solo se
desplazan fechas y ventanas al día elegido; no se modifica el orden de paradas.
En todos los casos se carga `CABE`; `SIN_ESPACIO` y `FUERA_HORARIO` permanecen
pendientes con sus motivos originales. La cobertura preliminar es 55.56 %,
la masa inicial derivada es 30.850 kg y el costo académico es 3330.00 MXN.

| Perfil | Ambiente | Máxima de CABE hasta entrega | Validez térmica | Completitud térmica |
| --- | --- | --- | --- | --- |
| Sintético fresco | 0 °C constante | −15.294 °C | Válido | 55.56 % |
| Sintético cálido | 40 °C constante | −8.273 °C | Inválido por calor | 0 % |
| Histórico fresco, 2025-01-22 | Media 14–17: 22.225 °C | −11.289 °C | Inválido por calor | 0 % |
| Histórico cálido, 2025-04-01 | Media 14–17: 37.450 °C | −8.624 °C | Inválido por calor | 0 % |

El caso sintético cálido cruza el límite superior de −12 °C aproximadamente a las
14:48:09; se detecta a las 14:49. El histórico fresco falla en el pulso de apertura
de las 15:00; el cálido cruza aproximadamente a las 14:49:17. No se afirma que la
configuración académica sea apta para reparto real: usa solo 0.1 kg de refrigerante
por compartimento y en ambos se agotan sus 18000 J. El ensayo frío a −60 °C queda
en las pruebas y verifica que también se invalide por el límite inferior.

## Fase 3: optimización y comparación

Implementada en [search_space.py](frioporturnos/search_space.py),
[optimization.py](frioporturnos/optimization.py), [optimize.py](frioporturnos/optimize.py)
y [verify_search.py](frioporturnos/verify_search.py). Los módulos de geometría,
acomodo y simulación de las fases anteriores se conservan. La única evaluación
física de cada propuesta es `evaluate_complete`; no se duplican sus restricciones.
No se agregó una dependencia ni se consulta la red al buscar.

### Comandos PowerShell de Fase 3

Desde la raíz del proyecto, con los archivos históricos locales ya incluidos:

```powershell
# Referencia: todas las pruebas, Fase 1 y comparaciones térmicas anteriores
python -m unittest discover -s tests -v
python -m frioporturnos examples/synthetic.json
python -m frioporturnos.compare
python -m frioporturnos.compare --historical data/climate/suchiapa_2025.json

# Viabilidad del escenario separado: comprobar ANTES de medir las búsquedas
python -m frioporturnos examples/search_witness.json --thermal --climate examples/climate_warm_synthetic.json
python -m frioporturnos examples/search_witness.json --thermal --climate data/climate/suchiapa_2025.json

# Una corrida del AG, con tres finalistas y curvas exportadas
python -m frioporturnos.optimize run examples/search_demo.json --climate data/climate/suchiapa_2025.json --seed 7 --population 20 --budget 120 --export results/search_historical_seed7.json

# Comparación con 120 evaluaciones por método y semilla
python -m frioporturnos.optimize compare examples/search_demo.json --climate examples/climate_warm_synthetic.json --seeds 7 19 41 --population 20 --budget 120 --export results/search_compare_synthetic.json
python -m frioporturnos.optimize compare examples/search_demo.json --climate data/climate/suchiapa_2025.json --seeds 7 19 41 --population 20 --budget 120 --export results/search_compare_historical.json

# Recuperación del escenario ORIGINAL de Fase 2, conservando pedidos y clima
python -m frioporturnos.optimize run examples/thermal.json --climate data/climate/suchiapa_2025.json --seed 7 --population 20 --budget 120 --export results/search_original_historical.json

# Reevaluación independiente de cada finalista, fuera del presupuesto de búsqueda
python -m frioporturnos.verify_search results/search_compare_synthetic.json --export results/search_audit_synthetic.json
python -m frioporturnos.verify_search results/search_compare_historical.json --export results/search_audit_historical.json
python -m frioporturnos.verify_search results/search_original_historical.json --export results/search_audit_original.json
python -m frioporturnos.verify_search results/search_historical_seed7.json --export results/search_audit_seed7.json
```

Para una búsqueda aleatoria individual use `run ... --method random`.
Los comandos anteriores se ejecutaron con Python 3.12.7. Para modificar operadores:
`--elites 2 --tournament 3 --crossover 0.9 --mutation 0.2 --mutation-scale 0.1`.
Las semillas controlan un generador `random.Random` local por corrida. Los ejemplos
previos no cambiaron y conservan sus comandos y resultados.

### Individuos, aptitud y operadores

Cada individuo contiene 9+n reales y 3 categorías: tres dimensiones exteriores,
fracción del divisor, espesores de cuerpo y puertas, dos masas de refrigerante,
una clave por paquete, y tres materiales. Las dimensiones usan los intervalos de
la propuesta intersectados con el espacio del vehículo. Los espesores dependen
del material elegido y el cuerpo debe admitir el espesor fijo del divisor.
La suma de masas de refrigerante no supera la disponibilidad del escenario.
La fracción se limita a [0.000001, 0.999999] como margen numérico documentado.
La geometría física restante se acepta o rechaza exclusivamente con el evaluador.

La aptitud de un diseño **válido** es:

```text
F = w_completitud × (completitud_termica_pct / 100)
    - w_costo × (costo_MXN / referencia_costo_MXN)
    - w_masa × (masa_inicial_kg / referencia_masa_kg)
```

Por defecto: pesos 1, 0.2, 0.2; referencia de costo 10000 MXN y referencia de masa
igual a la masa máxima del vehículo. Se fijan antes de buscar; nunca se estiman
del mínimo o máximo de cada población. En los ejemplos ambos métodos usan 100 kg.
Para cambiarlos, agregue `optimization.fitness` al JSON del escenario, como en
[search_demo.json](examples/search_demo.json), con las claves
`completeness_weight`, `cost_weight`, `mass_weight`, `cost_reference_mxn` y
`mass_reference_kg`. Todos deben ser positivos. No se recortan los cocientes a 1.

Los inválidos tienen `fitness: null`; nunca compiten por aptitud con válidos ni
entran al archivo de finalistas. Entre inválidos no se aplica una magnitud de
penalización: todos tienen el mismo rango de selección. Sus restricciones quedan
en el registro. Los errores de escenario, catálogo, clima o parámetros abortan
con un diagnóstico, en lugar de fingir resultados de búsqueda.

El AG inicia aleatoriamente. Selecciona por torneo de tres con reemplazo; produce
un hijo por cruzamiento aritmético con mezcla independiente por real y elección
uniforme del material de uno de los padres. Muta cada gen con probabilidad 0.2:
ruido gaussiano para reales (desviación 0.1 del intervalo) y cambio de categoría
para materiales. Recorta los reales a sus rangos; al cambiar material, ajusta
el espesor a su intervalo permitido. Si las masas de refrigerante exceden el
total, las reduce proporcionalmente. Conserva dos élites sin reevaluarlos.
No modifica prioridades, ventanas, horas de entrega ni temperaturas.

La búsqueda aleatoria usa el mismo generador de individuos que la población
inicial del AG, el mismo contexto y aptitud. Para una semilla común, la primera
población es idéntica. Muestrea masa total uniforme entre cero y disponibilidad
y reparto uniforme entre compartimentos. **Cada propuesta llama una vez al
evaluador y consume una evaluación, incluso si es duplicada o inválida**. No hay
caché, reintentos gratuitos ni evaluaciones ocultas para completar la población.
El último lote/generación se recorta para alcanzar exactamente el presupuesto.

### Cómo leer los informes

`evaluation_log` registra cada llamada, genes, configuración evaluada cuando el
evaluador pudo construirla, métricas y restricciones. `valid_evaluations` cuenta
evaluaciones válidas incluyendo repeticiones; `distinct_valid_designs` cuenta
configuraciones y acomodos diferentes. Las dos cantidades pueden diferir.

`history` informa mejor y promedio de aptitud de los válidos presentes en la
población, cantidad de válidos, evaluaciones nuevas y acumuladas, y mejor
resultado acumulado. Los élites participan en las estadísticas de población,
pero no consumen nuevas evaluaciones. Sin válidos, mejor y promedio son `null`.
Para búsqueda aleatoria los grupos son lotes, identificados como `batch`.

`finalists` conserva hasta tres diseños del conjunto de **toda** la corrida,
ordenados por aptitud. La identidad se calcula con configuración física evaluada
y acomodo por identificador; omite las claves de preferencia. No redondea medidas;
normaliza representaciones numéricas equivalentes como 50 y 50.0 o 0 y −0.0.
Cada finalista incluye configuración, masa/costo, pendientes, reservas, series por
paquete y compartimento, aperturas, entregas y primera desviación si existiera.
Los genes reportados son los evaluados: no se redondean o modifican después.
Si faltan soluciones, `missing_finalists` y el mensaje explican cuántas faltaron.

`context_fingerprint` vincula escenario, configuración fija, catálogo, clima y
aptitud usados. La auditoría detecta cambios de esos insumos y vuelve a evaluar
los finalistas exactos. Sus llamadas se informan separadamente como
`verification_evaluations`: no alimentan la búsqueda ni su comparación de presupuesto.
Se verificaron los 18 finalistas de cada comparación, los 3 del escenario original
y los 3 de la corrida individual, con coincidencia completa de las curvas guardadas.

### Demostración y resultados medidos

[search_demo.json](examples/search_demo.json) es un escenario **sintético separado**:
cuatro pedidos compatibles de prioridad total 14, un pedido demasiado grande de
prioridad 2 y uno fuera de horario de prioridad 1. Su máximo de completitud es
14/17 = 82.35 %. El candidato de referencia, con 50 mm y 3 kg por compartimento,
falla por calor para pedidos tardíos. [search_witness.json](examples/search_witness.json)
mantiene exactamente esa ronda, pero usa 100 mm y 4 kg por compartimento: se
comprobó viable antes de medir las comparaciones (5052 MXN, 57.640 kg, 82.35 %).
El testigo no se incorpora a ninguna población inicial.

Resultados con población 20 y **120 evaluaciones por método/semilla**. `V/D` indica
evaluaciones válidas / diseños válidos distintos. Todos los mejores de esta tabla
alcanzan 82.35 % de completitud y son térmicamente válidos.

| Perfil | Semilla | AG V/D | Mejor F AG | Aleatoria V/D | Mejor F aleatoria |
| --- | --- | --- | --- | --- | --- |
| Sintético cálido, 40 °C | 7 | 84/84 | 0.661731 | 27/27 | **0.663907** |
| Sintético cálido, 40 °C | 19 | 76/74 | **0.676054** | 17/17 | 0.670315 |
| Sintético cálido, 40 °C | 41 | 90/89 | **0.684245** | 22/22 | 0.674860 |
| Histórico Suchiapa 15/04/2025 | 7 | 88/88 | **0.681584** | 34/34 | 0.663907 |
| Histórico Suchiapa 15/04/2025 | 19 | 76/73 | **0.681166** | 26/26 | 0.670315 |
| Histórico Suchiapa 15/04/2025 | 41 | 92/91 | **0.684245** | 26/26 | 0.674860 |

Los costos y masas del mejor de cada método/semilla están en `summary` de
[comparación sintética](results/search_compare_synthetic.json) y
[comparación histórica](results/search_compare_historical.json). Se conservan los
casos donde el AG pierde: la búsqueda aleatoria gana en el sintético con semilla 7.
Tres semillas y 120 evaluaciones son una demostración reproducible, no una prueba
estadística de superioridad ni una garantía de óptimo global.

Tres finalistas del **AG histórico, semilla 41**:

| Puesto | Aptitud | Costo MXN | Masa inicial kg | Completitud | Térmico |
| --- | --- | --- | --- | --- | --- |
| 1 | 0.684245 | 3007.31 | 39.569 | 82.35 % | Válido |
| 2 | 0.681919 | 2978.60 | 41.019 | 82.35 % | Válido |
| 3 | 0.681539 | 3018.47 | 40.810 | 82.35 % | Válido |

Sus configuraciones y acomodos son distintos y se reevaluaron independientemente.
Entregan los cuatro pedidos compatibles dentro de [−22, −12] °C; los otros dos
conservan los motivos `espacio` y `horario` y cuentan en el denominador.

En el escenario original de [thermal.json](examples/thermal.json), el histórico
del 15/04 invalida el candidato de 0.1 kg por compartimento. Sin cambiar la ronda,
el AG con semilla 7 encontró 104 evaluaciones válidas (103 diseños distintos):
su mejor válido cuesta 2816.59 MXN, sale con 29.203 kg y alcanza 55.56 %, con
aptitud 0.440818. Los tres finalistas están en
[search_original_historical.json](results/search_original_historical.json).

La verificación completa pasó **54 pruebas: 37 anteriores y 17 de Fase 3**.
Incluye cromosomas después de operadores con espesores dependientes del material,
reproducibilidad, presupuesto exacto con duplicados e inválidos, elitismo, archivo
global, identidad física, auditoría de exportaciones y conservación de entradas.
La prueba sin soluciones carga paquetes con temperatura inicial sintética de
−30 °C frente a un mínimo de −22 °C: ambos métodos completan 17 evaluaciones,
obtienen cero válidos, devuelven cero finalistas y reportan promedios `null`.

Detalles y decisiones: [Busqueda.md](docs/Busqueda.md).

## Fase 4: aplicación y demostración final

Servidor en [webapp.py](frioporturnos/webapp.py), interfaz en
[web/](frioporturnos/web/), integración probada en [test_phase4.py](tests/test_phase4.py).
El navegador carga HTML, CSS, JavaScript y gráficas SVG locales. No hay CDN ni
solicitudes a Open-Meteo durante la ejecución. No se cambió el evaluador ni el
optimizador: se llaman `load_context`, `run_search`, `compare_searches` y la
evaluación completa a través de `SearchContext.evaluate_candidate`.

### Guion para la exposición

1. Inicia el servidor y abre la URL. Se abre automáticamente **A. Diseño inicial
   vs. diseño optimizado**, con la etiqueta **RESULTADO GUARDADO**. El diseño
   inicial del escenario original de Fase 2 falla por calor: `CABE` cruza −12 °C
   aproximadamente a las 14:51:46 del 15/04/2025; se detecta a las 14:52.
   Selecciona **Diseño inicial · inválido** en «Diseño» para ver la cruz roja y
   los límites en su curva. El mejor optimizado guardado cuesta 2816.59 MXN,
   sale con 29.203 kg y conserva el rango: 55.56 % ponderado, 1/3 pedidos
   entregables (33.33 %). No confundir ambos porcentajes.
2. Pulsa **B. Tres diseños para una ronda**. Se selecciona el **AG, semilla 41**,
   con el histórico local de Suchiapa del 15/04/2025. Selecciona cada finalista
   mediante los botones de la tabla o el selector «Diseño». Los tres conservan
   el rango y alcanzan 82.35 % ponderado, 4/6 pedidos (66.67 %). Sus costos son
   3007.31, 2978.60 y 3018.47 MXN, con masas de 39.569, 41.019 y 40.810 kg.
   Usa «Altura de base Z» para separar los paquetes apilados. La tabla muestra
   sus coordenadas exactas redondeadas solo para lectura; el SVG usa los reales.
3. Elige `PEDIDO_C` en la gráfica térmica. Su curva termina en la entrega de
   las 15:45 e incluye las aperturas de su compartimento a las 15:00 y 15:45.
   Para los pedidos entregados a las 15:00, las curvas terminan a esa hora.
   Los pendientes por horario y espacio no generan descargas.
4. Abre **Comparación cálida · la búsqueda aleatoria gana con semilla 7**.
   La tabla muestra los métodos y semillas guardados. Con semilla 7,
   la aleatoria obtuvo 0.663907 frente a 0.661731 del AG, con 120 evaluaciones
   cada uno. Cambia «Corrida que se muestra» para revisar sus finalistas e
   historiales. La comparación de curvas acumuladas usa evaluaciones como eje X;
   la evolución de cada población usa generación y muestra su cantidad de válidos.
5. Para una corrida **nueva**, selecciona escenario, perfil, semilla, población y
   presupuesto en la columna izquierda y pulsa **Ejecutar algoritmo genético**.
   **Comparar con búsqueda aleatoria** ejecuta ambos con la semilla seleccionada
   y el mismo presupuesto **por método**. Los controles se bloquean mientras
   calcula; el navegador sigue disponible para revisar el resultado previo.
   Al terminar cambia la etiqueta a **NUEVA EJECUCIÓN**. Cambiar campos por sí
   solo no cambia el resultado mostrado ni su etiqueta.
6. Pulsa **Descargar JSON visible** para conservar el informe completo, escenario,
   límites, diseño inicial, origen guardado/nuevo, parámetros y selección que
   se estaba mostrando. Las tablas y curvas se calculan desde ese mismo informe.

Los escenarios disponibles son la ronda original, la ronda de demostración y
[una prueba controlada sin soluciones](examples/no_valid.json), donde todos los
paquetes comienzan a −30 °C frente al mínimo −22 °C. Esta última se identifica
como prueba y no modifica los casos A/B. «Sin diseños válidos» es un estado final
con presupuesto consumido, diferente de un error de entrada o de ejecución.
Los perfiles seleccionables son el histórico local de Suchiapa y los sintéticos
de 0 y 40 °C; se muestran localidad, fecha y origen. Los valores físicos y costos
se identifican siempre como **académicos**.

### Estado, límites y conservación de resultados

El servidor usa `ThreadingHTTPServer` y un trabajador en segundo plano para el
cálculo. Los endpoints de estado se consultan mientras se ejecuta, sin bloquear
la página. Solo se admite una búsqueda a la vez, también desde pestañas distintas.
La comparación mantiene iguales escenario, clima, aptitud y presupuesto por
método. Evaluar el diseño inicial una vez es una operación adicional explícita;
no se añade al presupuesto de búsqueda ni influye en la selección.

Para mantener la aplicación manejable en la exposición, permite poblaciones
de 2–100 y presupuestos de 1–2000; las herramientas de terminal conservan sus
rangos anteriores. El servicio no modifica archivos de resultados al ejecutar.
Conserva en memoria las ocho corridas recientes y hasta dieciséis instantáneas
descargables. Descarga el JSON antes de cerrar el servidor o iniciar muchas
corridas. Al reiniciar se conservan los informes locales guardados de las fases
anteriores, no la memoria de nuevas corridas.

La descarga usa un endpoint HTTP con `Content-Disposition: attachment` y JSON
UTF-8. El archivo contiene `report`, `reference`, `scenario` y
`displayed_selection`; no es únicamente el finalista seleccionado. Los archivos
originales de Fase 3 se conservan. Se comprueba su huella de contexto antes de
mostrarlos junto al escenario actual, para no mezclar límites o pedidos de otra
versión. En los informes antiguos los límites térmicos de cada paquete no estaban
exportados; la interfaz los toma del escenario original vinculado a esa huella.

La vista superior dibuja las dimensiones exteriores, espesores, divisor, puertas,
reservas y proyecciones XY del acomodo real. El origen de cada compartimento se
traslada al interior global según las convenciones de Fase 1. Los paquetes con
bases Z distintas se pueden aislar con el selector; en vista conjunta sus
proyecciones pueden superponerse aunque los volúmenes no se traslapen. No se
presenta esta vista como un modelo de soporte mecánico o extracción por puertas.
Las temperaturas usan las series exportadas sin prolongarlas después de entrega.
Un valor nulo en el historial rompe la línea de aptitud y se informa como
«Sin válidos» en la tabla.

### Verificación de Fase 4

Se ejecutaron:

```powershell
python -m unittest discover -s tests -v
node --check frioporturnos/web/app.js
python -m frioporturnos.webapp
```

**66 pruebas aprobadas**: las 54 anteriores y 12 de integración. Incluyen endpoints
HTTP, conexión exclusiva a loopback, entradas inválidas, igualdad exacta con el
núcleo para parámetros seleccionados, mismo presupuesto de comparación, rechazo
de envíos simultáneos, estados de error y sin soluciones, casos A/B guardados y
descarga con las mismas curvas, referencia y métricas.

Se comprobó en el navegador integrado: apertura de A/B y comparación guardada,
selección de los tres finalistas, cambio de paquete y de base Z, límite inferior
y superior, primera desviación del inicial, entrega/aperturas y evolución.
Se pulsó «Descargar JSON visible» y se confirmaron archivos JSON válidos en la
carpeta de descargas del navegador, incluida la selección mostrada. El navegador
integrado no emitió el evento Playwright `download`, pero el guardado sí ocurrió;
se verificaron además las cabeceras de descarga y la igualdad del contenido HTTP.

Corridas **nuevas lanzadas desde la interfaz**, distintas de abrir los guardados:

| Caso | Parámetros | Resultado medido | Duración observada |
| --- | --- | --- | --- |
| Histórico A | semilla 7, población 20, presupuesto 120 | 104 evaluaciones válidas, 103 diseños distintos; mejor 0.440818, 55.56 % | 1.84 s |
| Histórico B | semilla 41, población 20, presupuesto 120 | 92 evaluaciones válidas, 91 diseños distintos; tres finalistas idénticos a los guardados, 82.35 % | 2.23 s |
| Comparación cálida sintética | semilla 7, población 20, 120 por método | AG 84 válidos distintos, F=0.661731; aleatoria 27, F=0.663907 | 2.42 s total |
| Prueba sin soluciones | semilla 7, población 20, presupuesto 12, cálido sintético | 12 evaluaciones, cero válidos, sin error | 0.28 s |

Los tiempos son observaciones de esta máquina, no garantías de rendimiento.
Se recuperaron los JSON de esas mismas corridas nuevas desde el endpoint de
descarga, sin volver a calcularlas: [A](results/web_new_historical_a.json),
[B](results/web_new_historical_b.json), [comparación](results/web_new_comparison_warm.json)
y [sin soluciones](results/web_new_no_solutions.json). Las corridas A y B coincidieron
exactamente con sus informes de búsqueda guardados, incluyendo curvas y acomodo.
No se ejecutó una prueba de 80 paquetes ni se atribuyen esos tiempos a dicha escala.

## Estado final y mejoras posteriores

1. **Fase 2 implementada y verificada:** catálogos académicos, clima histórico
   local y modelo térmico simplificado. Como mejoras posteriores quedan sustituir
   supuestos por fichas técnicas y calibrar coeficientes con mediciones. El modelo
   no incluye radiación solar, humedad, gradientes espaciales ni fase interna de
   los alimentos. Ninguna de esas mejoras se presenta como validada en esta fase.
2. **Fase 3 implementada y verificada:** aptitud con referencias fijas, AG mixto,
   búsqueda aleatoria con presupuesto igual, múltiples semillas, archivo de tres
   válidos distintos y auditoría de finalistas. Ampliar semillas/presupuestos y
   calibrar parámetros son experimentos posteriores, no resultados ya medidos.
3. **Fase 4 implementada y verificada:** aplicación local, vista superior por bases
   Z, curvas térmicas y de aptitud, comparación por evaluaciones, descarga JSON y
   los dos casos de exposición. Como ampliaciones quedan el ensayo separado de
   hasta 80 paquetes, visualización 3D y carga de escenarios arbitrarios desde la
   interfaz; no forman parte de la demostración verificada aquí.
