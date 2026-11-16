# football-analyst

Un agente que responde preguntas de fútbol en lenguaje natural con **datos reales** y un
gráfico: *"¿qué pareja de centrales funciona mejor en el Atlético?"*, *"¿quién genera más xG por
90 minutos?"*.

El objetivo no es el fútbol, sino enseñar cómo se construye un agente fiable:

- **Usa herramientas**: el modelo no responde de memoria; elige entre herramientas de
  análisis (rankings, forma, química entre parejas, red de pases) o SQL como plan B.
- **Tiene guardarraíles**: el SQL lo escribe un modelo, así que se trata como entrada no fiable.
- **Se evalúa**: preguntas con respuesta conocida que se ejecutan en CI (fase 3).
- **Se observa**: cada pregunta deja una traza con pasos, latencia, tokens y coste.
- **No depende de un proveedor**: el modelo se cambia con configuración. Por defecto, un modelo
  abierto ejecutándose en local con Ollama (coste cero).

Estado: **fases 1 y 2 terminadas** (datos y métricas; agente con herramientas y guardarraíles).
Siguiente: evaluación. Ver [PLAN.md](PLAN.md) y, con capturas de cada versión,
[docs/PROGRESO.md](docs/PROGRESO.md).

## Cómo funciona

```
pregunta ──► ¿fuera de alcance? ──sí──► "no tengo esos datos" (sin llamar al modelo)
                 │ no
                 ▼
              agente ──► LLM (qwen3 8B en Ollama, o API compatible con OpenAI)
               │  ▲            │ pide una herramienta
               │  └── resultado┘
               ▼
   rank_players · player_form · pair_chemistry · compare_players
   pass_network · team_table · (plan B: run_sql / make_chart)
               │  consultas con parámetros ──► guardarraíles ──► DuckDB (solo lectura)
               ▼
   ¿cada cifra de la respuesta sale de los datos? ──no──► 1 corrección; si no, aviso
               ▼
   respuesta + SQL usado + gráfico + traza (traces/*.jsonl)
```

| Pieza | Fichero | Qué hace |
|---|---|---|
| Ingesta | `src/football_analyst/ingest/statsbomb.py` | Descarga StatsBomb Open Data (JSON) a `data/raw/` |
| Modelo de datos | `src/football_analyst/sql/statsbomb_model.sql` | Aplana los JSON y calcula métricas: temporada, forma, química entre parejas, equipos |
| Acceso a datos | `src/football_analyst/db.py` | SQL de solo lectura con 5 capas de protección |
| Herramientas | `src/football_analyst/tools.py` | 6 herramientas de análisis + SQL como plan B |
| Gráficos | `src/football_analyst/charts.py` | Barras, forma en el tiempo, red de pases |
| Guardarraíles | `src/football_analyst/scope.py`, `grounding.py` | Fuera de alcance; cifras respaldadas |
| Capa de modelos | `src/football_analyst/llm.py` + `models.toml` | Un cliente para Ollama, DeepSeek o Claude |
| Agente | `src/football_analyst/agent.py` | Bucle modelo → herramienta → modelo, con trazas |

### Guardarraíles

Sobre los datos (`db.py`):
1. Base de datos abierta en **solo lectura**.
2. **Sin acceso externo** (no puede leer ficheros ni URLs) y configuración bloqueada.
3. **Una sola sentencia** y tiene que ser `SELECT`.
4. **Límite de 50 filas**, avisando al modelo si se recorta.
5. **Tiempo máximo** de 10 s por consulta.

Sobre el agente:
6. **Herramientas con argumentos acotados**: métricas y posiciones de una lista cerrada, y los
   valores van como parámetros SQL (`?`), nunca pegados en el texto: no hay inyección posible.
7. **Fuera de alcance** (`scope.py`): otra temporada u otra competición se responde sin llamar
   al modelo (0 € y 0 s).
8. **Cifras respaldadas** (`grounding.py`): cada número de la respuesta tiene que aparecer en
   los resultados de las herramientas; si no, una corrección y, si persiste, un aviso.
9. **Máximo de 8 pasos** por pregunta, gráficos generados desde la base de datos (el modelo no
   puede inventarse una barra) y aviso si el contexto del modelo está casi lleno.

