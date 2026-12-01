# GTM Lab: benchmark y ajustes al simulador

Nov 26, 2026 · @Bernardo Ortiz

El simulador cubre bien lo central de un go-to-market real: ICP, canales con costo, CAC, boca a boca e iteración. Los huecos más grandes son tres: el embudo de conversión, el sesgo optimista de las respuestas generadas con IA y la calibración de los canales de nicho.

## Cómo planifica el GTM una startup real

Los marcos más usados coinciden en elegir un mercado inicial chico, dimensionarlo, hablar con clientes, probar varios canales baratos y enfocarse en el que funciona. El simulador ya recorre casi todo ese camino.

| Qué hace una startup | Marco de referencia | ¿Lo cubre el simulador? | Ajuste sugerido |
| --- | --- | --- | --- |
| Elige un mercado inicial (beachhead) entre 6 a 12 opciones y calcula su tamaño | Disciplined Entrepreneurship (Bill Aulet, MIT) | Sí: ICP, rasgos de nicho y encuestas para dimensionar | Pedir en la ficha el beachhead y el tamaño de mercado que estiman; el jurado lo compara con el número real del simulador |
| Habla con clientes preguntando por lo que hicieron, no por lo que harían | The Mom Test (Rob Fitzpatrick) | En parte: encuestas al mercado simulado | Que las preguntas hipotéticas ("¿lo comprarías?") devuelvan respuestas infladas y las de comportamiento pasado devuelvan datos fieles |
| Prueba varios canales baratos en paralelo y se enfoca en el mejor | Bullseye, del libro Traction (19 canales) | Sí: 3 lanzamientos con distintos canales | Mostrar resultados por canal en la hoja de tracción, para que puedan decidir dónde enfocarse |
| Mide si encontró product-market fit | Encuesta de Sean Ellis (umbral del 40%) | No | Sumar el puntaje de PMF a la hoja de tracción, calculado desde la afinidad de los clientes |
| Compara costo de adquisición contra valor del cliente | Unit economics: CAC vs LTV | En parte: CAC sí, LTV no | Mostrar LTV (precio × 12, sin churn) y la relación LTV/CAC |
| Sabe que no todos adoptan igual de rápido | Difusión de innovaciones (Everett Rogers) | En parte: actitud ante la innovación | Asignar a cada persona un tipo de adoptante en las proporciones de Rogers |
| Analiza competencia y alternativas | Todos | No, a propósito | Queda para el jurado: que la rúbrica lo pida explícitamente en el pitch |

## Riesgos de simular consumidores con IA

La evidencia confirma la decisión de que la afinidad sea determinística: cuando un LLM responde como consumidor, tiende a ser demasiado optimista y a variar poco entre personas.

- **Disposición a pagar poco confiable:** un estudio de Harvard Business School y Microsoft encontró que las estimaciones de disposición a pagar que sacan los LLMs a veces se parecen a las humanas, pero muchas veces son inexactas y hasta tienen el signo equivocado. Lo recomiendan como complemento de estudios con personas, no como reemplazo.
- **Sesgo positivo y poca variación:** una comparación con respondentes reales mostró que los datos sintéticos sobreestiman las actitudes positivas y varían bastante menos entre personas. Otro estudio encontró que los LLMs dan puntajes numéricos demasiado concentrados y sesgados cuando se les pide calificar en escala.
- **Las personas armadas solo con demografía sesgan más:** Stanford simuló a 1.052 personas reales a partir de entrevistas de dos horas y logró replicar sus respuestas con 85% de la precisión que tienen las mismas personas respondiendo dos semanas después. Esas personas basadas en entrevistas mostraron menos sesgo que las armadas solo con datos demográficos, que es lo que vamos a tener nosotros.

**Qué cambia para el Lab:**

