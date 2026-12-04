# Inventario de la entrega local

Se trabajó en un worktree separado sobre `develop` `f3105ea` y los avances
previos de FríoPorTurnos se incorporaron con autorización en `b6f2e33`.
El árbol principal `main` `0324a4c` no se toca; no se publica ni integra.

| Área | Decisión y referencias contrastadas |
| --- | --- |
| Propuesta normativa U3 | **Conservar fuera del repositorio y del paquete**: solo lectura; SHA-256 inicial/final en la [matriz](matriz-entrega-local.md). |
| Cambio ajeno `Guion_Exposicion_SoundGraph.md` | **Conservar en su lugar**: no pertenece al proyecto, no se copió a la candidata o al kit y no se añadió a Git. |
| `.local-data`, `__pycache__` | **Conservar originales, excluir derivaciones/cachés del kit**. No son necesarios: todos los presets tienen insumos distribuidos. Ni el servidor ni el runner de la demo se conectan al proveedor. |
| Año 2025 de Suchiapa y Tuxtla | **Conservar ambos íntegros** en árbol y paquete: la propuesta exige los datos iniciales de 2025, las pruebas de clima comprueban integridad/cobertura y los endpoints históricos utilizan Suchiapa. No se deduplican dos conjuntos con coordenadas de celda iguales si sus valores difieren. |
| Capitales en `data/climate/capitals` | **Conservar originales y versiones previas en Git**. Kit: cada `current.json` y el snapshot al que apunta. El Hermosillo breve anterior se preserva como versión histórica; ningún preset, prueba ni script del kit depende de su puntero antiguo. |
| `frioporturnos/`, `examples/`, catálogos, `tests/`, `scripts/`, docs | **Conservar/incluir** para ejecutar la aplicación y verificar criterios. Scripts de reconstrucción del clima requieren una copia de los datos originales solo si se quieren recrear los extractos; no se usan al ejecutar el kit. |
| `results/` versionados | **Conservar sin cambios y marcar como evidencia histórica**. El kit incluye los cinco informes/referencias usados por `webapp.SAVED` y por las pruebas de procedencia. Los restantes son salidas generadas de auditorías/ejemplos previos; quedan intactos en el repositorio, fuera del kit. |
| Reportes, capturas y mediciones de la candidata | **Separar como evidencia regenerable**. No mezclar con los JSON históricos ni incluir archivos generados grandes en el kit de código. |
| Archivos retirados o movidos | **Ninguno**. Solo se cambia el puntero de Hermosillo; el snapshot anterior sigue en Git. |

Contraste de dependencias: README y documentación enlazados; `SCENARIOS`,
`CLIMATES`, `SAVED` y rutas estáticas en `webapp.py`;
referencias a informes en las suites; rutas de los scripts; punteros de
snapshots autenticados; manifiesto en el tar de la revisión exacta.
