-- Modelo de datos a partir de StatsBomb Open Data.
-- Los JSON crudos se leen con read_json; las columnas anidadas se guardan como JSON y se
-- aplanan aquí. Los marcadores {..._glob} los rellena football_analyst/ingest/statsbomb.py.
-- Los COMMENT ON se usan para describir el esquema al agente: escríbelos pensando en él.

-- ---------------------------------------------------------------- partidos
CREATE OR REPLACE TABLE matches AS
SELECT
    match_id,
    match_date::DATE                           AS match_date,
    match_week                                 AS matchweek,
    home_team ->> 'home_team_name'             AS home_team,
    away_team ->> 'away_team_name'             AS away_team,
    home_score,
    away_score,
    competition ->> 'competition_name'         AS competition,
    season ->> 'season_name'                   AS season
FROM read_json('{matches_glob}', format = 'array', columns = {
    'match_id': 'INTEGER', 'match_date': 'VARCHAR', 'match_week': 'INTEGER',
    'home_team': 'JSON', 'away_team': 'JSON', 'home_score': 'INTEGER', 'away_score': 'INTEGER',
    'competition': 'JSON', 'season': 'JSON'
});

-- ---------------------------------------------------------------- eventos crudos (temporal)
CREATE OR REPLACE TEMP TABLE events_raw AS
SELECT
    regexp_extract(filename, '(\d+)\.json$', 1)::INTEGER AS match_id,
    * EXCLUDE (filename)
FROM read_json('{events_glob}', format = 'array', filename = true, columns = {
    'id': 'VARCHAR', 'index': 'INTEGER', 'period': 'INTEGER', 'minute': 'INTEGER',
    'second': 'INTEGER', 'type': 'JSON', 'possession': 'INTEGER', 'play_pattern': 'JSON',
    'team': 'JSON', 'player': 'JSON', 'location': 'JSON', 'under_pressure': 'BOOLEAN',
    'pass': 'JSON', 'shot': 'JSON'
})
WHERE regexp_extract(filename, '(\d+)\.json$', 1)::INTEGER IN (SELECT match_id FROM matches);

-- ---------------------------------------------------------------- alineaciones crudas (temporal)
CREATE OR REPLACE TEMP TABLE lineup_players AS
WITH teams AS (
    SELECT
        regexp_extract(filename, '(\d+)\.json$', 1)::INTEGER AS match_id,
        team_name,
        unnest(json_extract(lineup, '$[*]'))               AS p
    FROM read_json('{lineups_glob}', format = 'array', filename = true, columns = {
        'team_id': 'INTEGER', 'team_name': 'VARCHAR', 'lineup': 'JSON'
    })
)
SELECT match_id, team_name, p
FROM teams
WHERE match_id IN (SELECT match_id FROM matches);

-- ---------------------------------------------------------------- jugadores
CREATE OR REPLACE TABLE players AS
SELECT
    (p ->> 'player_id')::INTEGER                               AS player_id,
    any_value(coalesce(p ->> 'player_nickname', p ->> 'player_name')) AS player_name,
    any_value(p ->> 'player_name')                             AS full_name,
    any_value(p -> 'country' ->> 'name')                       AS country
FROM lineup_players
GROUP BY 1;

-- ---------------------------------------------------------------- tramos en el campo
-- Cada fila es un tramo continuo de un jugador en una posición. El reloj de StatsBomb es
-- continuo (la 2.ª parte empieza en el minuto 45). Si 'to' es NULL, siguió hasta el final.
CREATE OR REPLACE TEMP TABLE match_end AS
SELECT match_id, max(minute + second / 60.0) AS end_minute
FROM events_raw WHERE period <= 4 GROUP BY 1;

CREATE OR REPLACE TABLE player_stints AS
WITH pos AS (
    SELECT
        lp.match_id,
        lp.team_name                                   AS team,
        (lp.p ->> 'player_id')::INTEGER                AS player_id,
        unnest(json_extract(lp.p, '$.positions[*]'))   AS pos
    FROM lineup_players lp
),
parsed AS (
    SELECT
        match_id, team, player_id,
        pos ->> 'position'                             AS position,
        pos ->> 'start_reason'                         AS start_reason,
        split_part(pos ->> 'from', ':', 1)::DOUBLE + split_part(pos ->> 'from', ':', 2)::DOUBLE / 60
                                                       AS from_minute,
        CASE WHEN pos ->> 'to' IS NULL THEN NULL ELSE
            split_part(pos ->> 'to', ':', 1)::DOUBLE + split_part(pos ->> 'to', ':', 2)::DOUBLE / 60
        END                                            AS to_minute_raw
    FROM pos
)
SELECT
    p.match_id, p.team, p.player_id, p.position, p.start_reason,
    round(p.from_minute, 2)                            AS from_minute,
    round(coalesce(p.to_minute_raw, e.end_minute), 2)  AS to_minute
