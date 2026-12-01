# GTM Lab: hoja de ruta del simulador

Dec 1, 2026 · @Bernardo Ortiz

> **Actualización 1/12:** el stack lo definen las ADRs en [`docs/adr/`](adr/), que mandan sobre este documento. Infra 100% en AWS (us-east-1), Claude vía Amazon Bedrock, una sola base Postgres (RDS) en lugar de Convex, y el agente coach como tercer frente ([spec 001](specs/001-gtm-lab-agent/requirements.md)). Son 6 equipos. Presupuesto total de AWS para el agente: USD 100.

Del 1 al 18 de diciembre: el motor validado es el camino crítico, y la plataforma se construye en paralelo sobre un esquema de datos fijado el primer día.

## Camino crítico

&#91;embedded content: dependencias principales · 3 frentes que se juntan en la prueba en seco\]

El mercado y la plataforma avanzan en paralelo, pero ninguno sirve sin el motor validado: si la validación del 10/12 falla, se recalibra antes de tocar cualquier otra cosa.

## Tareas y dependencias

Cada tarea tiene un criterio de terminado concreto, para que "casi listo" no cuente como listo.

| ID | Tarea | Depende de | Fechas | Listo cuando |
| --- | --- | --- | --- | --- |
| A1 | Repo y stack: Next.js (Amplify Hosting), Postgres en RDS, Claude vía Bedrock, todo en AWS (ADR-0002, ADR-0006) | — | 1–2/12 | Una página desplegada lee y escribe en la base |
| A2 | Esquema de datos: persona, ficha, lanzamiento, resultado | — | 1–2/12 | Tipos en TypeScript acordados por los dos; no cambian sin avisar |
| B1 | Lista cerrada de intereses (30 a 50) y verticales | — | 1–2/12 | Lista publicada con nombre y descripción de cada interés |
| B2 | Dimensionar cada interés: cuántas personas en Argentina y de qué edades | B1 | 3–5/12 | Cada interés con número, rango de edad y fuente, o marcado como estimación |
| B3 | Generar el mercado de 10.000 personas (Python, offline) | A2, B2 | 5–7/12 | JSON cargado en la base y distribuciones chequeadas contra INDEC |
| C1 | Árbol de afinidad: reglas y pesos, generado con IA y revisado | A2, B1 | 3–6/12 | Función pura: persona + ficha → puntaje de 0 a 100 + motivos |
| C2 | Canales: Instagram (CPC y % de alcance), influencers ficticios por interés, eventos universitarios, presupuesto | A2, B2 | 5–7/12 | Dado un presupuesto por canal, devuelve a qué personas llega |
| C3 | Compra desde 70 y una ronda de referidos con bonus | C1 | 6–7/12 | Tests de casos borde (69, 70, 89, 90) en verde |
| C4 | Hoja de tracción: métricas y motivos principales | C2, C3 | 8–9/12 | Un lanzamiento completo corre de punta a punta en un script |
| C5 | Validación con 10 a 15 ideas conocidas y calibración | B3, C4 | 10/12 | El ranking tiene sentido y la conversión cae en un rango creíble |
| D1 | Clasificador: salida estructurada, categorías cerradas, cache por hash | A2, B1 | 5–8/12 | 10 fichas de prueba salen iguales en dos corridas; prueba básica de inyección |
| E1 | Login por código de equipo y ficha con validación de obligatorios | A1, A2 | 3–7/12 | Un equipo de prueba carga y guarda su ficha |
| E2 | Flujo de lanzamiento: ficha → clasificación → canales → motor → resultado, con 3 lanzamientos y cierre | E1, D1, C4 | 9–12/12 | Un equipo hace 3 lanzamientos y el cuarto queda bloqueado |
| E3 | Vista de la hoja de tracción | C4, E2 | 11–13/12 | Se lee bien en el celular y se puede imprimir para el jurado |
| D2 | Encuestas simples: interés de la lista, muestra de 30, conteo | B3, E1 | 12–13/12 | Misma pregunta del mismo equipo, misma respuesta |
| E4 | Panel de organizadores: equipos, lanzamientos y log de clasificaciones | E2 | 13–14/12 | Un organizador ve el estado de todos sin preguntar |
| E5 | Plan B: el motor por línea de comandos, con fichas de un formulario | C4 | 13/12 | Corre en una notebook sin la plataforma |
| F1 | Prueba en seco con el equipo de Tech Trek, con tiempos reales | Todo lo anterior | 15–16/12 | Lista de bugs priorizada |
| F2 | Arreglos, sin funciones nuevas | F1 | 17/12 | Plataforma congelada la noche del 17 |

## Puntos de control

Cinco fechas donde se decide si seguir, recortar o pasar al plan B. Conviene decidir hoy qué se recorta en cada caso, para no discutirlo bajo presión.

| Fecha | Control | Si no se cumple |
| --- | --- | --- |
| 2/12 | Esquema de datos y lista de intereses cerrados | Se frena todo hasta tenerlos: sin esto no se puede trabajar en paralelo |
| 7/12 | Mercado generado y motor corriendo en un script | Recortar a unos 20 intereses y reemplazar los influencers individuales por un canal de nicho con alcance y costo fijos |
| 10/12 | Validación con ideas conocidas aprobada | Un día más para recalibrar; si no alcanza, el árbol pasa a reglas escritas a mano |
| 14/12 | Funciones congeladas | Lo que no esté terminado pasa a extras o se cae |
| 16/12 | Prueba en seco | Si la plataforma no aguanta, el evento corre con el plan B (E5) y fichas por formulario |

## Extras si sobra tiempo

Solo después del control del 10/12, en este orden y sin pasar del 14/12.

| Orden | Extra | Depende de |
| --- | --- | --- |
| 1 | Puntaje de PMF y LTV/CAC en la hoja de tracción | C4 |
| 2 | Historias de ICPs ("Mariela, 32, hace pilates…") con Haiku | C4 |
| 3 | Segundo modelo que revise las fichas buscando inyecciones | D1 |
| 4 | Pregunta de seguimiento cuando la descripción no alcanza para clasificar | D1, E1 |
| 5 | Avisos de coherencia (ej. ICP de estudiantes sin canal universitario) | E1 |
| 6 | Nube de puntos con referidos (regl-scatterplot) | E3 |

## Reparto y supuestos

Los tres frentes del diagrama se pueden repartir entre dos personas, siempre que el esquema de datos quede fijo el 2/12.

- **Frente 1, mercado y motor (camino crítico):** para quien tenga más disponibilidad estas dos semanas. Es la parte que no se puede atrasar.
- **Frente 2, plataforma:** es lo más delegable. Si Tommy está con exámenes, conviene sumar a alguien más del equipo para la ficha y las vistas.
- **Supuestos de esta hoja de ruta:**
  - Stack: Next.js en Amplify Hosting, Postgres en RDS, servicio Python (motor + agente) en ECS Fargate y Claude vía Amazon Bedrock, todo en AWS us-east-1 (ADR-0002, ADR-0006).
  - Frente 3, agente coach: Uriel, en paralelo, listo para la prueba en seco del 15–16/12 (spec 001).
  - Intereses como lista cerrada dimensionada antes del evento, sin búsqueda web en vivo.
  - Evento el 18/12 a la noche; si la fecha cambia, se corre todo el calendario.
