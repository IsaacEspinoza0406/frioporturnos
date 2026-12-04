# Guion breve de exposición

## Preparación

Arranca con `python3.11 -m frioporturnos.webapp` y abre
[127.0.0.1:8000](http://127.0.0.1:8000/). Usa la copia sin `.local-data`.
En **Ejecutar → Configuraciones para comparar**, elige cada caso,
pulsa **Cargar en mi ronda** y vuelve a **Ejecutar → Optimizar esta ronda**.
Los resultados guardados del menú son históricos; muestra las corridas nuevas.

## Cuatro demostraciones

| Caso | Qué seleccionas | Qué señalas |
| --- | --- | --- |
| Clima | **04 · Clima → Referencia en Toluca** y luego **Referencia cálida en Tuxtla Gutiérrez** | 15 de abril de 2025: misma ruta y las mismas horas locales y UTC, pedidos, semilla 41, población 20 y presupuesto 120. En ambos se entregan 4/4, al mismo costo y masa; la temperatura máxima de paquete sube de −11,94 a −10,20 °C y disminuye su margen. No uses Hermosillo para el contraste de UTC fijo. |
| Horario | **01 · Horario → Ventana compatible** y **Ventana incompatible** | Solo se mueve Centro de 11:00 a 11:45. `Pedido-01` recibe hasta 11:30: pasa a pendiente por horario, sin ocupar carga. En el primer finalista se entregan 4/4 frente a 3/4. |
| Escala | **06 · Escala → Ronda de 80 pedidos** | Límite total de 110 kg; primera solución 20/80, con 60 pendientes por masa. La completitud ponderada 33,61 % no equivale a 20/80. Muestra la tabla de razones. |
| Puertas | **07 · Acomodo y puertas → Dos paradas · dos compartimentos**, selecciona **Finalista 3** | Parada-A → C1 y Parada-B → C2 en el mismo diseño. Abre el **Orden de descarga validado** y salta por ambas paradas en 3D o usa SVG. Se muestran los eventos y el orden validado, no una trayectoria física. |

## Qué defender

1. El genoma de referencia tiene **9 + n reales y 3 materiales**. Bi-nivel fija las claves de los pedidos: se compara como alternativa, no como sustituto.
2. La búsqueda comparte presupuesto con la aleatoria. La mejor aptitud observada y un representante Pareto no son lo mismo. Si se muestran menos de tres, se informa por qué no se muestran más, sin inferir imposibilidad.
3. Señala el panel de temperatura (°C, hora de la ronda, intervalo permitido, marca de entrega). El clima es ERA5: reanálisis, no pronóstico ni medición interior.
4. Solo en la evidencia de estrés aparecen 80/80: **no** sustituye a la ronda realista. La verificación geométrica es axial, con apoyo total idealizado y refrigerante rígido o bandeja que puede soportar; no prueba resistencia real o movimientos alternativos.

Si no hay WebGL usa el SVG. Si hay que acortar tiempo de exposición, abre los
JSON verificados como evidencia externa o repite con menor presupuesto y
declara que será otra corrida. [Reproducibilidad y límites](entrega-offline.md).
