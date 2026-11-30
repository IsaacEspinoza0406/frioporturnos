# Conservar la captura de la ronda

1. Cambiar de capital cambia la fuente y la zona horaria, no las fechas y horas locales ya capturadas. Validar el rango disponible y las horas inexistentes o repetidas. Si cambia la zona, volver a pedir el desfase explícito solo donde sea necesario.
2. Autoguardar en el navegador el borrador editable (incluidos valores incompletos, paradas, pedidos y parámetros). Mostrar recuperación explícita al recargar y no sobrescribir el borrador pendiente. Nueva ronda descarta el guardado solo tras confirmación. Un error de almacenamiento no impide editar o ejecutar; no presentar como guardados los datos que no se pudieron escribir.
3. No guardar ni restaurar resultados del optimizador, no tocar el modelo ni descargar clima. Verificar cambio de capital con múltiples horarios, restauración tras recargar, horario estacional, datos inválidos y fallos de almacenamiento.
