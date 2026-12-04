# Guía de presentación: casos de rendimiento algorítmico

> **Resultados históricos, no verificados con el evaluador actual.** Las cifras y
> comparaciones de esta guía corresponden a pruebas anteriores a los cambios de
> asignación, soporte y empaque. Se conservan como registro, no como resultados
> reproducidos ni garantías para la versión actual. Los tres presets sí pueden
> ejecutarse con los extractos incluidos; las series de origen completas y las
> huellas históricas se conservaron fuera del kit. Para mediciones vigentes usa
> [la evidencia de la candidata](evidencia-candidata.md).

Estos tres casos quedan integrados en la interfaz web dentro de **Ejecutar → Configuraciones para comparar → `08 · Rendimiento algorítmico`** y cubren tres mecanismos de búsqueda distintos con datos locales verificados.

## Arranque previo

Desde la raíz del repositorio:

```sh
python3.11 -m frioporturnos.webapp --port 8017
```

Abre `http://127.0.0.1:8017/` en el navegador.

---

## Caso 1 · Recuperación de factibilidad desde 0 % válidos

- **Selector en la web:** `08 · Rendimiento algorítmico` → `01 · Recuperación desde 0 % válidos (Hermosillo verano)` → **Cargar en mi ronda**.
- **Configuración cargada:** Hermosillo (`mx-26`, 15 de julio de 2025, 13:00–17:00), 8 pedidos en 2 paradas con aperturas de 90 s, refrigerante máximo de 3.5 kg, banda `[-25, -14] °C`, variante `enhanced`, población `20`, presupuesto `300`, semilla `7`.
- **Qué ejecutar en vivo:** En **Ejecutar**, pulsa **Comparar con búsqueda aleatoria**. Luego, opcionalmente, abre **Parámetros avanzados**, cambia **Variante del algoritmo** a **Clásico** y pulsa **Optimizar esta ronda**.
- **Resultados medidos (300 evaluaciones por método):**
  - Generación 0: `0 / 20` diseños válidos en semillas `7`, `19` y `41`.
  - Búsqueda aleatoria: `0 / 300` válidos en semillas `7` y `41`; `1 / 300` en semilla `19` (`0.6748`, `8,019 MXN`, `82.39 kg`).
  - AG Clásico: `0 / 300` válidos en semillas `7`, `19` y `41`.
  - AG Mejorado (`enhanced`): recupera la factibilidad entre las generaciones 2 y 5 (`148/300` válidos y `100.0 %` de completitud con aptitud `0.8105` y `3,339 MXN` en semilla `7`; `96/300` y `0.7477` en semilla `19`; `130/300` y `0.7680` en semilla `41`).
- **Explicación técnica:** `classic` asigna aptitud `null` uniforme a todos los individuos inviables; sin válidos iniciales, la selección degenera en deriva aleatoria ciega. `enhanced` ordena los inviables mediante `_compute_violation_penalty` (`selection_rank` proporcional al exceso térmico ponderado por prioridad) y aplica cruce SBX acotado, mezcla simplex de refrigerante y mutación reflexiva adaptativa, guiando la población hacia la frontera factible.

---

## Caso 2 · Calidad de aptitud en alta dimensión con política bi-nivel

- **Selector en la web:** `08 · Rendimiento algorítmico` → `02 · Alta escala y bi-nivel (80 pedidos)` → **Cargar en mi ronda**.
- **Configuración cargada:** Aguascalientes (`mx-01`, 15 de abril de 2025, 10:00–12:00), 80 pedidos con prioridades `(1, 3, 5)`, límite de masa `110 kg`, variante `enhanced`, política `bilevel`, población `20`, presupuesto `500`, semilla `41`.
- **Qué ejecutar en vivo:** En **Ejecutar**, pulsa **Comparar con búsqueda aleatoria** (ambos métodos comparten las mismas 500 evaluaciones y política bi-nivel; para contrastar contra el modo estándar, cambia **Política de empaque** a **Evolución de claves continuas** y **Variante** a **Clásico**).
- **Resultados medidos (500 evaluaciones por método):**
  - Semilla `7`: `enhanced + bilevel` alcanza `0.1362` (`39.08 %`, `1,865 MXN`) frente a `0.0942` de aleatoria bi-nivel, `0.1052` de `classic` y `0.0201` de aleatoria estándar.
  - Semilla `19`: `enhanced + bilevel` alcanza `0.1438` (`39.92 %`, `1,854 MXN`) frente a `0.1060` de aleatoria bi-nivel, `0.0871` de `classic` y `0.0464` de aleatoria estándar.
  - Semilla `41`: `enhanced + bilevel` alcanza `0.1448` (`39.92 %`, `1,827 MXN`) frente a `0.0989` de aleatoria bi-nivel, `0.1113` de `classic` y `0.0301` de aleatoria estándar.
- **Explicación técnica:** Al evolucionar claves continuas para 80 pedidos, el genotipo crece a 92 variables (`9 + 80` reales y 3 materiales) e introduce deriva neutral y fragmentación de caras en `place()`. La política `bilevel` ordena la carga de forma determinista por `(-prioridad, -volumen, id)`, reduce la búsqueda activa a las 12 variables del contenedor y disminuye las comprobaciones de `overlaps()` en un 62.8 % (`570,145` frente a `1,534,184` en 100 evaluaciones medidas con `cProfile`).

---

## Caso 3 · Frente de Pareto multiobjetivo 3D con NSGA-II

