# Diagnóstico, pedidos y progreso de búsqueda

- Cuando un método no encuentra finalistas, resumir las restricciones observadas por evaluación (no por pedido), incluir orientación breve y aclarar que el presupuesto explorado no prueba imposibilidad. Conservar el informe y distinguir de errores.
- Para listas largas, buscar por identificador y filtrar por parada, sin alterar la ronda, el borrador ni los pedidos enviados al algoritmo. La validación debe revelar un pedido con error aunque el filtro lo oculte.
- Mostrar evaluaciones completadas y método actual, con total acumulado al comparar métodos. Conservar el resultado anterior mientras se calcula y al cancelar; no producir informes parciales ni alterar el algoritmo o su presupuesto.
- Medir la edición con 80 pedidos y probar las corridas largas. La cancelación, si aporta valor, será cooperativa entre evaluaciones con estado terminal explícito. Si hay un cuello de botella en la captura, corregirlo y medir de nuevo.