FROM parsed p JOIN match_end e USING (match_id);

-- ---------------------------------------------------------------- apariciones (1 fila por jugador y partido)
CREATE OR REPLACE TABLE player_appearances AS
SELECT
    match_id,
    team,
    player_id,
    bool_or(start_reason = 'Starting XI')              AS started,
    arg_min(position, from_minute)                     AS position,
    round(sum(greatest(to_minute - from_minute, 0)), 1) AS minutes
FROM player_stints
GROUP BY ALL;

-- ---------------------------------------------------------------- eventos (aplanados)
CREATE OR REPLACE TABLE events AS
SELECT
    match_id,
    id                                 AS event_id,
    index                              AS event_index,
    period,
    minute,
    second,
    type ->> 'name'                    AS event_type,
    team ->> 'name'                    AS team,
    (player ->> 'id')::INTEGER         AS player_id,
    possession,
    play_pattern ->> 'name'            AS play_pattern,
    (location ->> 0)::DOUBLE           AS x,
    (location ->> 1)::DOUBLE           AS y,
    coalesce(under_pressure, false)    AS under_pressure
FROM events_raw;

-- ---------------------------------------------------------------- tiros
CREATE OR REPLACE TABLE shots AS
SELECT
    match_id,
    id                                       AS event_id,
    period,
    minute,
    team ->> 'name'                          AS team,
    (player ->> 'id')::INTEGER               AS player_id,
    (shot ->> 'statsbomb_xg')::DOUBLE        AS xg,
    shot -> 'outcome' ->> 'name'             AS outcome,
    (shot -> 'outcome' ->> 'name') = 'Goal'  AS is_goal,
    shot -> 'type' ->> 'name'                AS shot_type,
    shot -> 'body_part' ->> 'name'           AS body_part,
    play_pattern ->> 'name'                  AS play_pattern,
    (location ->> 0)::DOUBLE                 AS x,
    (location ->> 1)::DOUBLE                 AS y
FROM events_raw
WHERE (type ->> 'name') = 'Shot';

-- ---------------------------------------------------------------- pases
CREATE OR REPLACE TABLE passes AS
SELECT
    match_id,
    id                                        AS event_id,
    period,
    minute,
    team ->> 'name'                           AS team,
    (player ->> 'id')::INTEGER                AS player_id,
    (pass -> 'recipient' ->> 'id')::INTEGER   AS recipient_id,
    (pass -> 'outcome' ->> 'name') IS NULL    AS completed,
    pass -> 'type' ->> 'name'                 AS pass_type,
    coalesce((pass ->> 'shot_assist')::BOOLEAN, false)
        OR coalesce((pass ->> 'goal_assist')::BOOLEAN, false) AS key_pass,
    coalesce((pass ->> 'goal_assist')::BOOLEAN, false)        AS goal_assist,
    (location ->> 0)::DOUBLE                  AS x,
    (location ->> 1)::DOUBLE                  AS y,
    (pass -> 'end_location' ->> 0)::DOUBLE    AS end_x,
    (pass -> 'end_location' ->> 1)::DOUBLE    AS end_y
FROM events_raw
WHERE (type ->> 'name') = 'Pass';

