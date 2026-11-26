-- Metrics aggregate each source before joining: joining detail tables first multiplies rows.

-- {*_glob} placeholders are filled in by ingest/statsbomb.py.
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

-- t = elapsed minutes: StatsBomb's clock restarts at 45:00 even after first-half stoppage time.
CREATE OR REPLACE TEMP TABLE match_periods AS
WITH d AS (
    SELECT
        match_id, period,
        CASE period WHEN 1 THEN 0 WHEN 2 THEN 45 WHEN 3 THEN 90 WHEN 4 THEN 105 END AS clock_start,
        max(minute + second / 60.0) AS clock_end
    FROM events_raw
    WHERE period <= 4
    GROUP BY ALL
)
SELECT
    match_id, period, clock_start,
    clock_end - clock_start AS duration,
    coalesce(sum(clock_end - clock_start) OVER (
        PARTITION BY match_id ORDER BY period
        ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0) AS offset_min
FROM d;

CREATE OR REPLACE TEMP TABLE match_length AS
SELECT match_id, sum(duration) AS total_min FROM match_periods GROUP BY 1;

CREATE OR REPLACE TEMP TABLE ev AS
SELECT
    e.*,
    round(e.minute + e.second / 60.0 - p.clock_start + p.offset_min, 3) AS t
FROM events_raw e
LEFT JOIN match_periods p USING (match_id, period);

CREATE OR REPLACE TABLE players AS
SELECT
    (p ->> 'player_id')::INTEGER                                      AS player_id,
    any_value(coalesce(p ->> 'player_nickname', p ->> 'player_name')) AS player_name,
    any_value(p ->> 'player_name')                                    AS full_name,
    any_value(p -> 'country' ->> 'name')                              AS country
FROM lineup_players
GROUP BY 1;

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
        pos ->> 'end_reason'                           AS end_reason,
        (pos ->> 'from_period')::INTEGER               AS from_period,
        (pos ->> 'to_period')::INTEGER                 AS to_period,
        split_part(pos ->> 'from', ':', 1)::DOUBLE
            + split_part(pos ->> 'from', ':', 2)::DOUBLE / 60 AS from_clock,
        CASE WHEN pos ->> 'to' IS NULL THEN NULL ELSE
            split_part(pos ->> 'to', ':', 1)::DOUBLE
                + split_part(pos ->> 'to', ':', 2)::DOUBLE / 60
        END                                            AS to_clock
    FROM pos
)
SELECT
    s.match_id, s.team, s.player_id, s.position, s.start_reason, s.end_reason,
    round(s.from_clock - pf.clock_start + pf.offset_min, 3)                     AS from_minute,
    round(coalesce(s.to_clock - pt.clock_start + pt.offset_min, ml.total_min), 3) AS to_minute
FROM parsed s
JOIN match_periods pf ON pf.match_id = s.match_id AND pf.period = s.from_period
LEFT JOIN match_periods pt ON pt.match_id = s.match_id AND pt.period = s.to_period
JOIN match_length ml ON ml.match_id = s.match_id;

CREATE OR REPLACE TABLE player_appearances AS
SELECT
    match_id,
    team,
    player_id,
    bool_or(start_reason = 'Starting XI')               AS started,
    arg_min(position, from_minute)                      AS position,
    round(sum(greatest(to_minute - from_minute, 0)), 1)::DECIMAL(6, 1) AS minutes
FROM player_stints
GROUP BY ALL;

CREATE OR REPLACE TABLE events AS
SELECT
    match_id,
    id                                 AS event_id,
    index                              AS event_index,
    period,
    minute,
    second,
    t,
    type ->> 'name'                    AS event_type,
    team ->> 'name'                    AS team,
    (player ->> 'id')::INTEGER         AS player_id,
    possession,
    play_pattern ->> 'name'            AS play_pattern,
    (location ->> 0)::DOUBLE           AS x,
    (location ->> 1)::DOUBLE           AS y,
    coalesce(under_pressure, false)    AS under_pressure
FROM ev;

CREATE OR REPLACE TABLE shots AS
SELECT
    match_id,
    id                                       AS event_id,
    period,
    minute,
    t,
    team ->> 'name'                          AS team,
    (player ->> 'id')::INTEGER               AS player_id,
    (shot ->> 'statsbomb_xg')::DOUBLE        AS xg,
    shot -> 'outcome' ->> 'name'             AS outcome,
    (shot -> 'outcome' ->> 'name') = 'Goal'  AS is_goal,
    shot -> 'type' ->> 'name'                AS shot_type,
    shot -> 'body_part' ->> 'name'           AS body_part,
    shot ->> 'key_pass_id'                   AS key_pass_id,
    play_pattern ->> 'name'                  AS play_pattern,
    (location ->> 0)::DOUBLE                 AS x,
    (location ->> 1)::DOUBLE                 AS y
