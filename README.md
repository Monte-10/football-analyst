# football-analyst

Un agente que responde preguntas de fútbol en lenguaje natural con **datos reales** y un
gráfico: *"¿qué pareja de centrales funciona mejor en el Atlético?"*, *"¿quién genera más xG por
90 minutos?"*.

El objetivo no es el fútbol, sino enseñar cómo se construye un agente fiable:

- **Usa herramientas**: el modelo no responde de memoria; consulta los datos con SQL.
- **Tiene guardarraíles**: el SQL lo escribe un modelo, así que se trata como entrada no fiable.
- **Se evalúa**: preguntas con respuesta conocida que se ejecutan en CI (fase 3).
- **Se observa**: cada pregunta deja una traza con pasos, latencia, tokens y coste.
- **No depende de un proveedor**: el modelo se cambia con configuración. Por defecto, un modelo
  abierto ejecutándose en local con Ollama (coste cero).

Estado: **fase 1 terminada** (datos y métricas), fase 2 en curso. Ver [PLAN.md](PLAN.md).

## Cómo funciona

```
pregunta ──► agente ──► LLM (qwen3:8b en Ollama, o API compatible con OpenAI)
               │  ▲            │ pide una herramienta
               │  └── resultado┘
               ▼
        run_sql / make_chart ──► guardarraíles ──► DuckDB (solo lectura)
               │
               ▼
     respuesta + SQL usado + gráfico + traza (traces/*.jsonl)
```

| Pieza | Fichero | Qué hace |
|---|---|---|
| Ingesta | `src/football_analyst/ingest/statsbomb.py` | Descarga StatsBomb Open Data (JSON) a `data/raw/` |
| Modelo de datos | `src/football_analyst/sql/statsbomb_model.sql` | Aplana los JSON y calcula métricas: temporada, forma, química entre parejas, equipos |
| Herramienta SQL | `src/football_analyst/db.py` | Ejecuta SQL con 5 capas de protección |
| Capa de modelos | `src/football_analyst/llm.py` + `models.toml` | Un cliente para Ollama, DeepSeek o Claude |
| Agente | `src/football_analyst/agent.py` | Bucle modelo → herramienta → modelo, con trazas |

### Guardarraíles de la herramienta SQL

1. Base de datos abierta en **solo lectura**.
2. **Sin acceso externo** (no puede leer ficheros ni URLs) y configuración bloqueada.
3. **Una sola sentencia** y tiene que ser `SELECT`.
4. **Límite de 50 filas**, avisando al modelo si se recorta.
5. **Tiempo máximo** de 10 s por consulta.
6. Además: máximo de 6 pasos por pregunta, y la herramienta de gráficos recibe SQL, no números,
   para que el modelo no pueda inventarse una barra.

Probados en `tests/test_db_guardrails.py`. Las métricas se comprueban contra la realidad
(marcadores de los 380 partidos, clasificación, goleadores) en `tests/test_metrics.py`.

## Uso

Requisitos: [uv](https://docs.astral.sh/uv/) y [Ollama](https://ollama.com).

```bash
uv sync
ollama pull qwen3:8b
uv run football-analyst ingest          # descarga ~1,1 GB y crea data/football.duckdb (~85 MB)
uv run football-analyst ask "¿Qué jugadores generaron más xG por 90 minutos? Top 5 con gráfico."
uv run football-analyst sql "SELECT * FROM player_season ORDER BY goals DESC LIMIT 5"
uv run pytest
```

Para comparar con un modelo de pago: `export DEEPSEEK_API_KEY=...` y `--profile deepseek`.

## Lo aprendido hasta ahora

Primera pregunta, *"¿Qué jugadores generaron más xG por 90 minutos? Top 5"*. Respuesta correcta,
calculada a mano: Cristiano Ronaldo 0,878 · Benzema 0,776 · Suárez 0,767 · Gameiro 0,685 ·
Messi 0,682.

| Intento | Resultado | Tiempo (MacBook M4, 16 GB) |
|---|---|---|
| qwen3:8b, solo tablas de eventos | **Incorrecto**: unió tiros con minutos fila a fila y multiplicó los minutos (fan-out) | 158 s |
| qwen3:8b sin razonamiento + tabla de métricas | **Incorrecto**: usó xG sin penaltis y lo llamó xG | ~45 s |
| qwen3:8b con razonamiento + tabla de métricas | **Correcto** al decimal | ~77 s |

Lecciones: (1) un agente se equivoca con total seguridad, así que sin evaluaciones no sabes si
funciona; (2) una capa de métricas ya calculadas ayuda más que afinar el prompt; (3) los modelos
pequeños ignoran instrucciones finas del prompt: es mejor proteger con estructura que con texto.

### Preguntas estrella (fase 1)

| Pregunta | Respuesta del agente (qwen3:8b local) | ¿Correcta? |
|---|---|---|
| ¿Qué pareja de centrales funciona mejor en el Atlético? | Godín-Savić: 0,42 xG en contra/90 | Sí (omite que fueron 0 goles en 799 min y que la muestra es pequeña) |
| ¿Quién llegó en mejor forma al final de la temporada? | Suárez | Sí (lo explica con jerga en vez de "14 goles en 5 partidos") |

## Datos

[StatsBomb Open Data](https://github.com/statsbomb/open-data): La Liga 2015/16 completa
(380 partidos, 1,3 millones de eventos). Los datos no se incluyen en el repositorio; se
descargan con `ingest`. Datos cortesía de StatsBomb.
