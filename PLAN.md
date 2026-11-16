# Plan

Cuatro fases, más o menos un fin de semana cada una. Regla: mejor pequeño y terminado que
ambicioso a medias. Cada fase acaba con algo que se puede enseñar.

Restricciones: coste casi cero (modelo local con Ollama en el Mac, sin servidor de pago); APIs
de pago solo para comparar sobre las evaluaciones, con unos 5 $ de crédito prepago sin recarga
automática; solo datos públicos y gratuitos.

---

## Fase 1: datos y métricas

Objetivo: que las preguntas típicas se respondan con una consulta sencilla sobre tablas de
métricas fiables, en vez de con SQL complicado sobre eventos crudos.

Hecho:
- [x] Ingesta de StatsBomb Open Data (La Liga 2015/16) en DuckDB.
- [x] Tablas planas: `matches`, `players`, `player_appearances`, `player_stints`, `events`,
      `shots`, `passes`, con descripciones (`COMMENT ON`) que el agente lee como esquema.
- [x] `player_season`: totales y por 90 minutos (goles, xG, xG sin penaltis, asistencias,
      pases clave, % de pase).
- [x] Comprobaciones contra hechos conocidos: goleadores (Suárez 40, Cristiano 35, Messi 26) y
      clasificación (Barça 91, Madrid 90, Atleti 88).

- [x] **Reloj real** (tiempo transcurrido): el reloj de StatsBomb vuelve a 45:00 en la 2.ª parte
      aunque la 1.ª durase hasta el 47:xx, así que no sirve para saber quién estaba en el campo.
- [x] `goals` con goles en propia puerta; `team_matches` y `team_season` (clasificación, xG a
      favor y en contra).
- [x] **xA** (asistencias esperadas): xG del tiro que sigue a cada pase (`key_pass_id`).
- [x] **Forma** (`player_form`): últimos 5 partidos jugados, xG sin penaltis + xA por 90,
      comparado con la media de la temporada.
- [x] **Química**: `pass_pairs` (quién pasa a quién) y `pair_on_pitch` (minutos juntos y goles
      y xG del equipo a favor y en contra mientras ambos juegan).
- [x] 10 tests de métricas: el marcador de los 380 partidos cuadra gol a gol, la clasificación
      (91-90-88 y goles a favor y en contra) es exacta, y se cumplen invariantes (sin
      multiplicar filas, minutos de pareja ≤ minutos de cada jugador...).
- [x] El agente responde las preguntas estrella con el dato correcto: *"¿qué pareja de centrales
      funciona mejor en el Atlético?"* → Godín-Savić (0,42 xG en contra/90, 0 goles en 799 min
      juntos) y *"¿quién llegó en mejor forma?"* → Suárez (14 goles en sus últimos 5 partidos).
      Pero omite matices pedidos (minutos juntos, aviso de muestra pequeña, gráfico).

Descartado:
- **Understat** (xG de la temporada actual): no publica condiciones de uso ni licencia, solo
  se puede obtener por scraping y desde el 1-3 de noviembre de 2026 todas sus páginas muestran
  "We will come back soon", sin fecha de vuelta. Reconsiderar solo si vuelve y publica
  condiciones.

## Fase 2: agente con herramientas y guardarraíles

Hecho:
- [x] Capa fina de modelos (`models.toml`): Ollama, DeepSeek y Claude por el protocolo
      compatible con OpenAI; el perfil se elige con `--profile`.
- [x] Bucle del agente con máximo de pasos.
- [x] `run_sql`: solo lectura, sin acceso externo, una sentencia `SELECT`, 50 filas como máximo
      y 10 s de tiempo máximo. Con tests.
- [x] `make_chart`: gráfico de barras desde SQL (los números salen de la base de datos, no del
      modelo).
- [x] Errores de herramienta devueltos al modelo para que se corrija.

- [x] Herramientas de alto nivel: `rank_players`, `player_form`, `pair_chemistry`,
      `compare_players`, `pass_network`, `team_table`; `run_sql` queda como plan B. Argumentos
      acotados (listas cerradas), parámetros SQL (`?`) y nombres tolerantes ("Atleti", "Barça")
      que preguntan si son ambiguos ("Suárez" → Luis, Damián o Denis).
- [x] Siempre devuelven el contexto (minutos, avisos de muestra pequeña) y un `summary` que
      separa la respuesta (p. ej. la mejor pareja) del contexto (la más utilizada).