FROM ev
WHERE (type ->> 'name') = 'Shot';

-- xa: xG of the shot the pass led to.
CREATE OR REPLACE TABLE passes AS
SELECT
    e.match_id,
    e.id                                        AS event_id,
    e.period,
    e.minute,
    e.t,
    e.team ->> 'name'                           AS team,
    (e.player ->> 'id')::INTEGER                AS player_id,
    (e.pass -> 'recipient' ->> 'id')::INTEGER   AS recipient_id,
    (e.pass -> 'outcome' ->> 'name') IS NULL    AS completed,
    e.pass -> 'type' ->> 'name'                 AS pass_type,
    s.event_id IS NOT NULL                      AS key_pass,
    coalesce(s.is_goal, false)                  AS goal_assist,
    coalesce(s.xg, 0)                           AS xa,
    (e.location ->> 0)::DOUBLE                  AS x,
    (e.location ->> 1)::DOUBLE                  AS y,
    (e.pass -> 'end_location' ->> 0)::DOUBLE    AS end_x,
    (e.pass -> 'end_location' ->> 1)::DOUBLE    AS end_y
FROM ev e
LEFT JOIN shots s ON s.key_pass_id = e.id
WHERE (e.type ->> 'name') = 'Pass';

-- Own goals come as 'Own Goal For' events for the team that benefits.
CREATE OR REPLACE TABLE goals AS
SELECT match_id, team, player_id, t, minute, false AS own_goal, shot_type = 'Penalty' AS penalty
FROM shots WHERE is_goal
UNION ALL
SELECT match_id, team ->> 'name', NULL, t, minute, true, false
FROM ev WHERE (type ->> 'name') = 'Own Goal For';

CREATE OR REPLACE TABLE team_matches AS
WITH sides AS (
    SELECT match_id, match_date, matchweek, home_team AS team, away_team AS opponent, true AS home
    FROM matches
    UNION ALL
    SELECT match_id, match_date, matchweek, away_team, home_team, false FROM matches
),
g AS (SELECT match_id, team, count(*) AS n FROM goals GROUP BY ALL),
x AS (SELECT match_id, team, sum(xg) AS xg, count(*) AS shots FROM shots GROUP BY ALL)
SELECT
    s.match_id, s.match_date, s.matchweek, s.team, s.opponent, s.home,
    coalesce(gf.n, 0)                      AS goals_for,
    coalesce(ga.n, 0)                      AS goals_against,
    round(coalesce(xf.xg, 0), 2)           AS xg_for,
    round(coalesce(xa.xg, 0), 2)           AS xg_against,
    coalesce(xf.shots, 0)                  AS shots_for,
    coalesce(xa.shots, 0)                  AS shots_against,
    CASE WHEN coalesce(gf.n, 0) > coalesce(ga.n, 0) THEN 'W'
         WHEN coalesce(gf.n, 0) = coalesce(ga.n, 0) THEN 'D' ELSE 'L' END AS result,
    CASE WHEN coalesce(gf.n, 0) > coalesce(ga.n, 0) THEN 3
         WHEN coalesce(gf.n, 0) = coalesce(ga.n, 0) THEN 1 ELSE 0 END    AS points
FROM sides s
LEFT JOIN g gf ON gf.match_id = s.match_id AND gf.team = s.team
LEFT JOIN g ga ON ga.match_id = s.match_id AND ga.team = s.opponent
LEFT JOIN x xf ON xf.match_id = s.match_id AND xf.team = s.team
LEFT JOIN x xa ON xa.match_id = s.match_id AND xa.team = s.opponent;

