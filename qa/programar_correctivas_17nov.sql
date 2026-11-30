-- ESCRITURA (no es un probe): programa las 47 correctivas nuevas en el calendario.
--
-- Por qué: los dos calendarios (semanal y mensual) leen works4cdp_taskp, no
-- works4cdp_correctivetask. Una correctiva aparece en el calendario solo si tiene instancias de
-- TaskP con fecha. Las 47 correctivas creadas el 2026-11-17 (ids 34 a 80) no tenían ninguna, así que
-- no se veían en ninguna de las dos vistas.
--
-- Qué inserta: una instancia por correctiva, el martes 2026-11-17. 47 filas.
--   year 2026 / week 3329  -> así numera la base esa semana (16 al 22 de noviembre), tanto en
--                             works4cdp_taskp como en works4cdp_calendar. NO es la semana ISO (47).
--   day 'Martes'           -> nombre del día en castellano, como el resto de la tabla.
--   estado_id 2            -> Pendiente (1 es Realizado, 3 Deshabilitado).
--   priority               -> la de la correctiva (todas en 1).
--   group_id NULL y sin works4cdp_taskgroupassignment -> es como están las 31 instancias de
--                             correctivas que ya existen; las preventivas sí llevan asignación.
--   updated_at now()       -> marca de cambio que usa la sincronización hacia SharePoint/Power Apps
--                             (hoy frenada por las columnas que faltan, así que no sale nada afuera).
-- El turno día/noche no se guarda en TaskP: sale de correctivetask.turno, que en las 47 es 'DN'.
--
-- Es idempotente: el NOT EXISTS deja fuera las correctivas que ya tienen instancias, así que
-- correrlo dos veces no duplica nada.
--
-- PARA DESHACER (borra exactamente lo que inserta este guion):
--   DELETE FROM works4cdp_taskp
--    WHERE date = DATE '2026-11-17' AND task_id IS NULL
--      AND corrective_task_id BETWEEN 34 AND 80;
--
-- Uso:
--   docker exec -i postgres_db psql -U myuser -d mydb -f - < qa/programar_correctivas_17nov.sql

\pset pager off
\set ON_ERROR_STOP on

BEGIN;

\echo '== Antes: instancias de correctivas el 17 de noviembre =='
SELECT count(*) AS filas FROM works4cdp_taskp
WHERE date = DATE '2026-11-17' AND corrective_task_id IS NOT NULL;

INSERT INTO works4cdp_taskp
    (year, week, day, date, rescheduled, estado_id, task_id, priority,
     is_permanent_reschedule, group_id, corrective_task_id, updated_at)
SELECT 2026, 3329, 'Martes', DATE '2026-11-17', false, 2, NULL, c.priority,
       false, NULL, c.id, now()
FROM works4cdp_correctivetask c
WHERE c.creation_date = DATE '2026-11-17'
  AND NOT EXISTS (SELECT 1 FROM works4cdp_taskp p WHERE p.corrective_task_id = c.id);

\echo '== Despues: que quedo el 17 de noviembre, por tipo =='
SELECT count(*)                                        AS total,
       count(corrective_task_id)                       AS de_correctivas,
       count(task_id)                                  AS de_preventivas,
       count(*) FILTER (WHERE estado_id = 2)           AS pendientes
FROM works4cdp_taskp WHERE date = DATE '2026-11-17';

\echo '== Control: year, week y day tienen que coincidir con las preventivas del mismo dia =='
SELECT year, week, day, count(*) AS filas,
       count(corrective_task_id) AS de_correctivas
FROM works4cdp_taskp WHERE date = DATE '2026-11-17'
GROUP BY year, week, day ORDER BY filas DESC;

\echo '== Las 10 primeras instancias nuevas =='
SELECT p.id, p.date, p.day, p.week, p.year, p.estado_id, p.priority,
       p.corrective_task_id, c.name AS correctiva, c.turno, e.name AS equipo
FROM works4cdp_taskp p
JOIN works4cdp_correctivetask c ON c.id = p.corrective_task_id
LEFT JOIN works4cdp_equipment e ON e.id = c.equipment_id
WHERE p.date = DATE '2026-11-17'
ORDER BY p.id LIMIT 10;

\echo '== Quedan correctivas nuevas sin programar? (tiene que dar 0) =='
SELECT count(*) AS sin_programar FROM works4cdp_correctivetask c
WHERE c.creation_date = DATE '2026-11-17'
  AND NOT EXISTS (SELECT 1 FROM works4cdp_taskp p WHERE p.corrective_task_id = c.id);

COMMIT;
