# Rúbrica del jurado — Tech Trek Picanthon

Aprobada 2026-12-11. Contenido canónico de la rúbrica: cualquier cambio acá se refleja en
[`requirements.md`](requirements.md) §4 (FR-02), no al revés.

## Cómo usarla

1. **Antes del pitch**, mirá la línea de tiempo del equipo en la plataforma: sus decisiones, los
   casos que resolvieron, los 3 lanzamientos y su tracción. La mayoría de los criterios se juzgan
   principalmente con esto — el pitch es para profundizar y preguntar, no para descubrir información
   que ya debería estar en la plataforma (si un equipo solo lo cuenta en el pitch y no está en su
   historial, eso en sí mismo es una señal para "Adaptabilidad").
2. Completá un puntaje de **1 a 5** por criterio, por equipo, usando las anclas de abajo como
   referencia (no hace falta que el equipo calce exacto con una ancla; es para evitar que "me
   pareció bueno" sea el único criterio).
3. Los seis criterios pesan **igual** por default. Si como jurado creen que "Adaptabilidad" debería
   pesar más por ser lo único que este formato mide y una hackathon clásica no — díganlo antes del
   pitch, es un cambio de una línea en la planilla, no algo que se decide a mitad de la premiación.
4. **Empate** (dentro de 2 puntos de diferencia): se vuelve a discutir puntualmente "Adaptabilidad",
   el criterio que el simulador — y no el pitch — está construido para mostrar.

## Los seis criterios

El jurado decide; la evaluación de la IA es solo una ayuda (ADR-0004). En todos los criterios se premia el trabajo humano del equipo: cómo razonó, validó y decidió. No se premia lo bien que le salió a la IA o a la tracción simulada: un equipo con mala tracción y buenas decisiones puede sacar más que uno con buena tracción sin razonamiento.

### 1. Problema real

¿El dolor que dicen resolver existe de verdad, y lo comprobaron ellos hablando con gente o mirando datos?

**Evidencia en la app:** ficha del Lab canvas y sus versiones, encuestas, entrevistas y hipótesis citadas en el log de decisiones.

| Puntaje | Cómo se ve |
| --- | --- |
| 1 | No se entiende a quién le duele ni por qué. Ej.: "ayudamos a las personas a organizarse mejor". |
| 2 | Un dolor genérico y supuesto, sin decir a quién afecta ni qué hicieron para chequearlo. Ej.: "a los chicos les cuesta ahorrar". |
| 3 | Un dolor plausible para el ICP declarado, pero se apoya en que "es obvio", no en algo que el equipo haya validado. |
| 4 | Validaron el dolor con algo propio (una encuesta o una entrevista) y lo dicen, aunque la muestra sea chica. Ej.: "6 de 8 entrevistados nos dijeron que pierden turnos por no tener recordatorio". |
| 5 | Validaron, vieron algo que los contradijo o los sorprendió y ajustaron la definición del problema en consecuencia, con el cambio registrado en el log. Ej.: "pensábamos que era el precio; en las entrevistas apareció que era la desconfianza, y reescribimos el problema". |

### 2. ICP (perfil de cliente ideal)

¿Eligieron a quién venderle con criterios observables y justificaron el tamaño de ese mercado con algo propio?

**Evidencia en la app:** Lab canvas, encuestas y checkpoint cp1 ("ICP y beachhead") con su justificación.

| Puntaje | Cómo se ve |
| --- | --- |
| 1 | Genérico, no accionable. Ej.: "jóvenes", "emprendedores". |
| 2 | Algo más específico, pero sin tamaño de mercado ni razón para haberlo elegido. Ej.: "estudiantes universitarios de Buenos Aires". |
| 3 | Específico y con un tamaño estimado, pero no dicen de dónde sale el número ni por qué empezaron por ese segmento. |
| 4 | Específico, con tamaño y fuente, y explican por qué ese segmento primero (beachhead) frente a otro que descartaron. |
| 5 | Todo lo anterior, y contrastaron el ICP contra lo que devolvió el simulador y las encuestas: si el mercado les mostró que se equivocaron, lo dicen y lo corrigen. El valor está en el razonamiento, no en que el número sea alto. |

### 3. Precio y canales

¿Eligieron precio y canal por lo que les mostraron sus propios números, o los pusieron a dedo?

**Evidencia en la app:** los lanzamientos (conversión, compradores, CAC), el ledger de caja y las versiones de la ficha (precio y canal declarados). Cuando el cambio está en el log de decisiones, ahí está el porqué.

| Puntaje | Cómo se ve |
| --- | --- |
| 1 | Sin relación visible con ningún dato del Lab. Ej.: "pusimos $5.000 porque nos pareció". |
| 2 | Coherente con la intuición, pero sin ningún número que lo respalde. |
| 3 | Coherente con los datos, aunque no explican qué dato miraron ni qué alternativa descartaron. |
| 4 | Citan un dato propio al justificar (CAC por canal, conversión del lanzamiento) y mencionan qué otra opción evaluaron. |
| 5 | Cada cambio de precio o canal cita el lanzamiento, encuesta o caso que lo motivó, y entienden por qué el resultado fue el que fue (incluso cuando salió mal). Un buen resultado sin ese razonamiento no suma. |

### 4. Adaptabilidad

¿Cambiaron de rumbo cuando la evidencia lo pedía y se quedaron cuando la evidencia los sostenía, y lo dejaron escrito?

**Evidencia en la app:** log de decisiones (pivots y "seguimos así"), resoluciones de casos y los 3 lanzamientos. Un pivot que no está en el log no cuenta.

| Puntaje | Cómo se ve |
| --- | --- |
| 1 | Ningún cambio pese a señales claras del mercado, o cambios sin fundamento visible. Ej.: conversión de 0,5 % en los tres lanzamientos y mismo plan. |
| 2 | Algún cambio, pero sin conexión clara con un lanzamiento o caso. |
| 3 | Al menos un cambio que cita evidencia concreta. Ej.: "bajamos el precio porque el lanzamiento 1 convirtió poco". |
| 4 | La mayoría de los cambios (o la decisión de no cambiar) citan el lanzamiento o caso que los motivó, y dicen qué esperaban que pasara. |
| 5 | Cada pivot, y cada "seguimos así", cita su evidencia y su hipótesis, y en el lanzamiento siguiente chequean si funcionó. Un equipo con tracción baja que decidió bien puede sacar 5; uno con tracción alta por suerte, no. |

### 5. Pitch y ejecución

¿Presentan con claridad y responden en vivo con lo que hicieron, no con lo que suena bien?

**Evidencia en la app:** el pitch y las preguntas del jurado. Se juzga en el momento; ninguna fuente de la plataforma lo reemplaza.

| Puntaje | Cómo se ve |
| --- | --- |
| 1 | Confuso, no responde las preguntas. |
| 2 | Se entiende la idea, pero las respuestas son evasivas. Ej.: "eso lo vamos a ver más adelante". |
| 3 | Claro, responde con generalidades. |
| 4 | Claro, la mayoría de las respuestas citan un dato o una decisión propia, y reconocen lo que no saben. |
| 5 | Claro, cada respuesta cita un dato o una decisión propia y cada integrante puede defenderlas. Si la respuesta es una frase de la IA repetida sin entenderla, no pasa de 3. |

### 6. Competencia y alternativas

¿Entienden contra qué compite su producto y por qué un cliente los elegiría a ellos?

**Evidencia en la app:** solo el pitch y las preguntas. El simulador deja afuera la competencia a propósito.

| Puntaje | Cómo se ve |
| --- | --- |
| 1 | No lo mencionan. |
| 2 | Lo mencionan sin nombrar a nadie concreto. Ej.: "hay muchas apps parecidas". |
| 3 | Nombran una alternativa, sin comparar. |
| 4 | Comparan contra una alternativa concreta, con algo que verificaron ellos (la usaron, hablaron con sus clientes). |
| 5 | Comparan contra varias alternativas, incluida la de "no hacer nada", y explican su diferencial con evidencia propia. Una lista de competidores copiada de la IA, sin haberlos mirado, vale 3 como mucho. |

## Planilla de puntaje (por equipo)

| Criterio | Puntaje (1-5) | Notas |
| --- | --- | --- |
| Problema real | | |
| ICP | | |
| Precio y canales | | |
| Adaptabilidad | | |
| Pitch y ejecución | | |
| Competencia y alternativas | | |
| **Total** | **/30** | |

## Decidido (2026-12-11)

- Los seis criterios pesan igual (`requirements.md` OQ-01). El peso vive en la configuración, así
  que el jurado lo puede cambiar antes del pitch.
- Cada jurado puntúa los 10 equipos (OQ-05). El total de un equipo es el promedio de los jurados
  que completaron su planilla, así que si el jurado decide repartirse esa noche, funciona igual.
- La planilla se completa en la plataforma (`/jurado`); esta tabla queda como respaldo en papel.