- [x] Gráficos automáticos: barras, forma en el tiempo (por fecha: hay jornadas aplazadas) y red
      de pases sobre el campo.
- [x] Fuera de alcance (`scope.py`): otra temporada u otra competición → "no tengo esos datos"
      sin llamar al modelo.
- [x] Cifras respaldadas (`grounding.py`): cada número de la respuesta debe estar en los
      resultados; una corrección y, si persiste, aviso. Limitación conocida: cifras derivadas
      correctas ("unos 9 partidos") se marcan.
- [x] Contexto de 16K en Ollama (`ollama/qwen3-8b-16k.Modelfile`) y aviso si se llena.
- [x] Fallos del modelo (timeout, servidor caído) como resultado controlado, con traza.
- [x] Esquema bajo demanda (`describe_tables`): de 7,5K a 4,9K tokens y la mitad de latencia.
- [x] Temperatura por perfil (qwen3 razonando necesita 0,6: con 0 entró en bucle).
- [x] Tests del bucle con un modelo falso guionizado (sin Ollama): reintento, límite de pasos,
      fuera de alcance, errores de herramienta. 65 tests en ~2 s.

Límite conocido (para la fase 3): la comprobación de cifras mira NÚMEROS, no SIGNIFICADOS. En la
batería de la fase 2 el modelo citó bien 0,868 y 0,834 pero los llamó "goles + asistencias por
90" (eran xG + xA), y dijo "lateral" de un extremo. Se mitigó devolviendo posiciones en español y
etiquetas de métricas, pero solo las evaluaciones con respuesta conocida lo medirán de verdad.

Aplazado:
- [ ] Interfaz web mínima (Streamlit o Gradio) para la demo: se decide en la fase 4, cuando se
      grabe la demo; la CLI basta para desarrollar y evaluar.

## Fase 3: evaluación y observabilidad

- [ ] 40–50 preguntas en `evals/questions.yaml`, cada una con la respuesta esperada calculada
      con SQL escrito a mano (no por el agente) y un tipo de comprobación: valor exacto con
      tolerancia, top-N en orden, conjunto de nombres, o "debe negarse".
      Mezcla: rankings, jugador concreto, equipo, forma, parejas, preguntas ambiguas y fuera de
      alcance.
- [ ] `football-analyst eval --profile X`: ejecuta todas y saca una tabla de aciertos,
      latencia (p50/p95), tokens, coste y errores de herramienta por pregunta.
- [ ] CI en GitHub Actions: tests unitarios en cada push y un subconjunto de evals con un
      modelo pequeño en Ollama (o con respuestas grabadas del modelo, si Ollama en CI es
      demasiado lento).
- [ ] Trazas: ya se escribe una línea JSONL por pregunta en `traces/`. Añadir un informe que las
      resuma; opcional: exportarlas a OpenTelemetry/Langfuse local.

## Fase 4: comparar modelos y publicar

- [ ] Ejecutar las evals con: qwen3:8b con y sin razonamiento, otro modelo local (p. ej. uno
      especializado en código) y 1–2 APIs de pago (DeepSeek, Claude Haiku) con el crédito
      prepago.
- [ ] Tabla en el README: aciertos, latencia, coste por pregunta y coste por pregunta acertada.
- [ ] Demo grabada (2–3 min): una pregunta, el SQL, el gráfico, la traza y la tabla de evals.
- [ ] Publicar en GitHub personal. Antes: comprobar el email de los commits (noreply de
      GitHub) y que no se sube nada de `data/`, `traces/` ni claves.

---

## Después del plan (ideas, no comprometidas)

- Más competiciones de StatsBomb Open: **Euro 2024** (51 partidos, con datos 360) y **Mundial
  2022** (64 partidos). Sirven para preguntas de torneo y para probar que el agente funciona con
  datos que no ha visto; no para forma o parejas (pocos partidos por equipo). Requiere que la
  ingesta acepte varias competiciones a la vez.
- StatsBomb Open no tiene ninguna liga masculina completa reciente (lo más nuevo: torneos de
  2024, la Bundesliga 2023/24 solo con los partidos del Leverkusen).

## Primeros resultados

Ver la sección "Lo aprendido hasta ahora" del [README](README.md): la misma pregunta pasó de
incorrecta a correcta añadiendo una tabla de métricas y activando el razonamiento del modelo.