-- La Liga tiebreak: head-to-head points and goal difference among tied teams, then overall.
CREATE OR REPLACE TABLE team_season AS
WITH base AS (
    SELECT
        team,
        count(*)                                   AS matches,
        sum(points)                                AS points,
        count(*) FILTER (result = 'W')             AS wins,
        count(*) FILTER (result = 'D')             AS draws,
        count(*) FILTER (result = 'L')             AS losses,
        sum(goals_for)                             AS goals_for,
        sum(goals_against)                         AS goals_against,
        sum(goals_for) - sum(goals_against)        AS goal_difference,
        round(sum(xg_for), 1)                      AS xg_for,
        round(sum(xg_against), 1)                  AS xg_against,
        round(sum(xg_for) / count(*), 2)           AS xg_for_per_match,
        round(sum(xg_against) / count(*), 2)       AS xg_against_per_match
    FROM team_matches
    GROUP BY team
),
h2h AS (
    SELECT
        tm.team,
        sum(tm.points)                             AS h2h_points,
        sum(tm.goals_for - tm.goals_against)       AS h2h_goal_difference
    FROM team_matches tm
    JOIN base a ON a.team = tm.team
    JOIN base b ON b.team = tm.opponent AND b.points = a.points
    GROUP BY tm.team
)
SELECT
    base.*,
    coalesce(h2h.h2h_points, 0)                    AS h2h_points,
    coalesce(h2h.h2h_goal_difference, 0)           AS h2h_goal_difference,
    rank() OVER (ORDER BY base.points DESC,
                          coalesce(h2h.h2h_points, 0) DESC,
                          coalesce(h2h.h2h_goal_difference, 0) DESC,
                          base.goal_difference DESC,
                          base.goals_for DESC)     AS position
FROM base
LEFT JOIN h2h USING (team);

CREATE OR REPLACE TABLE player_match AS
WITH sh AS (
    SELECT match_id, player_id,
           count(*)                                              AS shots,
           count(*) FILTER (is_goal)                             AS goals,
           count(*) FILTER (is_goal AND shot_type <> 'Penalty')  AS non_penalty_goals,
           sum(xg)                                               AS xg,
           coalesce(sum(xg) FILTER (shot_type <> 'Penalty'), 0)  AS non_penalty_xg
    FROM shots GROUP BY ALL
),
pa AS (
    SELECT match_id, player_id,
           count(*)                         AS passes,
           count(*) FILTER (completed)      AS passes_completed,
           count(*) FILTER (key_pass)       AS key_passes,
           count(*) FILTER (goal_assist)    AS assists,
           sum(xa)                          AS xa
    FROM passes GROUP BY ALL
)
SELECT
    a.match_id, m.match_date, m.matchweek, a.team, a.player_id, p.player_name,
    a.started, a.position, a.minutes,
    coalesce(sh.goals, 0)                   AS goals,
    coalesce(sh.non_penalty_goals, 0)       AS non_penalty_goals,
    coalesce(pa.assists, 0)                 AS assists,
    coalesce(sh.shots, 0)                   AS shots,
    round(coalesce(sh.xg, 0), 3)            AS xg,
    round(coalesce(sh.non_penalty_xg, 0), 3) AS non_penalty_xg,
    round(coalesce(pa.xa, 0), 3)            AS xa,
    coalesce(pa.key_passes, 0)              AS key_passes,
    coalesce(pa.passes, 0)                  AS passes,
    coalesce(pa.passes_completed, 0)        AS passes_completed
FROM player_appearances a
JOIN matches m USING (match_id)
JOIN players p USING (player_id)
LEFT JOIN sh USING (match_id, player_id)
LEFT JOIN pa USING (match_id, player_id);

CREATE OR REPLACE TABLE player_season AS
SELECT
    player_id, any_value(player_name) AS player_name, team,
    mode(position)                                       AS main_position,
    count(*)                                             AS matches_played,
    count(*) FILTER (started)                            AS starts,
    round(sum(minutes))                                  AS minutes,
    sum(goals)                                           AS goals,
    sum(non_penalty_goals)                               AS non_penalty_goals,
    sum(assists)                                         AS assists,
    sum(shots)                                           AS shots,
    round(sum(xg), 2)                                    AS xg,
    round(sum(non_penalty_xg), 2)                        AS non_penalty_xg,
    round(sum(xa), 2)                                    AS xa,
    sum(key_passes)                                      AS key_passes,
    sum(passes)                                          AS passes,
    round(100.0 * sum(passes_completed) / nullif(sum(passes), 0), 1) AS pass_completion_pct,
    round(90.0 * sum(goals) / nullif(sum(minutes), 0), 3)            AS goals_per90,
    round(90.0 * sum(xg) / nullif(sum(minutes), 0), 3)               AS xg_per90,
    round(90.0 * sum(non_penalty_xg) / nullif(sum(minutes), 0), 3)   AS non_penalty_xg_per90,
    round(90.0 * sum(xa) / nullif(sum(minutes), 0), 3)               AS xa_per90,
    round(90.0 * sum(non_penalty_xg + xa) / nullif(sum(minutes), 0), 3) AS npxg_plus_xa_per90,
    round(90.0 * sum(goals + assists) / nullif(sum(minutes), 0), 3) AS goal_contributions_per90,
    round(90.0 * sum(key_passes) / nullif(sum(minutes), 0), 3)       AS key_passes_per90
