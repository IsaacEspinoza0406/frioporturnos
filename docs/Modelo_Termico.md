# Modelo académico de Fase 2

La propuesta académica original es la fuente de verdad.
Este documento fija decisiones técnicas que aquella deja abiertas. La simulación
no es una certificación de conservación de alimentos. No modifica el recorrido,
las prioridades ni las ventanas de recepción.

## Catálogos y contabilidad

[catalogs.json](../data/catalogs.json) declara unidad y procedencia por valor.
Todos los datos de materiales, refrigerante y componentes actuales son supuestos
académicos: no representan un producto comercial. Un dato `sourced` exige fuente
no vacía. El clima real tiene procedencia independiente en cada perfil local.

Para las convenciones geométricas de Fase 1, usar metros en las siguientes fórmulas:

```text
L,W,H: exteriores; w,h: ancho y alto interiores
t1,t2,td: espesores de puertas y divisor
L1,L2: largos interiores
V_cuerpo = L (W H - w h)
V_puerta1 = w h t1
V_puerta2 = w h t2
V_divisor = w h td
V_vacio = (L1 + L2) w h
V_cuerpo + V_puerta1 + V_puerta2 + V_divisor + V_vacio = L W H
```

Son volúmenes disjuntos. Las caras laterales de cuerpo incluyen sus esquinas;
las puertas y divisor se ajustan al ancho/alto interiores. El divisor usa material
del cuerpo y espesor explícito fijo, sin agregar un gen al proyecto.

La masa vacía es suma de `V × densidad` de las cuatro piezas más el componente
fijo. Este representa estructura y herrajes, sin aislamiento ni refrigerante y
sin agregar espesor geométrico. El costo es suma de `V × costo_m3` de las piezas,
costo fijo y `masa_refrigerante × costo_kg`. El costo no incluye mercancía.
La masa al salir suma masa vacía, refrigerante y solo los paquetes cargados.

El refrigerante de cada compartimento se distribuye en un bloque sobre todo el
piso, en origen local (0,0,0). Con densidad ρ en kg/m³:

```text
V_ref = masa_kg / ρ
altura_ref = V_ref / (L_compartimento × w)
E_ref_inicial = masa_kg × capacidad_J_kg
```

El mismo `masa_kg` gobierna espacio, costo, masa de salida y energía. Se valida que
la lámina deje geometría realizable y que respete el refrigerante disponible.
Sin refrigerante no hay bloque ni energía. La Fase 1 conserva sus dimensiones y
masa explícitas; la Fase 2 reemplaza esas dimensiones y la masa vacía antes de
llamar al evaluador original. No mezcla ambas estimaciones.

## Nodos y conductancias

Hay dos nodos uniformes de compartimento. El modelo admite dos modos de capacitancia:
- **Modelo fijo (`capacity_model: "fixed"`, predeterminado):** Cada compartimento tiene capacidad
  efectiva fija `C_comp = 8000 J/K`. Esta representa aire y parte de la inercia de paredes y
  estructura; conserva compatibilidad exacta con los informes y pruebas de Fase 2 y 3.
- **Modelo dinámico (`capacity_model: "dynamic"`):** La capacidad se calcula a partir del volumen
  interior real y de la inercia sensible de la capa interna de aislamiento:
  `C_comp,i = ρ_aire × c_p,aire × V_int,i + A_int,i × t_eff × ρ_cuerpo × c_p,aislante`
  con `ρ_aire = 1.25 kg/m³`, `c_p,aire = 1005 J/(kg K)`, `c_p,aislante = 1400 J/(kg K)`
  y `t_eff = min(0.015 m, t_cuerpo / 3)`. Escala la inercia térmica proporcionalmente
  al tamaño de cabina diseñado.

Cada paquete tiene su propio nodo, con su temperatura inicial de entrada y `C_p = masa_p × 2000 J/(kg K)`.

Se usan superficies exteriores para el intercambio con ambiente y una superficie
interior para el divisor. Los espesores se convierten de mm a m:

```text
A_lateral_total = 2 L (W + H)
A_lateral_i = fraccion_i × A_lateral_total
A_puerta = W H
G_exterior_i = k_cuerpo A_lateral_i / t_cuerpo + k_puerta_i A_puerta / t_puerta_i
G_divisor = k_cuerpo w h / td
A_p = 2 (l_p w_p + l_p h_p + w_p h_p)
G_p = h_p A_p; h_p = 3 W/(m² K)
```

Las áreas laterales incluyen piso, techo y ambos costados. Cada compartimento
tiene una puerta exterior independiente. Se aproxima la asignación lateral por
la proporción útil; se ignora el borde exterior del divisor. No se añaden resistencias
de películas, puentes térmicos ni radiación solar. Las conductancias resultan en W/K.

## Evolución y energía finita

Usando temperaturas al comienzo del paso para todos los intercambios, con
temperatura ambiente interpolada al punto medio temporal:

```text
Q_ext_i = G_exterior_i (T_amb - T_i) Δt
Q_div_1 = G_divisor (T_2 - T_1) Δt; Q_div_2 = -Q_div_1
Q_p = G_p (T_i - T_p) Δt
T_p_nueva = T_p + Q_p / C_p
T_i_libre = T_i + (Q_ext_i + Q_div_i - suma Q_p) / C_comp
E_extraida = min(E_ref_restante, max(0, C_comp (T_i_libre - T_ref)))
T_i_nueva = T_i_libre - E_extraida / C_comp
E_ref_restante_nueva = E_ref_restante - E_extraida
```

