// Campos de fecha de una tarea programada (works4cdp_taskp).
//
// En la tabla la fecha está desnormalizada en cuatro columnas: `date`, `day` (nombre del día en
// castellano), `week` y `year`. Si se cambia la fecha planificada hay que recalcular las otras tres,
// porque la vista semanal y la mensual consultan por `week` + `year` (/weekly-tasks/?week=&year=):
// una tarea con la fecha nueva y la semana vieja se vería el día equivocado, o no se vería.
//
// La numeración de `week` NO es la semana ISO: es un contador corrido desde 1963, el mismo que ya
// usaban MonthlyCalendarView.getExtendedWeek y WeeklyTasksView.getDatesOfWeek.
//     week = (año ISO − 1963) × 52 + 6 + semana ISO
// Comprobado contra la base: 2026 ISO 47 -> 3329, ISO 46 -> 3328, 2025 ISO 1 -> 3231.

export const DIAS_ES = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo'];

// Fecha 'YYYY-MM-DD' -> Date local, sin pasar por UTC (new Date('2026-11-17') da el día anterior
// en husos negativos, que es el nuestro).
export function parseFechaLocal(texto) {
  if (!texto) return null;
  if (texto instanceof Date) return isNaN(texto.getTime()) ? null : texto;
  const partes = String(texto).slice(0, 10).split('-');
  if (partes.length !== 3) return null;
  const [anio, mes, dia] = partes.map(Number);
  if (!anio || !mes || !dia) return null;
  const fecha = new Date(anio, mes - 1, dia);
  return isNaN(fecha.getTime()) ? null : fecha;
}

// Nombre del día en castellano, como lo guarda la columna `day`.
export function nombreDiaEs(fecha) {
  const d = parseFechaLocal(fecha);
  if (!d) return '';
  return DIAS_ES[(d.getDay() + 6) % 7]; // getDay(): 0 = domingo
}

// Semana ISO y año ISO de una fecha (el jueves de la semana define el año ISO).
function isoSemanaYAnio(fecha) {
  const objetivo = new Date(fecha.valueOf());
  const diaNr = (fecha.getDay() + 6) % 7;
  objetivo.setDate(objetivo.getDate() - diaNr + 3); // jueves de esta semana
  const primerJueves = objetivo.valueOf();
  objetivo.setMonth(0, 1);
  if (objetivo.getDay() !== 4) {
    objetivo.setMonth(0, 1 + ((4 - objetivo.getDay()) + 7) % 7);
  }
  return {
    semana: 1 + Math.ceil((primerJueves - objetivo) / 604800000),
    anio: objetivo.getFullYear(),
  };
}

// Contador de semana corrido desde 1963, que es lo que guarda works4cdp_taskp.week.
export function semanaExtendida(fecha) {
  const d = parseFechaLocal(fecha);
  if (!d) return null;
  const { semana, anio } = isoSemanaYAnio(d);
  return semana + 6 + (anio - 1963) * 52;
}

// Los cuatro campos que van juntos en el PUT de una tarea programada.
// `year` es el año del calendario de la fecha, que es lo que guardan las filas existentes.
export function camposDeFecha(fecha) {
  const d = parseFechaLocal(fecha);
  if (!d) return null;
  const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  return {
    date: iso,
    day: nombreDiaEs(d),
    week: semanaExtendida(d),
    year: d.getFullYear(),
  };
}
