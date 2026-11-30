-- REVERSA del cambio de turno del 2026-11-30 (qa/cambiar_turno_noche_a_ambos.py).
--
-- Devuelve a turno de noche ('B') las 278 plantillas preventivas que esa corrida pasó a ambos
-- turnos ('AB'). Son los ids que el guion informó al escribir: DCS 275 y Redes 3.
--
-- POR QUÉ ESTÁN LISTADOS UNO POR UNO: en works4cdp_task hay 329 plantillas en 'AB', pero **51 ya
-- estaban así desde antes** del cambio. Un `UPDATE ... WHERE turn = 'AB'` las pisaría también. Solo
-- estos 278 ids se pueden revertir.
--
-- No revierte nada más: las 30 de Analizadores nunca se tocaron, y las correctivas, el calendario
-- de cuadrillas y los ensayos del PSI quedaron fuera del cambio.
--
-- Uso:
--     docker exec -i postgres_db psql -U myuser -d mydb -f - < qa/deshacer_turno_noche_20261130.sql
--
-- Para comprobar antes de correrlo cuántas filas tocaría (debería decir 278):
--     SELECT count(*) FROM works4cdp_task WHERE turn = 'AB' AND id IN (<la misma lista>);

BEGIN;

UPDATE works4cdp_task SET turn = 'B' WHERE id IN (
  1003, 1004, 1005, 1006, 1007, 1008, 1009, 1010, 1011, 1012, 1015, 1016, 1017, 1018, 1019, 1020,
  1021, 1022, 1023, 1024, 1025, 1026, 1027, 1028, 1029, 1030, 1031, 1032, 1033, 1034, 1035, 1036,
  1037, 1038, 1039, 1040, 1041, 1042, 1043, 1044, 1045, 1046, 1047, 1048, 1049, 1050, 1051, 1052,
  1053, 1054, 1055, 1056, 1235, 1237, 1238, 1240, 1241, 1243, 1244, 1246, 1247, 1249, 1250, 1252,
  1270,
  10001, 10002, 10003, 10004, 10005, 10006, 10007, 10008, 10009, 10010, 10013, 10014, 10015, 10016,
  10017, 10018, 10019, 10020, 10021, 10023, 10024, 10025, 10026, 10027, 10028, 10029, 10030, 10031,
  10032, 10033, 10036, 10037, 10038, 10039, 10040, 10041, 10042, 10043, 10044, 10045, 10049, 10050,
  10051, 10052, 10053, 10054, 10055, 10056, 10057, 10058, 10059, 10061, 10062, 10063, 10064, 10065,
  10066, 10067, 10068, 10069, 10070, 10071, 10072, 10073, 10076, 10077, 10078, 10079, 10080, 10081,
  10082, 10083, 10084, 10085, 10086, 10088, 10089, 10090, 10091, 10092, 10093, 10094, 10095, 10096,
  10097, 10098, 10099, 10100, 10101, 10102, 10103, 10104, 10105, 10106, 10107, 10108, 10109, 10110,
  10111, 10112, 10113, 10114, 10115, 10116, 10117, 10118, 10119, 10120, 10121,
  11001, 11002, 11003, 11004, 11005, 11006, 11007, 11008, 11009, 11010, 11011, 11012, 11013, 11014,
  11015, 11016, 11017, 11018, 11019, 11020, 11021, 11022, 11023, 11024, 11025, 11026, 11027, 11028,
  11029, 11030, 11031, 11032, 11033, 11034, 11035, 11036, 11037, 11038, 11039, 11040, 11041, 11042,
  11043, 11044, 11045, 11046, 11047, 11048, 11049, 11050, 11051, 11052, 11053, 11054, 11055, 11056,
  11057, 11058, 11059, 11060, 11061, 11062, 11063, 11064, 11065, 11066, 11067, 11068, 11069, 11070,
  11071, 11072, 11073, 11074, 11075, 11076, 11077, 11078, 11079, 11080, 11081, 11082, 11083, 11084,
  11085, 11086, 11087, 11088, 11089, 11090, 11091, 11092, 11093, 11094, 11095, 11096, 11097, 11100,
  11102, 11103, 11104, 11105, 11106, 11107
);

-- Debe quedar igual que antes del cambio: B 308, A 91, AB 51, NULL 16.
SELECT coalesce(quote_literal(turn), 'NULL') AS turno, count(*) AS tareas
  FROM works4cdp_task
 GROUP BY turn
 ORDER BY count(*) DESC;

COMMIT;
