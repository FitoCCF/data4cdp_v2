// Resumen de la descripción de una tarea y traducción del turno.
//
// Las descripciones son muy desparejas: en la semana del 16 al 22 de noviembre de 2026, 60 de las
// 159 tareas tienen menos de 30 caracteres ("Llenar data OCL") y las correctivas llegan a 473,
// escritas por cláusulas ("Automatización, control y comunicaciones, modificación del PLC...").
//
// El resumen corta en el ÚLTIMO separador fuerte (. ; : ,) que entre en el límite, que es donde
// termina una idea. Si el primer separador deja un trozo demasiado corto para entenderse se ignora:
// sin esa regla, las diez tareas que empiezan con "Sección N° 05:" se resumían todas igual y no se
// distinguían entre sí. Si no hay separador, corta en el último espacio para no partir una palabra.

export const LIMITE_RESUMEN = 100;
const MIN_UTIL = 30;

export function resumirTarea(texto, limite = LIMITE_RESUMEN) {
  const t = String(texto ?? '').replace(/\s+/g, ' ').trim();
  if (t.length <= limite) return { texto: t, recortado: false, largo: t.length };

  const zona = t.slice(0, limite + 1);
  let corte = -1;
  for (const m of zona.matchAll(/[.;:,](\s|$)/g)) {
    if (m.index >= MIN_UTIL) corte = m.index; // queda el último que sirva
  }
  if (corte === -1) {
    const espacio = zona.lastIndexOf(' ');
    corte = espacio > MIN_UTIL ? espacio : limite;
  }
  return { texto: t.slice(0, corte).trim() + '…', recortado: true, largo: t.length };
}

// El turno se guarda con las letras del calendario de cuadrillas y se muestra con las del turno de
// trabajo, igual que en la vista semanal y en la mensual. D, N y DN ya vienen así en la base.
const TURNOS = { A: 'D', B: 'N', AB: 'DN' };

export function turnoVisible(turno) {
  const t = String(turno ?? '').trim().toUpperCase();
  return TURNOS[t] ?? t;
}