- El motor de afinidad ya está bien planteado como árbol determinístico; no conviene que un LLM decida quién compra.
- El riesgo que queda está en las encuestas: si un LLM genera las respuestas, van a salir infladas. Mejor que las respuestas salgan de los atributos determinísticos de cada persona y que la IA solo las redacte.
- Ese sesgo puede volverse una lección: igual que en la vida real (The Mom Test), preguntar "¿lo comprarías?" da respuestas optimistas, y preguntar por lo que la persona ya hace da datos más fieles.

## Calibración con datos reales

El ajuste más importante es el embudo: en la vida real, de cada 100 personas que ven un anuncio, hacen clic una o dos, y de esas compra cerca del 1,6%. Si el simulador trata cada clic como un contacto y deja que la afinidad decida, la conversión puede salir muy por encima de la real.

| Dato | Valor de referencia | Uso en el simulador |
| --- | --- | --- |
| CPC de Meta, campañas de tráfico (global) | \~USD 0,70 a 0,78 | Referencia para el costo por clic |
| CPC de Meta en Argentina | Muy volátil: entre USD 0,15 y 0,90 según la fuente; una mediana pasó de USD 0,09 (jul-2025) a 0,63 (jul-2026) | Fijar el CPC en USD, no en pesos |
| CTR de Meta (clics sobre impresiones) | \~1,5% a 2,2% | Definir cuántas personas "ven" el anuncio por cada clic |
| Conversión después del clic | \~1,6% | Calibrar los umbrales para que un producto promedio convierta en ese orden |
| Precio de influencers | USD 10 a 20 por publicación cada 1.000 seguidores | Costo de cada influencer según sus seguidores |
| Engagement en Instagram por tamaño | Nano (1k a 10k): \~1,8%; micro (10k a 50k): \~0,5%, según HypeAuditor 2026 | El alcance real de una collab es una fracción de los seguidores |
| Tipos de adoptante (Rogers) | Innovadores 2,5%, adoptantes tempranos 13,5%, mayoría temprana 34%, mayoría tardía 34%, rezagados 16% | Proporciones fijas en el mercado base |
| Product-market fit (Sean Ellis) | 40% o más "muy decepcionados" = PMF; menos de 25% = no hay PMF | Métrica de la hoja de tracción |

**Ajustes concretos:**

- **Embudo en dos pasos:** primero el canal decide a quién le llega (impresiones y clics); después la afinidad decide quién compra. Calibrar umbrales para que la conversión típica quede en pocos puntos porcentuales y que la diferencia la haga el buen targeting.
- **Influencers:** el supuesto de "una collab llega al 80% de la comunidad" parece optimista frente a estas tasas. Mejor: costo = seguidores ÷ 1.000 × USD 10 a 20, y alcance = seguidores × una tasa de alcance a calibrar.
- **Moneda:** presupuestos y costos en USD, para que la inflación no los distorsione.
- **Innovación y adopción:** un producto muy innovador convence primero al 16% de innovadores y adoptantes tempranos; para llegar al resto necesita referidos o un precio bajo.

## Repos y productos para inspirar el prototipo

No encontré un simulador abierto de go-to-market para competencias, pero hay piezas reutilizables y un juego comercial muy parecido a la idea (Markstrat).