FROM player_match
GROUP BY player_id, team;

-- Form window: last 5 matches played, not last 5 matchweeks.
CREATE OR REPLACE TABLE player_form AS
WITH w AS (
    SELECT
        pm.*,
        count(*)                             OVER win AS last5_matches,
        sum(minutes)                         OVER win AS last5_minutes,
        sum(goals)                           OVER win AS last5_goals,
        sum(assists)                         OVER win AS last5_assists,
        sum(non_penalty_xg + xa)             OVER win AS last5_npxg_plus_xa,
        row_number() OVER (PARTITION BY player_id ORDER BY match_date DESC, match_id DESC) = 1
                                                      AS is_latest
    FROM player_match pm
    WINDOW win AS (PARTITION BY player_id ORDER BY match_date, match_id
                   ROWS BETWEEN 4 PRECEDING AND CURRENT ROW)
)
SELECT
    w.match_id, w.match_date, w.matchweek, w.team, w.player_id, w.player_name, w.minutes,
    w.last5_matches, round(w.last5_minutes) AS last5_minutes, w.last5_goals, w.last5_assists,
    round(90.0 * w.last5_npxg_plus_xa / nullif(w.last5_minutes, 0), 3) AS last5_npxg_plus_xa_per90,
    s.npxg_plus_xa_per90                                                AS season_npxg_plus_xa_per90,
    round(90.0 * w.last5_npxg_plus_xa / nullif(w.last5_minutes, 0) - s.npxg_plus_xa_per90, 3)
                                                                        AS form_vs_season,
    w.is_latest
FROM w
JOIN player_season s ON s.player_id = w.player_id AND s.team = w.team;

CREATE OR REPLACE TABLE pass_pairs AS
SELECT
    p.team,
    p.player_id                         AS passer_id,
    pp.player_name                      AS passer_name,
    p.recipient_id,
    pr.player_name                      AS recipient_name,
    count(*)                            AS passes_completed,
    count(DISTINCT p.match_id)          AS matches,
    count(*) FILTER (p.end_x - p.x >= 10) AS progressive_passes,
    count(*) FILTER (p.key_pass)        AS key_passes
FROM passes p
JOIN players pp ON pp.player_id = p.player_id
JOIN players pr ON pr.player_id = p.recipient_id
WHERE p.completed AND p.recipient_id IS NOT NULL
GROUP BY ALL;

