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

Pendiente:
- [ ] **Forma**: métricas por jornada y media móvil de los últimos 5 partidos (`player_form`):
      xG + xA por 90 y contribución a goles, comparada con la media de la temporada.
- [ ] **xA** (asistencias esperadas): xG del tiro que sigue a cada pase clave.
- [ ] **Química entre jugadores**:
  - `pass_network`: pases entre cada pareja de compañeros (cuántos, % completados, progresión).
  - `pair_on_pitch`: para cada pareja del mismo equipo, minutos juntos en el campo (a partir de
    `player_stints`) y rendimiento del equipo en esos minutos: goles y xG a favor y en contra
    por 90. Esto responde a *"¿qué pareja de centrales funciona mejor?"*.
- [ ] Tests de las métricas con valores conocidos.
- [ ] Opcional: **Understat** para la temporada actual (La Liga 2025/26), que StatsBomb no
      tiene en abierto. Requiere scraping de su web: revisar antes sus condiciones de uso. Daría
      forma reciente (xG, xA, minutos), pero no redes de pases.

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

Pendiente:
- [ ] Herramientas de alto nivel además de SQL (`player_form`, `compare_players`,
      `pair_chemistry`): menos libertad = menos errores en modelos pequeños.
- [ ] Gráficos específicos: red de pases (nodos = jugadores en su posición media) y forma en el
      tiempo (línea por jornada).
- [ ] Detectar preguntas fuera de alcance (otra temporada, otra liga) y responder "no tengo esos
      datos" sin consultar.
- [ ] Comprobación final: cada número de la respuesta tiene que aparecer en algún resultado de
      `run_sql` (si no, la respuesta se marca como no respaldada).
- [ ] Interfaz mínima (CLI ya existe; quizá Streamlit o Gradio local para la demo).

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

## Primeros resultados

Ver la sección "Lo aprendido hasta ahora" del [README](README.md): la misma pregunta pasó de
incorrecta a correcta añadiendo una tabla de métricas y activando el razonamiento del modelo.
