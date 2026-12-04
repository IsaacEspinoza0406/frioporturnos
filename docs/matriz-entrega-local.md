# Matriz de verificación de la candidata local

Referencia inmutable: `IA/U3/FrioPorTurnos_Propuesta_Actualizada.md` (versión aprobada). SHA-256 inicial:
`a77e7c685ac258eae27c662e6071d3564a6b96a587ee9b9c49175a075d74dcbd`.
La matriz distingue lo comprobado en la línea base de lo que falta verificar en la candidata.

| Criterio de la propuesta o de la entrega | Implementación | Prueba, comando o artefacto | Evidencia y estado |
| --- | --- | --- | --- |
| Inventario, propuesta y cambios previos | Rama `codex/candidata-offline` en worktree separado de `develop`; incorporación autorizada de trabajo previo en `b6f2e33` | `shasum -a 256`, `git status --porcelain=v1 --untracked-files=all`, `git diff --check` | Línea base `develop` `f3105ea`, upstream `origin/develop`; principal `main` `0324a4c`, upstream `origin/main`. En principal: 20 modificados, 21 no rastreados, sin staged. SHA final pendiente. |
| Suites y benchmark de línea base | Python 3.11.15, Node 22.23.1, Chrome 158.0.8127.108, macOS 26.7.4 arm64 M1 | `python3.11 -m unittest discover -s tests -v`; `node --test tests/*.test.cjs`; `python3.11 scripts/benchmark_acomodo.py` (árbol auditado) | `develop`: 164 casos Python (163 pasan, 1 omitido por insumos), 9 JS. Árbol auditado: 181 Python y 17 JS verdes con insumo local. Estrés previo 80/80, 1 000 kg de límite, solo acomodo: mediana 0,1285 s, 3 repeticiones; comparación de código versionado 0,8890 s. |
| §§ 5, 6, 10 · Una salida, 1 a n, orden/horas fijos, dimensiones, urgencia y ventanas, límites vehículo y refrigerante | Modelos, editor y validación de escenarios | Suites + diferencias entre entradas del guion | Pendiente comprobar en candidata. |
| §§ 5–6 · Contenedor de dos puertas; rangos y genoma 9 + n reales, 3 materiales; claves evolucionan en referencia | Espacio de búsqueda; bi-nivel alternativo identificado | Pruebas de genes, par de aperturas de un mismo finalista | Pendiente comprobar en candidata. |
| §§ 7–8 · Costo, masa, completitud y aptitud de referencia; térmica obligatoria | Evaluador y catálogo; registro de escenarios, objetivos y margen | Balance, agotamiento, convergencia, estrés, validación de informes | Recorte de series y fallo de integración antes abortaban; corrección pendiente. |
| §§ 6, 8 · Descarga conservadora obligatoria, no certificación física | Abertura, barrido traslacional, apoyo y orden por parada | Early/Late, obstrucción tardía, apoyo múltiple, misma parada y dos puertas | Pendiente de implementación, evidencia por retiro y replay. |
| § 9 · Catálogos y clima horario de 2025, con datos iniciales Tuxtla y Suchiapa | Datos versionados y extractos limitados adicionales | Inventario SHA, fuente, licencia, fechas, zona/cobertura; paquete limpio | Pendiente. Los pares normativos no deben requerir `.local-data`. |
| § 11 · Tres diseños válidos distintos o faltantes explícitos | Archivo, esquema de informe, UI y replay | Regresión 0–2 finalistas, distinción representante y mejor aptitud observada | Pendiente. Históricos no son evidencia del evaluador nuevo. |
| § 11 · Planos, curvas por paquete, marcas y tablas con unidades y razones | SVG/2D y Three.js local, respaldo sin WebGL | Navegación por teclado, CSP, revisión de vistas y gráficos | Pendiente. |
| Demostración · Clima fresco/cálido | Mismos pedidos, ruta, ajustes, semilla y presupuesto | Par histórico con costos, masa, temperaturas y completitud | Pendiente. |
| Demostración · Cambiar solo una hora | Par de escenarios con ventana fija | Al menos un pedido pasa a pendiente por horario | Pendiente. |
| Demostración · Ronda de 80 heterogéneos | Caso de masa y espacio realistas | Cargados y pendientes con razones | Pendiente. |
| Demostración · Aperturas | Un finalista entrega en dos paradas y abre ambas puertas asignadas | Eventos térmicos y comprobación geométrica concordantes | Pendiente. |
| Estrés separado · 80/80 ligeros | Ensayo sintético, no confundir con la ronda realista | Masa límite, cargas y número térmicamente evaluado | Pendiente. |
| AG · Comparaciones con aleatoria y NSGA-II | Presupuesto, evaluador y política iguales por par; semillas 7/19/41 | Poblaciones iniciales, desempates, objetivos constantes, permutación y Pareto | Regresiones reproducidas para objetivos constantes y empates; faltan corrección y comparaciones. |
| Portabilidad · Arranque, visor, exportación y replay sin red | Copia limpia y selección explícita de insumos | Bloqueo comprobado con control negativo externo y positivo loopback | Pendiente. |
| Rendimiento y limpieza | Muestra, mediana, p95, bytes, válidos/duplicados/no evaluados, trazabilidad | Benchmark comparable; manifiesto conservar/archivar/excluir; README y guion | Pendiente. No se han borrado o movido archivos. |

No se encontró una política de IA aplicable en la propuesta, el directorio U3 disponible ni instrucciones `AGENTS.md` del repositorio o sus padres inmediatos. Esto no implica que no exista una instrucción externa no accesible.