-- Each overlap stretch is aggregated on its own before joining, to avoid fan-out.
CREATE OR REPLACE TABLE pair_on_pitch AS
WITH seg AS (
    SELECT
        row_number() OVER ()                               AS seg_id,
        a.match_id, a.team,
        a.player_id                                        AS player_a_id,
        b.player_id                                        AS player_b_id,
        greatest(a.from_minute, b.from_minute)             AS t0,
        least(a.to_minute, b.to_minute)                    AS t1
    FROM player_stints a
    JOIN player_stints b
      ON a.match_id = b.match_id AND a.team = b.team AND a.player_id < b.player_id
    WHERE least(a.to_minute, b.to_minute) > greatest(a.from_minute, b.from_minute)
),
sx AS (
    SELECT s.seg_id,
           sum(sh.xg) FILTER (sh.team = s.team)  AS xg_for,
           sum(sh.xg) FILTER (sh.team <> s.team) AS xg_against
    FROM seg s JOIN shots sh ON sh.match_id = s.match_id AND sh.t >= s.t0 AND sh.t < s.t1
    GROUP BY 1
),
gx AS (
    SELECT s.seg_id,
           count(*) FILTER (g.team = s.team)  AS goals_for,
           count(*) FILTER (g.team <> s.team) AS goals_against
    FROM seg s JOIN goals g ON g.match_id = s.match_id AND g.t >= s.t0 AND g.t < s.t1
    GROUP BY 1
),
agg AS (
    SELECT
        s.team, s.player_a_id, s.player_b_id,
        count(DISTINCT s.match_id)                  AS matches_together,
        sum(s.t1 - s.t0)                            AS minutes_together,
        coalesce(sum(gx.goals_for), 0)              AS goals_for,
        coalesce(sum(gx.goals_against), 0)          AS goals_against,
        coalesce(sum(sx.xg_for), 0)                 AS xg_for,
        coalesce(sum(sx.xg_against), 0)             AS xg_against
    FROM seg s
    LEFT JOIN sx USING (seg_id)
    LEFT JOIN gx USING (seg_id)
    GROUP BY ALL
)
SELECT
    agg.team,
    agg.player_a_id, pa.player_name AS player_a_name, sa.main_position AS player_a_position,
    agg.player_b_id, pb.player_name AS player_b_name, sb.main_position AS player_b_position,
    agg.matches_together,
    round(agg.minutes_together)                                         AS minutes_together,
    agg.goals_for, agg.goals_against,
    round(agg.xg_for, 2)                                                AS xg_for,
    round(agg.xg_against, 2)                                            AS xg_against,
    round(90.0 * agg.goals_for / nullif(agg.minutes_together, 0), 2)     AS goals_for_per90,
    round(90.0 * agg.goals_against / nullif(agg.minutes_together, 0), 2) AS goals_against_per90,
    round(90.0 * agg.xg_for / nullif(agg.minutes_together, 0), 2)        AS xg_for_per90,
    round(90.0 * agg.xg_against / nullif(agg.minutes_together, 0), 2)    AS xg_against_per90,
    round(90.0 * (agg.xg_for - agg.xg_against) / nullif(agg.minutes_together, 0), 2)
                                                                        AS xg_diff_per90
FROM agg
JOIN players pa ON pa.player_id = agg.player_a_id
JOIN players pb ON pb.player_id = agg.player_b_id
LEFT JOIN player_season sa ON sa.player_id = agg.player_a_id AND sa.team = agg.team
LEFT JOIN player_season sb ON sb.player_id = agg.player_b_id AND sb.team = agg.team;

CREATE OR REPLACE TABLE player_on_pitch AS
WITH sx AS (
    SELECT st.match_id, st.team, st.player_id, st.from_minute,
           sum(sh.xg) FILTER (sh.team = st.team)  AS xg_for,
           sum(sh.xg) FILTER (sh.team <> st.team) AS xg_against
    FROM player_stints st
    JOIN shots sh ON sh.match_id = st.match_id AND sh.t >= st.from_minute AND sh.t < st.to_minute
    GROUP BY ALL
),
gx AS (
    SELECT st.match_id, st.team, st.player_id, st.from_minute,
           count(*) FILTER (g.team = st.team)  AS goals_for,
           count(*) FILTER (g.team <> st.team) AS goals_against
    FROM player_stints st
    JOIN goals g ON g.match_id = st.match_id AND g.t >= st.from_minute AND g.t < st.to_minute
    GROUP BY ALL
),
agg AS (
    SELECT st.team, st.player_id,
           sum(st.to_minute - st.from_minute)  AS minutes,
           coalesce(sum(gx.goals_for), 0)      AS goals_for,
           coalesce(sum(gx.goals_against), 0)  AS goals_against,
           coalesce(sum(sx.xg_for), 0)         AS xg_for,
           coalesce(sum(sx.xg_against), 0)     AS xg_against
    FROM player_stints st
    LEFT JOIN sx USING (match_id, team, player_id, from_minute)
    LEFT JOIN gx USING (match_id, team, player_id, from_minute)
    GROUP BY ALL
)
SELECT agg.team, agg.player_id, p.player_name, s.main_position,
       round(agg.minutes) AS minutes, agg.goals_for, agg.goals_against,
       round(agg.xg_for, 2) AS xg_for, round(agg.xg_against, 2) AS xg_against,
       round(90.0 * agg.goals_against / nullif(agg.minutes, 0), 2) AS goals_against_per90,
       round(90.0 * agg.xg_against / nullif(agg.minutes, 0), 2)    AS xg_against_per90,
       round(90.0 * (agg.xg_for - agg.xg_against) / nullif(agg.minutes, 0), 2) AS xg_diff_per90
FROM agg
JOIN players p ON p.player_id = agg.player_id
LEFT JOIN player_season s ON s.player_id = agg.player_id AND s.team = agg.team;

