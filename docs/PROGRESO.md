# Progreso del proyecto

Cómo ha ido creciendo el agente, versión a versión, con capturas **reales**: las respuestas salen
de las trazas que guarda el propio agente (`traces/*.jsonl`) y los gráficos los generan sus
herramientas. Cada versión es una etiqueta de git (`git checkout v0.1` para verla tal cual).

| Versión | Qué añade | Pregunta estrella | Resultado |
|---|---|---|---|
| [v0.1](#v01--la-primera-pregunta-de-punta-a-punta) | Datos en DuckDB, SQL de solo lectura, agente local | Top 5 xG por 90 | Correcto al tercer intento |
| [v0.2](#v02--fase-1-métricas-de-forma-y-química) | Métricas de forma, xA y química entre jugadores | Mejor pareja de centrales del Atlético | Dato correcto, respuesta incompleta |
| [v0.3](#v03--fase-2-herramientas-y-guardarraíles) | Herramientas de alto nivel, gráficos, guardarraíles | Mejor pareja de centrales del Atlético | Respuesta de analista completa |

Todas las pruebas: modelo abierto qwen3 8B en local (Ollama) en un MacBook M4 de 16 GB, coste 0 €.

---

## v0.1 · La primera pregunta de punta a punta

**Qué hace:** descarga La Liga 2015/16 de StatsBomb Open Data (380 partidos, 1,1 GB de JSON) y
la carga en DuckDB (85 MB, 1,5 s). El agente recibe una pregunta, escribe SQL, lo ejecuta con
una herramienta de solo lectura (5 capas de protección) y responde con la cifra y un gráfico.

**La pregunta:** *"¿Qué jugadores generaron más xG por 90 minutos? Top 5 con gráfico."*

**Intento 1: incorrecto.** El agente funcionó (SQL, gráfico, traza), pero unió tiros con
minutos fila a fila: si un jugador tiraba 4 veces en un partido, sus 90 minutos contaban 4 veces.
Respondió con total seguridad que Manucho y Munir eran los mejores. Tardó 158 s.

![v0.1 intento 1](img/v0.1-intento1-incorrecto.png)

**Intento 2: incorrecto, de otra forma.** Con una tabla de métricas ya calculadas
(`player_season`) y sin el modo "pensar" del modelo, eligió xG *sin penaltis* y lo llamó xG.

![v0.1 intento 2](img/v0.1-intento2-incorrecto.png)

**Intento 3: correcto al decimal**, con el modo "pensar" activado (77 s).

![v0.1 intento 3](img/v0.1-intento3-correcto.png)

![v0.1 gráfico](img/v0.1-grafico-xg-por-90.png)

**Lecciones:** un agente se equivoca con total seguridad, así que sin evaluaciones no sabes si
funciona; una capa de métricas ayuda más que afinar el prompt; y los modelos pequeños ignoran
instrucciones finas.

---

## v0.2 · Fase 1: métricas de forma y química

**Qué añade:**
- **Reloj real.** El reloj de StatsBomb vuelve a 45:00 en la segunda parte aunque la primera
  durase hasta el 50 por el descuento, así que no sirve para saber quién estaba en el campo en
  cada momento. Todo pasa a medirse en tiempo transcurrido.
- **Goles en propia puerta** (29), **xA** (el xG del tiro que generó cada pase), **forma**
  (últimos 5 partidos frente a la media de la temporada) y **química**: pases entre cada pareja,
  y goles y xG del equipo mientras dos jugadores coinciden en el campo.
- **Clasificación con el desempate de La Liga** (enfrentamiento directo). Lo encontró el propio
  usuario: la primera versión desempataba por diferencia de goles, la regla de la Premier.
- **Tests contra la realidad**: el marcador de los 380 partidos cuadra gol a gol y la
  clasificación es idéntica a la real en las 20 posiciones.

![v0.2 clasificación](img/v0.2-clasificacion.png)

El dato estrella: con Godín y Savić, el Atlético **no encajó ni un gol en 799 minutos**.

![v0.2 química](img/v0.2-pair-on-pitch.png)

La racha final de Suárez: 14 goles en sus 5 últimos partidos.

![v0.2 forma](img/v0.2-forma-suarez.png)

**El agente, todavía con SQL libre**, acierta la pareja pero no avisa de que la muestra es
pequeña. La razón está en su SQL: filtró por `minutes_together` pero **no pidió esa columna**,
así que nunca vio los 799 minutos. Un modelo solo puede contar lo que ha consultado.

![v0.2 agente](img/v0.2-agente-centrales.png)

---

## v0.3 · Fase 2: herramientas y guardarraíles

**Qué añade:**
- **6 herramientas de alto nivel** (`rank_players`, `player_form`, `pair_chemistry`,
  `compare_players`, `pass_network`, `team_table`), con SQL como plan B. Los argumentos son de
  listas cerradas y viajan como parámetros SQL, así que no hay inyección posible. Entienden
  nombres coloquiales ("Atleti", "Barça") y preguntan cuando hay ambigüedad ("Suárez": Luis,
  Damián o Denis).
- **Siempre devuelven el contexto** (minutos, avisos de muestra pequeña) y un gráfico.
- **Fuera de alcance**: otra temporada u otra competición se responde sin llamar al modelo.
- **Cifras respaldadas**: cada número de la respuesta tiene que salir de los datos.
- **Fallos del modelo controlados** (timeout o servidor caído): respuesta clara y traza guardada.
- **Contexto de 16K** en Ollama, que por defecto usa 4K y recorta sin avisar.
- **Esquema bajo demanda** (`describe_tables`): el prompt lleva solo la lista de tablas. La
  pregunta de los centrales pasó de 60 s a **32 s** y de 7.472 a 4.947 tokens de entrada.
- **Temperatura por perfil**: con `temperature = 0`, qwen3 en modo razonamiento se quedó en una
  pregunta copiando el esquema en bucle hasta el timeout de 180 s. Con 0,6 (lo que recomienda
  Qwen) respondió en 35 s. El precio es que las respuestas varían entre ejecuciones, así que la
  fase 3 medirá tasas de acierto repitiendo cada pregunta.
- **67 tests en ~2 s**, incluido el bucle del agente con un modelo falso guionizado.

**Antes y después.** La primera versión de las herramientas devolvía "Pareja más utilizada" entre
las notas, y el modelo respondió eso (la que más jugó) en vez de la que mejor funciona:

![v0.3 antes](img/v0.3-agente-centrales-antes.png)

Con un `summary` que separa la respuesta (`best_pair`) del contexto (`most_used_pair`), la
respuesta es la de un analista: la mejor pareja, su cifra, el aviso de muestra pequeña y la
comparación con la pareja titular.

![v0.3 después](img/v0.3-agente-centrales.png)

Los gráficos los genera la herramienta, con datos de la base de datos (el modelo no puede
inventarse una barra):

![v0.3 parejas](img/v0.3-grafico-parejas.png)

La forma se dibuja por **fecha**, no por jornada: la jornada 16 del Barça se aplazó y se jugó
meses después. La primera versión del gráfico hacía que la línea volviera hacia atrás.

![v0.3 forma](img/v0.3-grafico-forma-suarez.png)

La red de pases del Barça: la conexión más fuerte es Jordi Alba con Neymar (828 pases).

![v0.3 red de pases](img/v0.3-grafico-red-de-pases.png)

![v0.3 red de pases agente](img/v0.3-agente-red-de-pases.png)

Una pregunta sobre datos que no tenemos se responde al instante, sin gastar una llamada al
modelo:

![v0.3 fuera de alcance](img/v0.3-fuera-de-alcance.png)

**Lo que todavía falla (y por qué existe la fase 3).** Aquí las cifras son correctas pero las
**etiquetas no**: 0,868 es xG + xA, no "goles + asistencias", y Messi y Cristiano eran
extremos, no "lateral". La comprobación de cifras mira números, no significados. Se mitigó
devolviendo posiciones en español y etiquetas de métricas, pero solo las evaluaciones con
respuesta conocida lo medirán de verdad.

![v0.3 fallo semántico](img/v0.3-agente-messi-cristiano.png)

![v0.3 tests](img/v0.3-tests.png)

---

## Cómo añadir una versión nueva

1. Etiqueta el commit: `git tag -a v0.4 -m "v0.4 - ..."`.
2. Genera las capturas con salidas reales:
   `uv run football-analyst ask "..." | uv run python scripts/terminal_png.py "v0.4 · ..." docs/img/v0.4-x.png`
3. Añade su sección aquí y una fila en la tabla del principio.
