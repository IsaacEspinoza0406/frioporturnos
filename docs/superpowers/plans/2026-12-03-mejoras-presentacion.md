# Plan de implementación: FríoPorTurnos para exposición

Referencia: docs/superpowers/specs/2026-12-03-mejoras-presentacion-design.md. Prioridad: presentación primero. Antes de cada fase, respetar y revisar los cambios locales preexistentes; no descartarlos. No publicar resultados ni prometer rendimiento o validez física sin verificación.

**Cambio de alcance solicitado:** se omite el ensayo final del navegador sin Internet. No se debe afirmar que ese ensayo se realizó; las comprobaciones automatizadas de recursos locales y de perfiles con conexiones bloqueadas son evidencia separada.

## 0. Preparar y medir

- [ ] Revisar git status y diferencias, especialmente README.md, scenario_catalog.py y sus pruebas; preservar archivos no relacionados. Determinar cómo continuar en develop sin perder cambios; no hacer limpieza, reset ni cambio de rama que los sobrescriba.
- [ ] Ejecutar `python3 -m unittest discover -s tests -v` y `node --test tests/*.test.cjs`; registrar intérpretes, fallos y duración. Investigar fallos preexistentes antes de atribuirlos a cambios.
- [ ] Diseñar benchmark reproducible del evaluador con semilla y escenarios documentados: carga pequeña, escala-80 de 110 kg y variante de alta masa disponible. Registrar número de pedidos cargados, tiempo por evaluación y distribución de tiempos; repetir suficientemente y guardar método y resultados.
- [ ] Inventariar resultados guardados y afirmaciones de README y docs que dependan del evaluador, de la semilla o de perfiles climáticos.

## 1. Corrección y presentación inmediata

### 1.1 NSGA-II
- [ ] En tests/test_nsga2.py reproducir el recorte de un frente con distancias iguales y aptitudes distintas; cubrir fitness negativo, cero, ausente y desempate por evaluación, respetando la precedencia de validez.
- [ ] Corregir en frioporturnos/optimization.py el desempate; evitar confundir 0 con None. Conservar primero frente y crowding distance.
- [ ] Ejecutar pruebas NSGA-II y suite de regresión; confirmar selección determinista y ausencia de efectos sobre otras variantes.

### 1.2 Gráfica y colores
- [ ] En frioporturnos/web/index.html sacar la evolución del AG del panel cerrado o mostrarla por defecto, sin duplicar identificadores. Conservar diagnóstico técnico secundario plegable.
- [ ] En app.js e interfaz añadir una paleta categórica estable por parada y una leyenda textual; mantener identificadores, selección de nivel, tabla y plano superior. Marcar refrigerante sin atribuirle categoría de pedido.
- [ ] Añadir o actualizar pruebas en tests/search_diagnostics.test.cjs, tests/isometric_layout.test.cjs y tests/test_web_redesign_contract.py según corresponda. Revisar visualmente datos vacíos, una o muchas paradas y ambos modos existentes.

## 2. Compartimentos, soporte y rendimiento

### 2.1 Política de asignación
- [ ] Definir partición determinista de paradas tempranas y tardías, incluidos casos de una parada, número impar y empates; documentar la decisión y su carácter heurístico antes de programarla.
- [ ] Añadir pruebas en tests/test_phase1.py o módulo dirigido: preferencia por parada, fallback cuando no cabe, ambas puertas, masa, ventanas y determinismo. Verificar eventos térmicos y que los pedidos no se dupliquen.
- [ ] Cambiar frioporturnos/evaluation.py sin alterar la prioridad de procesamiento ni las restricciones existentes salvo lo documentado; pasar pruebas del evaluador y térmicas.

