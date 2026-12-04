# Revisión histórica de aceptación y ensayo local

> Evidencia histórica. La candidata actual y sus verificaciones están en la [matriz de entrega](matriz-entrega-local.md).

Revisión del 30 de noviembre de 2026 sobre la rama `codex/frioporturnos-demo-final`, base de revisión `a50cab0`. Los resultados no son una certificación física ni una garantía de optimalidad. Los perfiles climáticos son datos locales externos a Git; los resultados pueden variar con sus versiones.

## Matriz resumida frente a la propuesta

| Aspecto | Evidencia y estado | Límite o diferencia |
| --- | --- | --- |
| Una ronda, paradas y ventanas | Rondas configurables y casos de horario ejecutados; un pedido incompatible queda pendiente por horario. | No se revisaron visualmente todas las combinaciones de fechas y zona horaria. |
| Paquetes y vehículo | Entradas de dimensiones, masa, prioridad, temperaturas, paradas y ventanas; caso de 80 ejecutado en núcleo. | La web limita a 120 pedidos, 96 paradas y 24 horas; la propuesta dice 1 a n sin límite explícito. |
| Variables de decisión | El espacio declara nueve valores físicos, claves por pedido y tres materiales; el resultado visible de dos pedidos mostró 11 valores reales y tres materiales. | No se hizo auditoría matemática exhaustiva de todos los operadores y límites en esta revisión. |
| Acomodo | Se comprueban geometría y colisiones; el escenario nuevo produjo un finalista con C1 y C2 ocupados. | El código intenta C1 y luego C2; no selecciona explícitamente primero el compartimento según el orden de entrega. El texto original lo plantea como posibilidad, no garantía. No verifica estabilidad mecánica. |
| Restricción térmica y objetivos | Caso compatible devolvió finalistas y caso incompatible ninguno; interfaz expone fórmula y resultados. | Modelo académico; no equivale a pruebas físicas ni asegura óptimo global. No se contrastaron manualmente todos los cálculos térmicos. |
| Clima | Selector ofrece 32 capitales y ejecución con perfiles locales disponibles. Comparación de métodos y fecha original visible en navegador. | Sustituye las localidades iniciales de la propuesta según decisión posterior del usuario. ERA5 es reanálisis, no medición directa; cobertura depende de archivos locales y no se verificó íntegramente para las 32. |
| Resultados y algoritmo | En navegador se mostraron tres finalistas, dimensiones, masa, curvas y explicación específica de AG y búsqueda aleatoria. | Los tres son los mejores encontrados por la búsqueda y su archivo, no una prueba de los tres mejores globales. Contraste independiente completo contra JSON aún pendiente. |
| Comparación climática y demostración de escala | Casos Toluca, Hermosillo y 80 pedidos ejecutados individualmente en núcleo; ronda de 80 repetida en navegador de Aguascalientes a Hermosillo. | Falta ensayar visualmente el par Toluca/Hermosillo. |

## Casos ejecutados en núcleo

Se ejecutaron los 14 casos existentes con sus configuraciones y perfiles locales. Todos los casos de simulación produjeron tres finalistas excepto temperatura incompatible, que produjo cero; el caso de entrada inválida rechazó el fin anterior a la salida. Ejemplos: horario incompatible dejó Pedido-01 por horario; capacidad limitada dejó pedidos por masa; el caso de 80 reportó 20 pedidos cumplidos en su primer finalista. Esos resultados son específicos de esta corrida, semilla, presupuesto y datos locales.

## Ensayo visual efectuado

- Caso dos paradas: una corrida anterior de 300 evaluaciones mostró tres finalistas; el tercero ocupó ambos compartimentos. La tabla corrigió las dimensiones e indica los compartimentos ocupados.
- La comparación AG/aleatoria mostró 300 evaluaciones por método y la explicación correspondiente a cada uno.
- Entrada inválida: se cargó y se intentó ejecutar; la interfaz indicó que la corrida no se inició porque el fin era anterior a la salida.
- Caso de 80 pedidos: en Aguascalientes, el primer finalista mostró 20 cumplidos, 60 pendientes y 109.05/110 kg; se visualizaron los motivos por masa. Al repetir con Hermosillo, conservando la fecha local, el primer finalista mostró 20 cumplidos y 107.97/110 kg. Esto es evidencia de una ejecución, no una conclusión general sobre los climas.
- La confirmación para reemplazar el borrador de prueba apareció al cargar la ronda de 80.
- Borrador: se cambió la apertura de 60 a 90 segundos, apareció el aviso de configuración modificada y, tras recargar y restaurar, permanecieron los 90 segundos y el aviso.
- Se ejecutó de nuevo el caso de dos paradas mediante HTTP y se recuperó el JSON del endpoint de descarga. El verificador del proyecto reprodujo sus finalistas (`all_verified: true`); el primer finalista coincide con la pantalla observada: aptitud 0.8566, costo 2,839.54 MXN, masa 32.03 kg, dimensiones 216.7 × 121.6 × 108.6 cm y 2 de 2 pedidos. Este verificador comparte el modelo del proyecto: no valida independientemente su física.
- Por decisión del usuario, no se requiere comprobar que el navegador guarde el informe como archivo. La función no se retiró y la comprobación por HTTP se conserva como evidencia.
- Arranque fresco en puerto 8018 con Python 3.11: `/api/options` respondió con 14 configuraciones y 32 capitales; se detuvo únicamente el servidor de prueba. Suite: 129 pruebas Python y 7 JavaScript aprobadas.
- Pendiente: recorrer visualmente los pares restantes y ampliar el contraste de pantalla contra el JSON a otras rondas.

## Arranque local para el ensayo

Desde la raíz del checkout de la versión que se presentará, comprobar `git branch --show-current` y `python3.11 --version`, y ejecutar:

```sh
python3.11 -m frioporturnos.webapp --port 8017
```

Abrir `http://127.0.0.1:8017/` y mantener la terminal abierta. Si el puerto está ocupado, identificar el proceso antes de reutilizarlo; no cerrarlo sin comprobar a quién pertenece. El puerto 8000 se observó sirviendo una instancia anterior, por lo que no debe asumirse que muestra esta rama. Verificar que los perfiles locales de Aguascalientes, Toluca y Hermosillo cubran el 15 de abril de 2025 antes de la presentación.

## Guion breve

1. Abrir una configuración, mostrar pedidos, prioridades, ventanas, vehículo y clima como entradas fijas.
2. Explicar que el algoritmo genera dimensiones, divisor, espesores, refrigerante, materiales y claves de carga; la ruta y las prioridades no son variables de decisión.
3. Ejecutar y explicar restricciones, aptitud, finalistas, pedidos pendientes, acomodo y temperatura; para dos compartimentos, elegir el finalista con C1 y C2 en la tabla.
4. Comparar con búsqueda aleatoria bajo el mismo presupuesto; el resultado es de esa semilla, no prueba de superioridad general.
5. Mostrar entrada inválida y distinguirla de una búsqueda válida que no encuentra finalistas.

## Límites y pendientes posteriores a la integración

La autorización de integrar a `main` no equivale a certificar cumplimiento total ni la física del simulador. Antes de exponer, ensayar los pares restantes y verificar los perfiles requeridos en la máquina de presentación. Para una auditoría más amplia, comprobar la cobertura de las 32 capitales y contrastar más informes y cálculos; eso no se da por realizado en esta revisión.