- **Selector en la web:** `08 · Rendimiento algorítmico` → `03 · Frente de Pareto NSGA-II (completitud, costo y masa)` → **Cargar en mi ronda**.
- **Configuración cargada:** Hermosillo (`mx-26`, 15 de mayo de 2025, 12:00–16:30), 6 pedidos heterogéneos (`4` a `18 kg`, prioridades `5` a `1`) en 2 paradas, límite `120 kg`, variante `nsga2`, política `bilevel`, población `30`, presupuesto `500`, semilla `7`.
- **Qué ejecutar en vivo:** En **Ejecutar**, pulsa **Optimizar esta ronda** (o **Comparar con búsqueda aleatoria**). En **Resultados**, compara los tres finalistas en la tabla y explora cada uno en el selector **Explorar un diseño** con la vista isométrica.
- **Resultados medidos (semilla `7`, 500 evaluaciones):**
  - `nsga2 + bilevel` obtiene `293 / 500` evaluaciones válidas (frente a `35 / 500` de búsqueda aleatoria con la misma semilla).
  - Los tres finalistas son mutuamente no dominados en `(completitud, costo, masa)` y representan tres compromisos distintos:
    - **Finalista 1 (máxima completitud):** `100.0 %` (`6/6`), `4,653 MXN`, `118.84 kg` (`MODELED_XPS`).
    - **Finalista 2 (mínimo costo):** `66.7 %` (`3/6`), `3,063 MXN`, `54.30 kg` (`ACADEMIC_FOAM_B`).
    - **Finalista 3 (mínima masa):** `50.0 %` (`2/6`), `3,154 MXN`, `39.22 kg` (`ACADEMIC_FOAM_B`).
  - En semillas `19` y `41`, mantiene `255/500` y `313/500` válidas (frente a `28/500` y `29/500` en aleatoria) y conserva tres niveles separados de compromiso (`94.4 %` / `66.7 %` / `50.0 %`).
- **Explicación técnica:** Una función escalar ponderada concentra los finalistas en un único punto de máxima completitud ponderada. `nsga2` aplica ordenamiento rápido no dominado (*Feasibility-First*) y distancia de agolpamiento (*crowding distance*) para conservar en `FinalistArchive(use_pareto=True)` extremos diversos del frente de Pareto.

---

## Verificación independiente y auditoría

Tras descargar cualquier informe JSON desde el botón **Descargar informe (JSON)** en **Resultados**, ejecuta desde la raíz:

```sh
python3.11 -m frioporturnos.verify_search informe.json --export auditoria.json --replay
```

El verificador comprueba el contexto, reconstruye las evaluaciones registradas y reevalúa cada finalista fuera del presupuesto de búsqueda.

## Medición de contraste con el evaluador actualizado

El 3 de diciembre de 2026 se ejecutaron de nuevo los tres escenarios en este
checkout, con Python 3.11.15 en macOS arm64. Se usaron los perfiles descargados
localmente de Aguascalientes y Hermosillo, no los extractos de abril incluidos.
Sus huellas `content_sha256` fueron respectivamente
`ff9b5bbea60af9cb2fab84d4832f77d4c3b45247ef56598a0ca7ac16570dc798` y
`d8bd551969e4445fe88a3cac6436603def634ca0635ada1042512020b52acc82`.
Estas son corridas individuales con los parámetros del catálogo, no una
comparación estadística ni garantía para otras versiones, datos o semillas.

Para repetir las mediciones con los perfiles que estén disponibles en el equipo:

```sh
python3.11 scripts/medir_casos_presentacion.py > mediciones.json
```

El JSON incluye huellas, parámetros y finalistas; `--case` permite ejecutar un
solo identificador del catálogo. El script no descarga perfiles y avisa si falta
cobertura. Repetir las cifras exige los mismos snapshots, versión y parámetros.

| Caso | Configuración | Resultado observado |
| --- | --- | --- |
| Recuperación | Semilla 7, población 20, 300 evaluaciones por método | AG mejorado: generación inicial 0 válidos, 143/300 válidos en total; mejor finalista 8/8, aptitud 0.81079. Búsqueda aleatoria: 0/300 válidos. |
| Alta escala | Semilla 41, población 20, 500 evaluaciones por método | AG mejorado bi-nivel: mejor aptitud 0.14415, 39.92 % ponderado y 19 entregas. Aleatoria bi-nivel: mejor aptitud 0.09887, 36.97 % y 18 entregas. |
| NSGA-II | Semilla 7, población 30, 500 evaluaciones | 239/500 válidos; tres finalistas con completitud ponderada 94.44 %, 50 % y 50 %. Se comprobó el carácter no dominado con la prueba del catálogo. |

Huellas de contexto, en el mismo orden: `baa69edadf0b509c90b8ac731aeaaa885bd6cc3a777f35093ff42d42ee0aefcf`,
`d487fc01eb6cc887670a45f63aa5885548f20ab3f292a3a625a70c523c69d0c8` y
`8303e7cc7e0f2d59f228011292f63b3a78c43422ef6e1cb77dd563a72d235d15`.
Los perfiles descargados se mantienen fuera de Git: sin esos snapshots exactos
no se garantiza reproducir las mismas cifras. La suite
`python3.11 -m unittest discover -s tests -p 'test_scenario_catalog.py' -v`
comprueba propiedades de estos casos si dichos perfiles locales están presentes;
la ejecución completa de esta sección no se deriva exclusivamente de esa prueba.