Tests (`uv run pytest`, 65 en ~2 s, sin modelo): guardarraíles, herramientas, el bucle del
agente con un modelo falso guionizado, y las métricas contra la realidad (marcadores de los 380
partidos, clasificación con desempate, goleadores).

## Uso

Requisitos: [uv](https://docs.astral.sh/uv/) y [Ollama](https://ollama.com).

```bash
uv sync
ollama pull qwen3:8b
ollama create qwen3-8b-16k -f ollama/qwen3-8b-16k.Modelfile   # contexto de 16K (ver el fichero)
uv run football-analyst ingest          # descarga ~1,1 GB y crea data/football.duckdb (~85 MB)
uv run football-analyst ask "¿Qué pareja de centrales funciona mejor en el Atlético de Madrid?"
uv run football-analyst sql "SELECT * FROM player_season ORDER BY goals DESC LIMIT 5"
uv run pytest
```

Para comparar con un modelo de pago: `export DEEPSEEK_API_KEY=...` y `--profile deepseek`.

## Lo aprendido hasta ahora

### Fase 0: la primera pregunta

*"¿Qué jugadores generaron más xG por 90 minutos? Top 5"*. Respuesta correcta en ese momento,
calculada a mano: Cristiano Ronaldo 0,878 · Benzema 0,776 · Suárez 0,767 · Gameiro 0,685 ·
Messi 0,682. (En la fase 1 los minutos pasaron a contar el descuento real de la primera parte y
las cifras bajaron un poco, p. ej. Cristiano 0,871; el orden no cambió.)

| Intento | Resultado | Tiempo (MacBook M4, 16 GB) |
|---|---|---|
| qwen3:8b, solo tablas de eventos | **Incorrecto**: unió tiros con minutos fila a fila y multiplicó los minutos (fan-out) | 158 s |
| qwen3:8b sin razonamiento + tabla de métricas | **Incorrecto**: usó xG sin penaltis y lo llamó xG | ~45 s |
| qwen3:8b con razonamiento + tabla de métricas | **Correcto** al decimal | ~77 s |

Lecciones: (1) un agente se equivoca con total seguridad, así que sin evaluaciones no sabes si
funciona; (2) una capa de métricas ya calculadas ayuda más que afinar el prompt; (3) los modelos
pequeños ignoran instrucciones finas del prompt: es mejor proteger con estructura que con texto.

### Fase 1: preguntas estrella con SQL libre

| Pregunta | Respuesta del agente (qwen3:8b local) | ¿Correcta? |
|---|---|---|
| ¿Qué pareja de centrales funciona mejor en el Atlético? | Godín-Savić: 0,42 xG en contra/90 | Sí (omite que fueron 0 goles en 799 min y que la muestra es pequeña) |
| ¿Quién llegó en mejor forma al final de la temporada? | Suárez | Sí (lo explica con jerga en vez de "14 goles en 5 partidos") |

### Fase 2: con herramientas de alto nivel

| Pregunta | Respuesta (qwen3 8B local) | ¿Correcta? |
|---|---|---|
| ¿Qué pareja de centrales funciona mejor en el Atlético? | Godín-Savić, 0,42 xG en contra/90; aviso: solo 799 min juntos; la titular, Godín-Giménez, 0,68 | Sí, completa |
| ¿Quién llegó en mejor forma al final? | Suárez | Sí (añade un aviso inventado) |
| ¿Con quién conectaba más Neymar? | Jordi Alba, 828 pases | Sí |
| ¿Messi o Cristiano? | Cifras correctas | Etiquetas incorrectas: llama "goles + asistencias" a xG + xA |
| ¿Quién marcó más en la Premier 2023/24? | "No tengo esos datos" en 0 s, sin llamar al modelo | Sí |

Más detalle y capturas en [docs/PROGRESO.md](docs/PROGRESO.md).

## Datos

[StatsBomb Open Data](https://github.com/statsbomb/open-data): La Liga 2015/16 completa
(380 partidos, 1,3 millones de eventos). Los datos no se incluyen en el repositorio; se
descargan con `ingest`. Datos cortesía de StatsBomb.
