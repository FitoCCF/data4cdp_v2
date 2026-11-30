-- SOLO LECTURA: nada de esto escribe. Mide el alcance del cambio de turno noche -> ambos turnos.
--
-- Qué se quiere hacer: las tareas que hoy están en turno de noche ('B' en la notación de cuadrillas,
-- 'N' en la del turno de trabajo) tienen que pasar a ambos turnos ('AB' / 'DN'), EXCEPTO las del
-- sistema de analizadores, que se quedan en noche.
--
-- Esta consulta responde lo que falta saber antes de tocar un solo registro:
--   1. cómo se llama exactamente el sistema de analizadores (y si hay más de uno que califique),
--   2. qué valores de turno existen hoy en works4cdp_task y cuántas filas tiene cada uno,
--   3. cuántas tareas de noche hay por sistema,
--   4. la lista exacta de ids que se cambiarían, y la de los que quedan afuera por la excepción,
--   5. las tareas de noche sin equipo asignado (no tienen sistema, así que la excepción no las cubre),
--   6. lo mismo para las correctivas, que guardan el turno en otra columna (works4cdp_correctivetask.turno).
--
-- Uso:
--     docker exec -i postgres_db psql -U myuser -d mydb -f - < qa/probe_turno_noche.sql

\echo '=== 1. Sistemas que parecen ser el de analizadores ==='
SELECT id, tag, name, left(coalesce(description, ''), 60) AS descripcion,
       (SELECT count(*) FROM works4cdp_equipment e WHERE e.system_id = s.id) AS equipos
  FROM works4cdp_system s
 WHERE name ILIKE '%analiz%' OR tag ILIKE '%analiz%' OR coalesce(description, '') ILIKE '%analiz%'
 ORDER BY id;

\echo ''
\echo '=== 1b. Todos los sistemas, para descartar que el de analizadores se llame de otra forma ==='
SELECT s.id, s.tag, s.name,
       (SELECT count(*) FROM works4cdp_equipment e WHERE e.system_id = s.id) AS equipos,
       (SELECT count(*) FROM works4cdp_task t
          JOIN works4cdp_equipment e2 ON e2.id = t.equipment_id
         WHERE e2.system_id = s.id) AS tareas
  FROM works4cdp_system s
 ORDER BY s.name;

\echo ''
\echo '=== 2. Valores de turno que existen hoy en las plantillas preventivas ==='
SELECT coalesce(quote_literal(turn), 'NULL') AS turno_crudo, count(*) AS tareas
  FROM works4cdp_task
 GROUP BY turn
 ORDER BY count(*) DESC;

\echo ''
\echo '=== 3. Tareas de noche (B o N) por sistema ==='
SELECT coalesce(s.name, '(sin equipo / sin sistema)') AS sistema,
       upper(btrim(t.turn)) AS turno,
       count(*) AS tareas
  FROM works4cdp_task t
  LEFT JOIN works4cdp_equipment e ON e.id = t.equipment_id
  LEFT JOIN works4cdp_system s ON s.id = e.system_id
 WHERE upper(btrim(coalesce(t.turn, ''))) IN ('B', 'N')
 GROUP BY s.name, upper(btrim(t.turn))
 ORDER BY sistema, turno;

\echo ''
\echo '=== 4a. Tareas que SE CAMBIARIAN (noche y fuera del sistema de analizadores) ==='
SELECT t.id,
       upper(btrim(t.turn)) AS turno_actual,
       CASE upper(btrim(t.turn)) WHEN 'B' THEN 'AB' WHEN 'N' THEN 'DN' END AS turno_nuevo,
       coalesce(s.name, '(sin sistema)') AS sistema,
       coalesce(e.name, '(sin equipo)') AS equipo,
       left(coalesce(tc.description, tc.name, ''), 50) AS tarea
  FROM works4cdp_task t
  LEFT JOIN works4cdp_equipment e ON e.id = t.equipment_id
  LEFT JOIN works4cdp_system s ON s.id = e.system_id
  LEFT JOIN works4cdp_taskcatalog tc ON tc.id = t.task_catalog_id
 WHERE upper(btrim(coalesce(t.turn, ''))) IN ('B', 'N')
   AND coalesce(s.name, '') NOT ILIKE '%analiz%'
 ORDER BY sistema, t.id;

\echo ''
\echo '=== 4b. Tareas que QUEDAN EN NOCHE por la excepción de analizadores ==='
SELECT t.id, upper(btrim(t.turn)) AS turno, s.name AS sistema,
       coalesce(e.name, '') AS equipo,
       left(coalesce(tc.description, tc.name, ''), 50) AS tarea
  FROM works4cdp_task t
  JOIN works4cdp_equipment e ON e.id = t.equipment_id
  JOIN works4cdp_system s ON s.id = e.system_id
  LEFT JOIN works4cdp_taskcatalog tc ON tc.id = t.task_catalog_id
 WHERE upper(btrim(coalesce(t.turn, ''))) IN ('B', 'N')
   AND s.name ILIKE '%analiz%'
 ORDER BY t.id;

\echo ''
\echo '=== 5. Resumen de cuántas filas toca cada caso ==='
SELECT
  count(*) FILTER (WHERE noche)                                      AS tareas_de_noche,
  count(*) FILTER (WHERE noche AND es_analizador)                    AS se_quedan_en_noche,
  count(*) FILTER (WHERE noche AND NOT es_analizador AND sin_sistema) AS a_cambiar_sin_sistema,
  count(*) FILTER (WHERE noche AND NOT es_analizador)                AS a_cambiar_total
  FROM (
    SELECT upper(btrim(coalesce(t.turn, ''))) IN ('B', 'N') AS noche,
           coalesce(s.name, '') ILIKE '%analiz%'            AS es_analizador,
           s.id IS NULL                                     AS sin_sistema
      FROM works4cdp_task t
      LEFT JOIN works4cdp_equipment e ON e.id = t.equipment_id
      LEFT JOIN works4cdp_system s ON s.id = e.system_id
  ) q;

\echo ''
\echo '=== 6. Correctivas: valores de turno y cuántas son de noche (decisión aparte) ==='
SELECT coalesce(quote_literal(turno), 'NULL') AS turno_crudo, count(*) AS correctivas
  FROM works4cdp_correctivetask
 GROUP BY turno
 ORDER BY count(*) DESC;

\echo ''
\echo '=== 7. Turnos del calendario de cuadrillas (NO se tocan; es para no confundir las tablas) ==='
SELECT coalesce(quote_literal(turn), 'NULL') AS turno_crudo, count(*) AS filas
  FROM works4cdp_calendar
 GROUP BY turn
 ORDER BY count(*) DESC;