-- ---------------------------------------------------------------- capa de métricas: temporada por jugador
-- Cada bloque se agrega POR SEPARADO y luego se une por (player_id, team). Si se uniesen
-- tiros con apariciones fila a fila, los minutos se contarían una vez por tiro (fan-out).
CREATE OR REPLACE TABLE player_season AS
WITH mins AS (
    SELECT player_id, team,
           count(*)                         AS matches_played,
           count(*) FILTER (started)        AS starts,
           sum(minutes)                     AS minutes,
           mode(position)                   AS main_position
    FROM player_appearances GROUP BY ALL
),
sh AS (
    SELECT player_id, team,
           count(*)                                              AS shots,
           count(*) FILTER (is_goal)                             AS goals,
           count(*) FILTER (is_goal AND shot_type <> 'Penalty')  AS non_penalty_goals,
           sum(xg)                                               AS xg,
           sum(xg) FILTER (shot_type <> 'Penalty')               AS non_penalty_xg
    FROM shots GROUP BY ALL
),
pa AS (
    SELECT player_id, team,
           count(*)                         AS passes,
           count(*) FILTER (completed)      AS passes_completed,
           count(*) FILTER (key_pass)       AS key_passes,
           count(*) FILTER (goal_assist)    AS assists
    FROM passes GROUP BY ALL
)
SELECT
    m.player_id, p.player_name, m.team, m.main_position,
    m.matches_played, m.starts, round(m.minutes) AS minutes,
    coalesce(sh.goals, 0)                               AS goals,
    coalesce(sh.non_penalty_goals, 0)                   AS non_penalty_goals,
    coalesce(pa.assists, 0)                             AS assists,
    coalesce(sh.shots, 0)                               AS shots,
    round(coalesce(sh.xg, 0), 2)                        AS xg,
    round(coalesce(sh.non_penalty_xg, 0), 2)            AS non_penalty_xg,
    coalesce(pa.key_passes, 0)                          AS key_passes,
    coalesce(pa.passes, 0)                              AS passes,
    round(100.0 * pa.passes_completed / nullif(pa.passes, 0), 1) AS pass_completion_pct,
    round(90.0 * coalesce(sh.goals, 0) / nullif(m.minutes, 0), 3)             AS goals_per90,
    round(90.0 * coalesce(sh.xg, 0) / nullif(m.minutes, 0), 3)                AS xg_per90,
    round(90.0 * coalesce(sh.non_penalty_xg, 0) / nullif(m.minutes, 0), 3)    AS non_penalty_xg_per90,
    round(90.0 * (coalesce(sh.goals, 0) + coalesce(pa.assists, 0)) / nullif(m.minutes, 0), 3)
                                                        AS goal_contributions_per90,
    round(90.0 * coalesce(pa.key_passes, 0) / nullif(m.minutes, 0), 3)        AS key_passes_per90
FROM mins m
JOIN players p USING (player_id)
LEFT JOIN sh USING (player_id, team)
LEFT JOIN pa USING (player_id, team);

COMMENT ON TABLE player_season IS 'MÉTRICAS YA CALCULADAS: una fila por jugador y equipo en la temporada (totales y por 90 minutos). Úsala primero para rankings y comparaciones de jugadores.';
COMMENT ON COLUMN player_season.minutes IS 'Minutos jugados en la temporada. Filtra p. ej. minutes >= 900 en rankings por 90.';
COMMENT ON COLUMN player_season.xg_per90 IS 'Goles esperados (xG) por 90 minutos, penaltis incluidos.';
COMMENT ON COLUMN player_season.goal_contributions_per90 IS 'Goles + asistencias por 90 minutos.';

-- ---------------------------------------------------------------- descripciones para el agente
COMMENT ON TABLE matches IS 'Un partido por fila. Resultado final y jornada.';
COMMENT ON TABLE players IS 'Un jugador por fila. player_name es el nombre corto conocido (p. ej. Lionel Messi); full_name el nombre completo.';
COMMENT ON TABLE player_appearances IS 'Una fila por jugador y partido jugado: equipo, si fue titular, posición inicial y minutos jugados.';
COMMENT ON TABLE player_stints IS 'Tramos continuos de un jugador en el campo (from_minute-to_minute, reloj continuo de partido). Sirve para saber cuándo coinciden dos jugadores.';
COMMENT ON TABLE events IS 'Todos los eventos del partido (pases, tiros, recuperaciones...). x va de 0 a 120 hacia la portería rival; y de 0 a 80.';
COMMENT ON TABLE shots IS 'Un tiro por fila. xg = goles esperados de StatsBomb (probabilidad de gol del tiro). is_goal indica si fue gol.';
COMMENT ON TABLE passes IS 'Un pase por fila. completed indica si llegó a un compañero; recipient_id es quien lo recibe; key_pass si terminó en tiro.';
COMMENT ON COLUMN player_appearances.minutes IS 'Minutos jugados en ese partido (incluye descuento).';
COMMENT ON COLUMN shots.shot_type IS 'Open Play, Penalty, Free Kick o Corner.';
COMMENT ON COLUMN player_appearances.position IS 'Posición StatsBomb al empezar a jugar, p. ej. Center Forward, Left Center Back, Goalkeeper.';

DROP TABLE events_raw;
DROP TABLE lineup_players;
DROP TABLE match_end;
