-- Tareas correctivas nuevas y su presencia en los calendarios (semanal y mensual).
-- Los dos calendarios leen works4cdp_taskp, no works4cdp_correctivetask: una correctiva aparece en el
-- calendario solo si tiene instancias de TaskP con fecha. Esto mide qué falta.
-- Solo lectura: ningún INSERT/UPDATE/DELETE.
--
-- Uso:
--   docker exec -i postgres_db psql -U myuser -d mydb -f - < qa/probe_correctivas_17_20.sql

\pset pager off

\echo '== 1. Las 15 correctivas mas recientes =='
SELECT c.id, c.name, c.creation_date, c.turno, c.priority, c.equipment_id,
       e.name AS equipo, e.tag,
       (SELECT count(*) FROM works4cdp_taskp p WHERE p.corrective_task_id = c.id) AS instancias_taskp
FROM works4cdp_correctivetask c
LEFT JOIN works4cdp_equipment e ON e.id = c.equipment_id
ORDER BY c.id DESC
LIMIT 15;

\echo '== 2. Correctivas SIN ninguna instancia de TaskP (no se ven en ningun calendario) =='
SELECT c.id, c.name, c.creation_date, c.turno, c.equipment_id, e.name AS equipo
FROM works4cdp_correctivetask c
LEFT JOIN works4cdp_equipment e ON e.id = c.equipment_id
WHERE NOT EXISTS (SELECT 1 FROM works4cdp_taskp p WHERE p.corrective_task_id = c.id)
ORDER BY c.id DESC;

\echo '== 3. Que hay hoy en works4cdp_taskp entre el 17 y el 20 de noviembre de 2026 =='
SELECT p.date, p.day, p.week, p.year,
       count(*)                                        AS total,
       count(p.corrective_task_id)                     AS de_correctivas,
       count(p.task_id)                                AS de_preventivas,
       count(*) FILTER (WHERE p.estado_id = 1)         AS realizadas,
       count(*) FILTER (WHERE p.estado_id = 2)         AS pendientes
FROM works4cdp_taskp p
WHERE p.date BETWEEN DATE '2026-11-17' AND DATE '2026-11-20'
GROUP BY p.date, p.day, p.week, p.year
ORDER BY p.date;

\echo '== 4. Detalle de las instancias de correctivas en ese rango =='
SELECT p.id, p.date, p.day, p.week, p.year, p.estado_id, p.group_id, p.priority,
       p.corrective_task_id, c.name AS correctiva, c.turno
FROM works4cdp_taskp p
JOIN works4cdp_correctivetask c ON c.id = p.corrective_task_id
WHERE p.date BETWEEN DATE '2026-11-17' AND DATE '2026-11-20'
ORDER BY p.date, p.id;

\echo '== 5. El calendario de cuadrillas (works4cdp_calendar) en ese rango: turnos y grupos =='
SELECT cal.date, cal.turn, cal.group_id, g.name AS grupo, cal.user_id, cal.description
FROM works4cdp_calendar cal
LEFT JOIN works4cdp_userp g ON g.id = cal.group_id
WHERE cal.date BETWEEN DATE '2026-11-17' AND DATE '2026-11-20'
ORDER BY cal.date, cal.turn;

\echo '== 6. Valores que ya se usan en los campos de turno (para no inventar codigos) =='
SELECT 'correctivetask.turno' AS campo, coalesce(turno, '(nulo)') AS valor, count(*) AS filas
FROM works4cdp_correctivetask GROUP BY turno
UNION ALL
SELECT 'calendar.turn', coalesce(turn, '(nulo)'), count(*) FROM works4cdp_calendar GROUP BY turn
UNION ALL
SELECT 'task.turn', coalesce(turn, '(nulo)'), count(*) FROM works4cdp_task GROUP BY turn
ORDER BY 1, 3 DESC;

\echo '== 7. Semana ISO y nombre de dia que le corresponden al 17-20 (como los guarda TaskP) =='
SELECT d::date AS fecha,
       EXTRACT(ISOYEAR FROM d)::int AS isoyear,
       EXTRACT(WEEK FROM d)::int    AS semana_pg,
       to_char(d, 'TMDay')          AS dia_es
FROM generate_series(DATE '2026-11-17', DATE '2026-11-20', INTERVAL '1 day') AS d;
