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

### 1. Problema real

¿El problema que dicen resolver existe y le duele a quien dicen que le vendés, o es una excusa
para el producto que ya querían hacer desde antes?

**Evidencia:** la ficha del Lab canvas (cómo describen el problema), el pitch.

| 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- |
| No se entiende a quién le duele ni por qué | Un dolor genérico, sin decir a quién afecta en concreto | Un dolor plausible para el ICP declarado, sin evidencia propia que lo sostenga | Plausible y con alguna referencia (una encuesta, una interview) que lo respalda | El equipo trae datos o entrevistas propias del Lab que lo sostienen directamente |

### 2. ICP (perfil de cliente ideal)

¿Está definido con precisión observable — no "jóvenes de 18 a 35" — y con un tamaño de mercado
propio, no inventado?

**Evidencia:** Lab canvas, checkpoint cp1 ("ICP y beachhead").

| 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- |
| Genérico, no accionable ("jóvenes", "emprendedores") | Algo más específico, pero sin tamaño de mercado | Específico y con un tamaño estimado, sin decir de dónde sale el número | Específico, con tamaño estimado y su fuente | Específico, con beachhead, tamaño estimado y fuente, comparado explícitamente contra el número real que devolvió el simulador |

### 3. Precio y canales

¿Las decisiones de precio y de canal de venta están justificadas con datos propios del Lab
(CAC, LTV, conversión por canal), o son arbitrarias?

**Evidencia:** Mercado (tracción, unit economics), checkpoint cp3 (unit economics finales).

| 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- |
| Sin relación visible con ningún dato del Lab | Coherente con la intuición, pero sin ningún número que lo respalde | Coherente con los datos, aunque no lo explicitan | Cita algún dato del Lab al justificar precio o canal | Cada cambio de precio o de canal cita el lanzamiento, encuesta o caso que lo motivó |

### 4. Adaptabilidad

¿Pivotearon cuando la evidencia lo pedía, y perseveraron cuando la evidencia sostenía el rumbo?
Este es el criterio que depende más de la plataforma y menos del relato del pitch (ver BR-04 en
`requirements.md`): un pivot que no está en el log de decisiones, no cuenta como tal acá.

**Evidencia:** log de decisiones, resoluciones de casos, los 3 lanzamientos.

| 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- |
| Ningún cambio pese a señales claras del mercado, o cambios sin ningún fundamento visible | Algún cambio, pero sin conexión clara con un lanzamiento o caso | Al menos un cambio citando alguna evidencia | La mayoría de los cambios (o la decisión de no cambiar) citan el lanzamiento/caso que los motivó | Cada pivot — o cada "seguimos así" — cita explícitamente el lanzamiento o caso que lo motivó, a lo largo de toda la noche |

### 5. Pitch y ejecución

Claridad de la presentación, calidad de las respuestas en vivo. Es el único criterio que se juzga
casi enteramente en el momento, no desde la plataforma.

**Evidencia:** el pitch, las preguntas.

| 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- |
| Confuso, no responde las preguntas | Se entiende la idea, pero las respuestas son evasivas | Claro, responde con generalidades | Claro, la mayoría de las respuestas citan un dato propio | Claro, cada respuesta cita un dato propio del Lab |

### 6. Competencia y alternativas

¿Entienden contra qué compiten? El simulador lo deja afuera a propósito (no hay otros equipos
compitiendo por el mismo consumidor dentro del Lab), así que esto se juzga solo en el pitch.

**Evidencia:** solo el pitch y las preguntas.

| 1 | 2 | 3 | 4 | 5 |
| --- | --- | --- | --- | --- |
| No lo mencionan | Lo mencionan sin nombrar a nadie concreto | Nombran una alternativa, sin comparar | Comparan contra una alternativa concreta | Comparan contra varias alternativas y explican su diferencial con claridad |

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
