# Rediseño de FríoPorTurnos: consola de laboratorio

## Objetivo y alcance
Rediseñar la aplicación web existente con una estética monocromática retro de consola científica y navegación por secciones, sin eliminar ni alterar las funciones, los datos de entrada, los cálculos, las validaciones o los resultados actuales. Es un rediseño funcional y visual; no cambia el modelo, el algoritmo, el API ni los datos climáticos. La maqueta generada es una referencia visual, no una fuente de requisitos o datos.

## Organización e interacción
Una barra superior identificable y accesible permite abrir Ronda, Pedidos, Vehículo, Ejecutar, Resultados y Catálogo. Solo una sección está visible; desplazarse nunca navega a otra sección. Cada sección permite desplazamiento vertical para contenidos largos. La barra permanece accesible en pantallas pequeñas sin impedir acceder al contenido. Cambiar de sección conserva el borrador y la ejecución en curso, sin reinicializar controles; muestra la sección activa. Los errores de validación indican el apartado y permiten navegar al campo afectado, incluido cuando está oculto. Los mensajes de progreso y errores permanecen accesibles.

- **Ronda:** capital, cobertura y actualización climática individual o total, fecha, horas y offsets ambiguos, secuencia de paradas, horarios y aperturas.
- **Pedidos:** lista y todos sus campos, añadir, editar, eliminar, duplicar y configurar número de copias; accesible con 80 pedidos.
- **Vehículo:** dimensiones, masa máxima, refrigerante disponible, tipo y acceso al catálogo.
- **Ejecutar:** pesos, referencias, semilla, población, presupuesto, correr genético o comparar. Mantener además el flujo existente de escenarios y demostraciones, sus controles y comparación, claramente distinguido del editor personalizado.
- **Resultados:** demostraciones, origen, descarga JSON, finalistas y selección, métricas, distribución por capa, pendientes, curvas térmicas, eventos y refrigerante, historia y comparación, repetir con otro clima y ver ambas corridas. Mantener estados sin resultados y sin finalistas.
- **Catálogo:** consulta íntegra de materiales, refrigerantes, propiedades y procedencia.

La disposición concreta puede adaptarse al HTML y JavaScript actuales, manteniendo referencias y comportamientos; no duplicar formularios de manera que se desincronicen. Mantener semántica de formularios, asociación de etiquetas y funcionalidad al navegar entre secciones. No prometer persistencia entre reinicios: ese alcance no cambia.

## Lenguaje visual
Grafito y negros suaves con capas grises cercanas; texto claro de contraste suficiente, límites sutiles y un único lenguaje de profundidad basado en bordes. Acabado retro técnico inspirado en instrumentos, sin neón ni efectos CRT, parpadeo o texturas que entorpezcan la lectura. Tipografía de sistema legible para el cuerpo y monoespaciada para datos y etiquetas técnicas; alineación de cifras y espaciado consistente. Gráficas y diagramas utilizan patrones de línea, símbolos y etiquetas, no solo color; leyendas deben corresponder a su representación real. Botones, controles, estados activos, foco, progreso, vacíos y errores son claramente identificables. Movimiento breve, no bloqueante y respetuoso de la preferencia de movimiento reducido.

## Accesibilidad y adaptación
Operación completa por teclado, foco visible y orden lógico; etiquetas accesibles, estado de navegación anunciado y mensajes de error/progreso apropiados. Tamaño de texto ampliable y contraste suficiente; sin depender exclusivamente de color. En móvil la navegación superior podrá desplazarse horizontalmente y los datos anchos tendrán desplazamiento propio sin recortar controles ni página. No crear componentes de fecha personalizados si ello perjudica la accesibilidad o fiabilidad de los controles nativos.

## Verificación y aceptación
1. Inventariar y conservar todos los controles, acciones y resultados existentes, incluyendo demostraciones y flujos de escenarios heredados.
2. Comprobar que solo la sección elegida está visible, que su scroll no cambia de sección y que volver a cada sección conserva campos, pedidos, paradas y estado.
3. Probar validación desde secciones distintas, horas ambiguas/inexistentes, descarga de clima individual y total, catálogo, carga de demos, ejecución genética, comparación aleatoria, resultado sin finalistas y errores.
4. Probar informes, acomodo por capas, curvas, historial, repetición de clima y descarga JSON; contrastar datos y comportamiento con la versión previa sin cambiar cálculos.
5. Verificar uso de teclado, foco, contraste, movimiento reducido, escritorio y móvil, incluyendo una ronda de 80 pedidos y accesibilidad de la navegación.
6. Ejecutar pruebas Python existentes, verificaciones de JavaScript y pruebas web de integración que se añadan. Documentar cualquier limitación no comprobada; no afirmar equivalencia total si falta evidencia.

## Fuera de alcance
Modificar física, algoritmo genético, catálogos, proveedor climático o reglas de negocio; crear cuentas, publicación en internet, persistencia nueva o nuevas funcionalidades no aprobadas.
