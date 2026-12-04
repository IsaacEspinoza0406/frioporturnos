# FríoPorTurnos

Simulador académico de una ronda de reparto refrigerado. Un algoritmo genético explora contenedores de dos compartimentos con puertas independientes y decide qué pedidos intentar cargar. Busca menor costo y masa, y mayor completitud ponderada. Un diseño finalista debe respetar ventanas, masa, geometría, rango térmico y el retiro axial conservador de su carga.

## Arranque local sin internet

Con **Python 3.11**, en la raíz de la copia descomprimida o del repositorio:

```sh
python3.11 --version
python3.11 -m frioporturnos.webapp
```

Abre [127.0.0.1:8000](http://127.0.0.1:8000/). En Windows, el comando es `py -3.11 -m frioporturnos.webapp`. No hace falta instalar dependencias de Python ni ejecutar un gestor de paquetes. La base IANA de zonas horarias debe estar disponible para Python; la prueba de la candidata se hizo en macOS. Usa `--port 8001` si el puerto está ocupado y `Ctrl+C` para detener el servidor.

**Para exponer:** sigue el [guion de las cuatro demostraciones](docs/guion-demo-mejoras.md). En **Ejecutar → Configuraciones para comparar**, carga el preset, vuelve a **Ejecutar → Optimizar esta ronda** y examina **Resultados**. Elige otro diseño con el selector. La interfaz ofrece plano SVG, isométrica SVG y Three.js local, con respaldo isométrico si falla WebGL. El salto por parada resalta la puerta abierta y el JSON guarda el orden de retiro, sin animar una trayectoria.

Todos los presets incluidos pueden ejecutarse sin `.local-data` y sin CDN. Los perfiles de capitales cubren **fechas concretas de 2025**, no toda la oferta del selector; consulta [fuentes y cobertura](docs/clima-capitales-local.md). Los perfiles heredados de Suchiapa y Tuxtla están en `data/climate`. Las rondas personalizadas preservan los horarios y ventanas de entrada. Si hay un perfil externo en `.local-data`, se prioriza; **usa la copia limpia** para reproducir los informes de esta entrega.

## Leer un resultado y reproducirlo

- **Válido** significa que el modelo verificó todos sus requisitos. Un intento sin integración completa se registra **no evaluado**, no como inviable.
- La selección muestra hasta tres finalistas distintos e indica cuántos faltan. En NSGA-II el primer representante del frente y la mejor aptitud observada son magnitudes distintas.
- La descarga simplifica cada puerta a su sección interior completa; no certifica holguras, resistencia de empaques, dinámica, participación del operario ni maniobras reales. Si hay poco margen térmico, la clasificación puede ser sensible al paso numérico. Los costos y temperaturas son estimados.
- **Demostraciones guardadas** son históricas. Usa los presets y ejecuta una corrida nueva para mostrar el evaluador de esta versión.

Descarga el informe de una **ronda personalizada** y, desde la misma revisión/insumos, verifica finalistas y repite su búsqueda:

```sh
python3.11 -m frioporturnos.verify_search informe.json --replay --export auditoria.json
```

Para recuperar todos los puntos de un finalista, incluso si la vista alcanzó el cupo de muestras, añade `--trace-jsonl traza.jsonl --run 1 --rank 1`. Búsqueda, reconstrucción de trazas y verificación tienen conteos separados.

## Pruebas y documentación

```sh
python3.11 -m unittest discover -s tests -v
node --test tests/*.test.cjs
```

- [Guion de exposición](docs/guion-demo-mejoras.md)
- [Reproducibilidad offline y comandos de auditoría](docs/entrega-offline.md)
- [Matriz de requisitos, pruebas y evidencia](docs/matriz-entrega-local.md)
- [Evidencia y límites de la candidata](docs/evidencia-candidata.md)
- [Inventario y decisiones de conservación](docs/inventario-entrega.md)
- [Búsqueda y aptitud](docs/Busqueda.md) · [Modelo térmico y descenso del refrigerante](docs/Modelo_Termico.md)
- [Perfiles climáticos, atribución y fechas](docs/clima-capitales-local.md) · [Casos algorítmicos y resultados históricos](docs/casos-rendimiento-algoritmico.md)