### 2.2 Soporte y empaque
- [ ] Elegir umbral de soporte geométrico y política de contacto con refrigerante, justificarlos como supuestos académicos; documentar que no modelan resistencia, vibración ni estabilidad dinámica.
- [ ] Crear pruebas de piso, apoyo suficiente e insuficiente, varias superficies, borde, contacto, refrigerante y precisión numérica. Definir cálculo de área de unión sin contabilizar áreas solapadas dos veces.
- [ ] Comparar heurísticas deterministas de puntos candidatos con la implementación anterior usando los benchmarks de fase 0. Exigir límites, no solapamiento y soporte, registrando también pedidos y prioridad cargados.
- [ ] Implementar la opción elegida, validar orientaciones y reproducibilidad, ejecutar regresiones; ajustar el objetivo de tiempo a las mediciones sin prometer milisegundos. Investigar pérdidas de calidad o factibilidad antes de continuar.

## 3. Clima histórico reproducible

- [ ] Comparar muestras, cobertura y metadatos de data/climate/tuxtla_2025.json y suchiapa_2025.json; comprobar si aportan diferencias en los periodos de la ronda. No suponer diferencias por el nombre de localidad.
- [ ] Elegir dos perfiles o periodos históricos distinguibles con fuente, licencia, zona horaria y cobertura; incluir una alternativa local redistribuible respetando licencia y tamaño del repositorio. No depender de archivos ignorados ni de una descarga en la presentación.
- [ ] Implementar escenarios comparables con igual carga, ruta y configuración; cuando se cambie fecha, trasladar todas las ventanas y paradas coherentemente y señalarlo. Distinguir reanálisis de observación y perfiles sintéticos.
- [ ] Actualizar scenario_catalog.py, webapp.py y pruebas aplicables sin sobrescribir los cambios existentes; verificar cobertura completa, diferencia real, ejecución sin red y ausencia de promesas de cambio de ganador.

## 4. Visor interactivo

- [ ] Revisar CSP, mecanismo de servir archivos locales, accesibilidad y licencia antes de seleccionar una versión local de Three.js y sus controles; documentar procedencia y no usar CDN al ejecutar.
- [ ] Definir adaptador de geometría desde exterior, interiores, reservas y loaded a coordenadas globales; probar ambos compartimentos, divisor, dimensiones y ausencia de paquetes.
- [ ] Agregar opción 3D junto a isométrica y plano superior; incluir cámara, zoom, restauración, paredes visibles, selección de paquete y texto alternativo. Mantener tabla de coordenadas y fallback ante fallo de WebGL.
- [ ] Agregar modo de color por parada, prioridad y estado térmico, con leyenda y estado sin datos; mantener correspondencia estable al cambiar de finalista.
- [ ] Construir línea de tiempo a partir de temperature_series y events: definir lectura entre muestras, tratar zona horaria y eventos simultáneos, actualizar entregas y aperturas sin inventar animaciones o datos. Probar antes, durante y después de la entrega y datos incompletos.
- [ ] Revisar manualmente interacción, etiquetas, rendimiento y ejecución desconectada. Evitar fugas de recursos al cambiar de resultado o abandonar el visor.

## 5. Integración y ensayo

- [ ] Identificar informes antiguos cuyo contexto haya cambiado; reevaluar y regenerar o etiquetar como históricos. Revisar versión de datos, huellas, importación y verificadores de informes antes de cualquier cambio de formato.
- [ ] Actualizar README, docs/Busqueda.md, documentación térmica y guía de exposición con datos observados, metodología y limitaciones; no mantener cifras que no se hayan reproducido.
- [ ] Ejecutar suite completa, casos dirigidos, comparativa de benchmarks y recorrido visual. Registrar resultados reales y fallos restantes.
- [ ] Ensayar sin conexión: problema, configuración, AG y curva, finalistas, dos compartimentos, ruta térmica, comparación climática y limitaciones. Preparar alternativa para búsqueda lenta, cero finalistas o WebGL no disponible.

## Finalización

Cada entrega requiere pruebas relevantes, revisión del diff y preservación del trabajo previo. No se considera validación de ingeniería física. Para publicación y sincronización de ramas, verificar el estado y acordar cualquier operación que pueda afectar cambios existentes.