El PCM se aproxima como sumidero ideal de energía finita con referencia −18 °C.
No regenera capacidad al recibir frío ni calienta el nodo si está por debajo de
esa referencia. Agotado, no extrae más calor. La salida registra energía inicial,
consumida y remanente por compartimento en J, y el primer instante muestreado de
agotamiento. No se afirma modelar una curva real de cambio de fase del refrigerante.

Se usa Euler explícito con paso máximo de 60 s configurable entre 1 y 60 s. Para
estabilidad, se reduce además a `0.2 C / suma_G` para cada nodo de compartimento y
a `0.2 C_p / G_p` para cada paquete. También se recorta para coincidir con paradas
y fin de ronda. Se rechazan entradas que exijan pasos menores a un microsegundo,
más de 200000 pasos o más de 200000 muestras acumuladas entre las curvas de
paquetes y compartimentos de un diseño. Se informa el límite sin recortar las
curvas ni aceptar un diseño sin simular. El intercambio interno de energía es igual y opuesto;
el exterior, las aperturas y el refrigerante son los intercambios externos.

## Aperturas y entregas

En la hora prevista de cada parada se agrupan los paquetes cargados de ese destino
por compartimento. Se aplica una apertura por compartimento involucrado, aunque
salgan varios paquetes por esa puerta. Si ambos contienen entregas, hay dos
aperturas. Un pendiente por horario, masa o espacio no crea eventos.

La asignación previa prefiere C1 para la primera mitad de paradas y C2 para
las restantes, con alternativa al otro compartimento cuando no cabe; consulta
[la heurística de acomodo](Busqueda.md#acomodo-geométrico-y-compartimentos).
Esta regla no garantiza menos aperturas ni una mejora térmica. El refrigerante
se idealiza como rígido o apoyado en una bandeja portante: no se simula la
resistencia estructural ni el comportamiento durante el movimiento.

Para no alterar el reloj fijo de la ronda, la apertura es un pulso térmico en la
hora prevista, usando la duración indicada por la parada y `h_open = 8 W/(m² K)`:

```text
T_nueva = T_amb + (T_anterior - T_amb) exp(-h_open A duracion / C)
```

Se aplica al nodo de compartimento con área de puerta, y a todos los paquetes
todavía presentes en ese compartimento con su área propia. Este intercambio
directo es una aproximación de exposición durante la descarga, que puede tanto
calentar como enfriar. Luego se aplica la reserva disponible al nodo de
compartimento; se comprueban temperaturas y se retiran los pedidos entregados.
Los paquetes que permanecen conservan el efecto del pulso para los pasos siguientes.
No se integra un segundo intervalo de conducción durante la apertura ni se
añade tiempo al recorrido. Si la duración es cero, el pulso tiene efecto cero.

## Clima, validez y precisión

Se exige cubrir toda la ronda antes de simular, incluyendo horas posteriores a
la última entrega. Se consulta la hora inmediatamente anterior y posterior de
cada instante y se interpola linealmente; para una hora exacta basta esa muestra.
Los faltantes se enumeran como intervalos y nunca se extrapolan. Las rondas web convierten las horas locales de su zona IANA a UTC, incluidos los
desfases cuando hacen falta. Los archivos históricos heredados mantienen fechas
locales sin desfase en `America/Mexico_City`. En ambos casos se usa °C, se
respeta la localidad del perfil y un cambio de día usa fechas completas.

Cada paquete se comprueba en la salida, cada paso, cada apertura que lo afecte y
su entrega. Los límites son inclusivos. La primera violación se conserva aunque
el paquete posteriormente recupere el rango. En un paso lineal se estima el
instante de cruce del límite; la temperatura registrada en la desviación es la
del punto de detección, cuya hora también se incluye. En pulsos se usa la hora
de la parada. La precisión corresponde al paso de integración y a esta
aproximación, no a la resolución de una medición continua.

Las series de un paquete terminan al entregarse, incluso si su rango ya falló.
El contenedor se simula hasta el fin de ronda. La cobertura preliminar cuenta
carga compatible con horario y masa; la completitud térmica cuenta únicamente
paquetes que además conservaron ambos límites hasta la entrega. El denominador
siempre es la suma de prioridades de todos los pedidos. Un cargado fuera de
rango invalida la configuración entera para futuros finalistas; su completitud
se reporta como diagnóstico. Una ronda sin carga tampoco es finalista válido.

Quedan para trabajo posterior la calibración con sensores, fichas de materiales
y refrigerantes reales, humedad, radiación, resistencia de contacto, estratificación
y cambios de fase internos de los alimentos.

## Balance, margen y tamaño de la traza

El balance reporta energía de exterior, pulso de apertura, extracción de
refrigerante y residuos por paso/apertura y acumulados. El intercambio por
divisor y entre paquete y aire se suma con signos opuestos; no crea energía.
Esto comprueba consistencia del integrador bajo el modelo, no calibración física.

El margen de cada paquete es `min(mínima estimada − límite inferior,
límite superior − máxima estimada)`. Se evalúa cada paso aunque no se
guarde su fila. Los límites son inclusivos: un margen negativo falla,
cero pasa al paso configurado. Se señala como marginal cuando su valor
absoluto es ≤ 0,10 °C; es una **advertencia**, jamás una tolerancia para aceptar
violaciones. Para decidir en un caso marginal, contrasta con un paso más fino;
la demo no se apoya en el caso que invierte validez al refinar.

La búsqueda calcula temperaturas y extremos, pero no construye la serie. Los
finalistas se reevaluan con trazas fuera del presupuesto. Si se alcanza el
cupo de 200 000 puntos se omiten pasos ordinarios, no eventos, límites o
extremos, y se puede [regenerar cada punto](entrega-offline.md#ensayos-adicionales)
por streaming NDJSON. Si no se puede integrar, el intento queda no evaluado.
