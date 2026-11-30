-- ESCRITURA (no es un probe): completa el rango de la parada de planta para las 47 correctivas.
--
-- Por qué: no se sabe el día exacto en que se harán, solo que caen entre el 17 y el 20 de
-- noviembre, así que cada correctiva tiene que estar agendada los CUATRO días. El 17 ya se cargó
-- (qa/programar_correctivas_17nov.sql); esto agrega el 18, 19 y 20.
--
-- Qué inserta: 47 correctivas x 3 días = 141 filas, con el mismo criterio del 17:
--   year 2026 / week 3329, estado_id 2 (Pendiente), priority de la correctiva,
--   group_id NULL y sin works4cdp_taskgroupassignment.
--
-- Al marcar una de las cuatro como Realizada (R), el backend pasa a D (Deshabilitado) las demás
-- instancias PENDIENTES de la misma correctiva, de cualquier fecha: ver
-- works4cdp/services/taskp_status.deshabilitar_hermanas_pendientes.
--
-- Es idempotente: el NOT EXISTS es por correctiva Y fecha, así que no duplica lo ya cargado.
--
-- PARA DESHACER (deja solo el 17, como estaba antes de este guion):
--   DELETE FROM works4cdp_taskp
--    WHERE date BETWEEN DATE '2026-11-18' AND DATE '2026-11-20'
--      AND task_id IS NULL AND corrective_task_id BETWEEN 34 AND 80;
--
-- Uso:
--   docker exec -i postgres_db psql -U myuser -d mydb -f - < qa/programar_correctivas_18_20nov.sql

\pset pager off
\set ON_ERROR_STOP on

BEGIN;

\echo '== Antes: instancias de estas 47 correctivas por fecha =='
SELECT date, count(*) AS filas FROM works4cdp_taskp
WHERE corrective_task_id BETWEEN 34 AND 80 GROUP BY date ORDER BY date;

INSERT INTO works4cdp_taskp
    (year, week, day, date, rescheduled, estado_id, task_id, priority,
     is_permanent_reschedule, group_id, corrective_task_id, updated_at)
SELECT 2026, 3329, d.dia, d.fecha, false, 2, NULL, c.priority,
       false, NULL, c.id, now()
FROM works4cdp_correctivetask c
CROSS JOIN (VALUES
      (DATE '2026-11-18', 'Miércoles'),
      (DATE '2026-11-19', 'Jueves'),
      (DATE '2026-11-20', 'Viernes')
    ) AS d(fecha, dia)
WHERE c.creation_date = DATE '2026-11-17'
  AND NOT EXISTS (
      SELECT 1 FROM works4cdp_taskp p
      WHERE p.corrective_task_id = c.id AND p.date = d.fecha
  );

\echo '== Despues: las cuatro fechas tienen que tener 47 correctivas cada una =='
SELECT date, count(*) AS correctivas FROM works4cdp_taskp
WHERE corrective_task_id BETWEEN 34 AND 80 GROUP BY date ORDER BY date;

\echo '== Total por dia en el calendario (correctivas + preventivas) =='
SELECT date, day, week, count(*) AS total,
       count(corrective_task_id) AS de_correctivas,
       count(task_id)            AS de_preventivas
FROM works4cdp_taskp
WHERE date BETWEEN DATE '2026-11-17' AND DATE '2026-11-20'
GROUP BY date, day, week ORDER BY date;

\echo '== Control: ninguna correctiva puede tener dos instancias el mismo dia =='
SELECT corrective_task_id, date, count(*) AS repetidas
FROM works4cdp_taskp
WHERE corrective_task_id BETWEEN 34 AND 80
GROUP BY corrective_task_id, date HAVING count(*) > 1;

COMMIT;