-- The agent reads these as its schema description.
COMMENT ON TABLE matches IS 'One match per row. Final score and matchweek.';
COMMENT ON TABLE players IS 'One player per row. player_name is the well-known short name (e.g. Lionel Messi); full_name is the full name.';
COMMENT ON TABLE player_appearances IS 'One row per player and match played: team, whether they started, starting position and minutes played.';
COMMENT ON TABLE player_stints IS 'Continuous stretches of a player on the pitch. from_minute/to_minute are real elapsed time (stoppage time included), comparable with the t column of shots, passes, goals and events.';
COMMENT ON TABLE events IS 'Every match event (passes, shots, recoveries...). t = real elapsed minute. x goes from 0 to 120 towards the opponent goal; y from 0 to 80.';
COMMENT ON TABLE shots IS 'One shot per row. xg = StatsBomb expected goals (probability that the shot is a goal). is_goal says whether it was a goal. Own goals are not here (they are in goals).';
COMMENT ON TABLE passes IS 'One pass per row. completed says whether it reached a teammate; recipient_id is who received it; key_pass if it ended in a shot; xa = xG of that shot.';
COMMENT ON TABLE goals IS 'Every goal, own goals included (own_goal; team = the team the goal counts for).';
COMMENT ON TABLE team_matches IS 'METRICS: one row per team and match: opponent, goals and xG for and against, result (W/D/L) and points.';
COMMENT ON TABLE team_season IS 'METRICS: final league table: points, position (with the La Liga tiebreak), goals and xG for and against.';
COMMENT ON COLUMN team_season.h2h_points IS 'Points in matches against teams level on points (0 if there is no tie). Only used to break ties.';
COMMENT ON TABLE player_match IS 'METRICS: one row per player and match: minutes, goals, assists, xG, non-penalty xG, xA, key passes.';
COMMENT ON TABLE player_season IS 'METRICS: one row per player and team for the season (totals and per 90 minutes). Use it first for player rankings and comparisons.';
COMMENT ON TABLE player_form IS 'FORM METRICS: per player and match, a window over their last 5 matches played. is_latest = their last match of the season. form_vs_season > 0 = better than their average.';
COMMENT ON TABLE pass_pairs IS 'CHEMISTRY METRICS: completed passes from passer to recipient (same team) over the season.';
COMMENT ON TABLE pair_on_pitch IS 'CHEMISTRY METRICS: one row per pair of teammates: minutes on the pitch together and the team goals/xG for and against WHILE BOTH PLAY. For "which pair works best" filter by position and minutes_together (e.g. >= 450).';
COMMENT ON TABLE player_on_pitch IS 'METRICS: one row per player and team: the TEAM''s goals and xG for and against while that player is on the pitch. The defensive measure for goalkeepers and defenders (xg_against_per90, lower is better).';
COMMENT ON COLUMN player_appearances.minutes IS 'Minutes played in that match (stoppage time included).';
COMMENT ON COLUMN player_appearances.position IS 'StatsBomb position when the player came on, e.g. Center Forward, Left Center Back, Goalkeeper.';
COMMENT ON COLUMN shots.shot_type IS 'Open Play, Penalty, Free Kick or Corner.';
COMMENT ON COLUMN player_season.main_position IS 'Most common position. Centre-backs: Left Center Back, Right Center Back or Center Back.';
COMMENT ON COLUMN player_season.minutes IS 'Minutes played over the season. Filter e.g. minutes >= 900 in per-90 rankings.';
COMMENT ON COLUMN player_season.xg_per90 IS 'Expected goals (xG) per 90 minutes, penalties included.';
COMMENT ON COLUMN player_season.npxg_plus_xa_per90 IS 'Non-penalty xG + xA per 90: expected involvement in goals.';
COMMENT ON COLUMN player_season.goal_contributions_per90 IS 'Goals + assists per 90 minutes.';
COMMENT ON COLUMN player_form.last5_npxg_plus_xa_per90 IS 'Non-penalty xG + xA per 90 over their last 5 matches played (this match included).';
COMMENT ON COLUMN pair_on_pitch.xg_against_per90 IS 'xG conceded by the team per 90 minutes with the pair on the pitch. Lower is better (key for defenders).';
COMMENT ON COLUMN pair_on_pitch.xg_diff_per90 IS 'xG for minus xG against per 90 with the pair on the pitch. Higher is better.';

DROP TABLE ev;
DROP TABLE events_raw;
DROP TABLE lineup_players;
DROP TABLE match_periods;
DROP TABLE match_length;