| Referencia | Qué es | Qué tomar |
| --- | --- | --- |
| [Mesa](https://github.com/mesa/mesa) | Librería de Python para modelos basados en agentes, con visualización en el navegador | Base del motor determinístico: agentes, pasos de simulación y recolección de datos |
| [TinyTroupe](https://github.com/microsoft/tinytroupe) (Microsoft) | Librería para simular personas con LLMs, con ejemplos de investigación de mercado | Generador de personas, cache de llamadas al LLM (ayuda al determinismo) y la mecánica de entrevistas y encuestas |
| [OASIS](https://github.com/camel-ai/oasis) (CAMEL-AI) | Simulador de redes sociales con hasta un millón de agentes y algoritmos de recomendación | Ideas para modelar cómo un anuncio llega a las personas; es más de lo que necesita el prototipo |
| [Bass en agentes](https://arxiv.org/abs/2402.15528) | Implementación del modelo de difusión de Bass con networkX y NetLogo | La fórmula clásica de publicidad + boca a boca, para calibrar los referidos |
| [Markstrat](https://web.stratxsimulations.com/simulation/strategic-marketing-simulation) (StratX) | Juego de estrategia de marketing usado en MBAs: equipos compiten por períodos | Su menú de estudios de mercado pagos (como nuestra consultora), los reportes por período y la segmentación por atributos |
| [Founder playbook](https://github.com/getagentseal/founder-playbook) | Skills para agentes con marcos como Bullseye y The Mom Test | Prompts para los mentores o para revisar la estrategia de cada equipo |
| Simile, Aaru, Synthetic Users | Empresas que venden consumidores sintéticos para investigación de mercado | Confirman que hay mercado para la idea; Simile cerró una ronda a una valuación de USD 2.000 millones |

**Arquitectura sugerida para el prototipo:** Mesa (o Python puro) para el mercado y el motor determinístico, un LLM con cache solo para clasificar fichas, dimensionar nichos y redactar respuestas de encuestas, y la plataforma en vivo arriba de eso.

## Preguntas para el equipo

Lo que conviene decidir antes de construir, ordenado por impacto.

- [ ] **Conversión:** ¿qué porcentaje de las personas alcanzadas debería comprar un producto promedio? Si no lo fijamos, el simulador puede dar tracciones irreales y todos los equipos van a parecer exitosos.
- [ ] **Embudo:** ¿el canal entrega impresiones y clics por separado, o cada clic ya cuenta como contacto?
- [ ] **Encuestas honestas o infladas:** ¿queremos que las preguntas hipotéticas den respuestas optimistas, para enseñar la lección de The Mom Test?
- [ ] **Precio vs. ingreso:** ¿la afinidad baja si el precio es alto para el nivel socioeconómico de la persona? Hoy no queda explícito.
- [ ] **Tipo de adoptante:** ¿sumamos las proporciones de Rogers al mercado base?
- [ ] **PMF y LTV/CAC:** ¿los sumamos a la hoja de tracción?
- [ ] **Resultados por canal:** ¿la hoja de tracción muestra el rendimiento de cada canal por separado?
- [ ] **Influencers:** ¿calibramos el alcance con tasas reales en vez del 80%?
- [ ] **Moneda:** ¿todos los costos en USD?
- [ ] **Beachhead y tamaño estimado:** ¿pedimos en la ficha el mercado inicial y cuánto estiman que mide, para que el jurado lo compare con el número real?

## Revisión crítica: formato y tiempos

El mayor riesgo de formato es que no entre todo en 12 horas de noche: 3 lanzamientos, encuestas, sub-entregas y un pitch ante el jurado a las 6 de la mañana. Hace falta un run of show cerrado antes del evento.

**Run of show propuesto** (6 equipos de 3, unas 18 personas; actualizado 1/12):

| Horario | Bloque |
| --- | --- |
| 20:00 | Apertura: consigna, reglas, demo del Lab |
| 20:30 | Ideación y primera ficha; encuestas abiertas |
| 22:30 | Cierre del lanzamiento 1 |
| 23:00 | Cena y ronda de mentores sobre los resultados |
| 01:30 | Cierre del lanzamiento 2 |
| 02:00 | Pivot, sub-entregas y descanso opcional |
| 04:30 | Cierre del lanzamiento 3 y del Lab |
| 04:30 | Armado del pitch |
| 06:00 | Pitches: 6 equipos × (4 min + 3 min de preguntas) ≈ 45 min |
| 07:30 | Deliberación del jurado |
| 07:45 | Premiación y cierre a las 8:00 |

**Preguntas:**

- **¿Lanzamientos a demanda o con horario de cierre?** A demanda, un equipo puede gastar los 3 en las primeras dos horas y quedarse sin nada que aprender. Con cierres fijos, todos reciben feedback al mismo tiempo, los mentores saben cuándo intervenir y la plataforma tiene picos previsibles. Sugerencia: lanzar cuando quieran, pero cada lanzamiento tiene un horario límite.
- **¿Ideatón o MVP?** El index dice "foco en idear, no en construir", pero el concepto pide MVP o demo. Hay que decidir qué espera el jurado, porque cambia en qué gastan la noche.
- **¿El jurado llega fresco a las 6?** Picante, Talo y dos sponsors tienen que comprometerse a estar a esa hora. Si llegan tarde, se corre toda la mañana.
- **Descanso y comida:** la guía de Hack Day recomienda un espacio oscuro y tranquilo para dormir, y una comida de verdad si el evento pasa de las 18. Con pitch a las 6, la calidad de las presentaciones depende de esto.
- **Mentores:** con 6 equipos, ¿cuántos mentores despiertos hay entre las 2 y las 5, que es cuando más se necesitan para decidir pivots?

## Revisión crítica: jurado y cómo se gana

La decisión de que el jurado tenga la última palabra es buena, pero contradice lo que se le escribió a Picante y Talo el 10/11 (que se cruzaban los puntajes del simulador y del jurado). Hay que avisarles.

**Rúbrica sugerida**, adaptada de Startup Weekend, que juzga validación con clientes, ejecución y diseño, y modelo de negocio:

| Criterio | Qué mira el jurado | De dónde sale la evidencia |
| --- | --- | --- |
| Validación y aprendizaje | Si validaron, salieron al mercado y pivotearon con fundamento | Hoja de tracción, encuestas, sub-entregas, explicación de pivots |
| Modelo de negocio | Problema, ICP, precio, canales, unit economics | Ficha final, LTV/CAC |
| Tracción | Clientes, recomendaciones, PMF | Hoja de tracción |
| Pitch y ejecución | Claridad, demo o landing, respuestas a preguntas | Pitch |
| Lo que el simulador deja afuera | Competencia y alternativas | Pitch |

**Preguntas:**

- **¿Cuánto pesa cada criterio?** Si la tracción pesa demasiado, los equipos van a optimizar el simulador y no el negocio. Si pesa poco, el Lab parece decorativo.
- **¿El jurado ve la hoja de tracción antes del pitch?** Si la recibe impresa o en la plataforma, puede preguntar mejor y no depende de lo que el equipo elige mostrar.
- **¿Cómo se desempatan premios?** Con 3 puestos y 5 jurados, conviene definir de antemano el método (promedio, ranking, debate).
- **Conflicto de interés:** los dos lugares para sponsors pueden tener interés en un vertical (ej. una fintech juzgando fintechs). ¿Se pide que declaren conflicto y se abstengan?

## Revisión crítica: integridad del simulador

Los participantes son estudiantes de tecnología a los que se les pide escribir texto libre para un LLM: alguien va a intentar manipularlo. Y el determinismo que exige el diseño no sale gratis de la IA.

- **Prompt injection:** un estudio de Wharton encontró que los modelos de frontera resisten bastante bien las inyecciones simples al calificar, pero los detalles importan, y casi nunca avisan cuando detectan una. Otra revisión muestra que frases cortas y universales agregadas al texto pueden inflar los puntajes de forma confiable. Defensas: categorías cerradas y salida estructurada, un segundo modelo que solo revise la ficha buscando instrucciones, registrar las fichas para el coordinador y una regla explícita de descalificación.
- **Temperatura 0 no es determinismo:** un experimento mandó el mismo prompt 1.000 veces con temperatura 0 y obtuvo 80 respuestas distintas. La única forma de garantizar "misma ficha, mismo resultado" es guardar cada respuesta del LLM por hash de la entrada y reutilizarla, tanto para la clasificación como para las búsquedas de nichos.
- **Validar el simulador antes del evento:** cargar 10 a 15 ideas conocidas, algunas que funcionaron en Argentina y otras que fracasaron, y ver si el ranking del simulador tiene sentido. Si una idea mala sale primera, hay que recalibrar antes de que lo descubra un equipo a las 3 de la mañana.
- **Prueba en seco:** una corrida completa con el equipo de Tech Trek una semana antes, con tiempos reales, para detectar cuellos de botella de la plataforma y del flujo.
- **Cuántas entrevistas por lanzamiento:** una referencia académica es que 20 a 30 entrevistas uno a uno revelan entre 90% y 95% de las necesidades de clientes en una categoría. Un tope de unas 30 encuestas por lanzamiento enseña ese número y evita que recorran el mercado entero.
- **Rasgos compartidos entre equipos:** si un equipo dispara la búsqueda de "pilates" y otro la reutiliza, el segundo no gana información (no ve el tamaño), pero conviene confirmar que la interfaz no revele qué nichos ya existen.

## Revisión crítica: construcción y riesgos

Quedan 22 días hasta el 18/12, el motor lo construyen dos personas y una tiene exámenes. El alcance actual no entra completo: hay que decidir hoy qué es imprescindible.

| Prioridad | Qué entra | Si no llega |
| --- | --- | --- |
| Imprescindible | Ficha y clasificador, mercado base, árbol de afinidad, ads e influencers, referidos, hoja de tracción | No hay evento |
| Importante | Encuestas, rasgos de nicho bajo demanda, validación en la carga | Los nichos se cargan a mano antes del evento con los más probables |
| Deseable | Dashboard con nube de puntos, ICPs como historias, panel en vivo para organizadores | Hoja de tracción en tabla; organizadores siguen el progreso por planilla |
| Después | Consultora paga, carga de sub-entregas en la plataforma | Sub-entregas por link en un formulario |

**Preguntas:**

- **¿Cuál es el plan B si la plataforma falla a las 2 de la mañana?** Tener el motor corriendo también como script que los organizadores puedan ejecutar a mano con las fichas de un formulario.
- **Influencers ficticios:** si el Lab muestra "influencers concretos", tienen que ser inventados (nombre, nicho, seguidores, costo). Usar cuentas reales trae problemas de imagen y de datos personales.
- **Una sola moneda:** los costos de canales en USD y los precios de los productos en pesos generan confusión. Mejor todo en una moneda, con el tipo de cambio fijo y escrito en las reglas.
- **Solo B2C:** muchas ideas de estudiantes son B2B. Tiene que estar en la convocatoria y en la consigna, para que nadie llegue con una idea que el simulador no puede evaluar.
- **Juegos parecidos para copiar mecánicas:** Stukent Mimic Entrepreneurship arranca con una ronda en la que se compra investigación de mercado, igual que la consultora; SimVenture simula los primeros 3 años de una empresa. Vale la pena ver sus demos antes de diseñar la interfaz.

## Fuentes

- [Using LLMs for Market Research (Brand, Israeli, Ngwe)](https://papers.ssrn.com/abstract=4395751)
- [Kaiser et al.: límites de los respondentes sintéticos (NIM)](https://www.nim.org/fileadmin/PUBLIC/12_NIM_MIR_Issues/MIR_KI_in_der_Mafo/MIR_AI_Market_Research/Kaiser_ea_AI_MR_Vol_18_No_1_ENG.pdf)
- [LLMs Reproduce Human Purchase Intent (Maier et al.)](https://arxiv.org/html/2510.08338v1)
- [Simulating Human Behavior with AI Agents (Stanford HAI)](https://hai.stanford.edu/policy/simulating-human-behavior-with-ai-agents)
- [Generative Agent Simulations of 1,000 People (arXiv)](https://arxiv.org/abs/2411.10109v1)
- [TinyTroupe (GitHub)](https://github.com/microsoft/tinytroupe) y [paper](https://arxiv.org/html/2507.09788v1)
- [OASIS (GitHub)](https://github.com/camel-ai/oasis)
- [Mesa (GitHub)](https://github.com/mesa/mesa)
- [The Bass diffusion model: agent-based implementation (arXiv)](https://arxiv.org/html/2402.15528v1)
- [Markstrat (StratX)](https://web.stratxsimulations.com/simulation/strategic-marketing-simulation) y [Markstrat (Wikipedia)](https://en.wikipedia.com/wiki/Markstrat)
- [Founder playbook: skill de Traction](https://raw.githubusercontent.com/getagentseal/founder-playbook/main/traction/SKILL.md)
- [Bullseye framework (Brian Balfour)](https://brianbalfour.com/essays/traction-the-bullseye-framework)
- [Disciplined Entrepreneurship: tabla de contenidos (O'Reilly)](https://www.oreilly.com/library/view/disciplined-entrepreneurship-24/9781118692288/04_contents.html)
- [Disciplined Entrepreneurship Workbook, paso 4 (O'Reilly)](https://www.oreilly.com/library/view/disciplined-entrepreneurship-workbook/9781119365792/c04.xhtml)
- [The Mom Test (resumen de Sachin Rekhi)](https://www.sachinrekhi.com/the-mom-test-rob-fitzpatrick)
- [Encuesta de PMF de Sean Ellis (First Round Review)](https://review.firstround.com/how-to-measure-product-market-fit/)
- [Preguntas de PMF y rangos (Formbricks)](https://formbricks.com/blog/product-market-fit-survey-questions)
- [Difusión de innovaciones (Lumen Learning)](https://courses.lumenlearning.com/suny-hccc-marketing/chapter/reading-diffusion-of-innovation/)
- [Meta ads benchmarks 2026 (ContentStudio)](https://contentstudio.io/blog/meta-ads-benchmarks)
- [Costo de anuncios de Facebook 2026 (Influee)](https://influee.co/ar/blog/how-much-do-facebook-ads-cost)
- [Costo de publicidad en Meta en Latinoamérica (NovoAds)](https://novoads.ai/es/blog/cuanto-cuesta-publicidad-en-meta)
- [CPC de Facebook Ads en Argentina (Superads)](https://www.superads.ai/facebook-ads-costs/cpc-cost-per-click/argentina/brand-awareness)
- [Precios de micro-influencers (Sprout Social)](https://sproutsocial.com/insights/microinfluencer-marketing/)
- [Engagement por tamaño de creador (eMarketer)](https://www.emarketer.com/content/smaller-creators-deliver-efficiency-roi-pressure-mounts)
- [Simile y consumidores sintéticos (ZURB Radar)](https://radar.zurb.com/article/simile-is-worth-2b-for-pretend-users-heres-what-you-should-trust-to-them)

* [Criterios de jurado de Startup Weekend (USC y Techstars)](https://research.usc.edu/?p=6572)
* [Prompt injection al calificar (Wharton Generative AI Labs)](https://gail.wharton.upenn.edu/research-and-insights/hidden-prompt-injections/)
* [Seguridad en LLM-as-a-Judge (arXiv)](https://arxiv.org/pdf/2603.29403)
* [Por qué temperatura 0 no es determinista](https://tr.linkedin.com/in/duran-utku-gebes)
* [Non-Determinism of "Deterministic" LLM Settings (arXiv)](https://arxiv.org/html/2408.04667v5)
* [Customer development y cantidad de entrevistas (BuildBetter)](https://blog.buildbetter.ai/steve-blank-customer-development-four-steps/)
* [Hack Day Manifesto: comida y descanso](https://github.com/hackdaymanifesto/site/blob/f37f5f46675d9d22dfa175b0fbfe5b761ef779a6/index.markdown)
* [Stukent Mimic Entrepreneurship](https://www.stukent.com/higher-ed/mimic-entrepreneurship-simulation)
* [SimVenture (ABSEL)](https://absel-ojs-ttu.tdl.org/absel/article/view/100)
