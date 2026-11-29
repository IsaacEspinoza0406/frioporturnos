# Plan de implementación: clima por capital

1. Catalogar y verificar las 32 capitales con sus zonas IANA y coordenadas representativas.
2. Desarrollar conversiones temporales UTC/local con pruebas de huecos y horas repetidas.
3. Implementar descarga ERA5 por capital con periodos y muestras UTC verificadas, conservación atómica/versionada y prueba de actualización fallida.
4. Adaptar rondas y simulación a instantes explícitos, preservando el camino de datos históricos previo y sus huellas.
5. Conectar selección y actualización al navegador, información de cobertura y manejo de ambigüedades, manteniendo funcionamiento offline de datos almacenados.
6. Ejecutar pruebas automatizadas y navegador con ambas zonas, pruebas de 32 datos reales y perfiles históricos. Documentar cualquier límite o fallo sin atribuirle cobertura inexistente.
7. Con pruebas satisfactorias: commits y push a develop, integración remota a main y sincronización local de main y develop.
