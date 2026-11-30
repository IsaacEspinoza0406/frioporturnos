# Diagnóstico, pedidos y progreso de búsqueda

- Cuando un método no encuentra finalistas, resumir las restricciones observadas por evaluación (no por pedido), incluir orientación breve y aclarar que el presupuesto explorado no prueba imposibilidad. Conservar el informe y distinguir de errores.
- Para listas largas, buscar por identificador y filtrar por parada, sin alterar la ronda, el borrador ni los pedidos enviados al algoritmo. La validación debe revelar un pedido con error aunque el filtro lo oculte.
- Mostrar evaluaciones completadas y método actual, con total acumulado al comparar métodos. Conservar el resultado anterior mientras se calcula y al cancelar; no producir informes parciales ni alterar el algoritmo o su presupuesto.
- Medir la edición con 80 pedidos y probar las corridas largas. La cancelación, si aporta valor, será cooperativa entre evaluaciones con estado terminal explícito. Si hay un cuello de botella en la captura, corregirlo y medir de nuevo.

## Verificación local

- Navegador: se llegó de 1 a 80 pedidos con 79 acciones de agregar; se buscó un ID sin distinguir acentos, se reveló y enfocó el campo inválido de un pedido oculto, se filtró por la segunda parada y se duplicó un pedido en ese filtro.
- Sondeo orientativo de una ejecución: 23.9 s para las 79 acciones, 122 ms para filtrar y leer la vista, 400 ms para duplicar y leer la vista. Estos tiempos incluyen el controlador de navegador, sin línea base comparable; no representan latencia aislada de la app. En agregados y duplicados, el código ya no reconstruye todas las filas: añade una sola.
- Comparación de hasta 4,000 evaluaciones: se observó el contador en ejecución y se canceló sin cambiar la demostración abierta. El caso controlado sin finalistas reportó temperatura inferior al límite en 5 de 5 evaluaciones.
