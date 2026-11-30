"""ESCRITURA: pasa a ambos turnos las plantillas preventivas que están en turno de noche,
salvo las del sistema Analizadores, que se quedan en noche.

Alcance medido con qa/probe_turno_noche.sql el 2026-11-30 sobre mydb:

    works4cdp_task.turn:  'B' = 308   'A' = 91   'AB' = 51   NULL = 16   (total 466)

    de los 308 de noche:  DCS 275  +  Redes 3  =  278 se cambian a 'AB'
                          Analizadores 30                 se quedan en 'B'
                          sin sistema 0

No hay ninguna fila en 'N' ni en 'DN' en esta tabla, así que el único cambio es 'B' -> 'AB'.
El mapeo igual contempla 'N' -> 'DN' por si aparece una cargada a mano con la otra notación: las
dos notaciones se leen igual en la vista semanal y en el calendario mensual.

QUÉ NO TOCA:
- works4cdp_correctivetask.turno (las correctivas; 4 en 'B' y 3 en 'N'). Es otra columna y otro
  criterio: una correctiva es el parte de un incidente puntual, no una planificación.
- works4cdp_calendar.turn (el turno de la CUADRILLA: quién trabaja ese día). Son 708 'A', 692 'B'
  y 1054 'x' de descanso. Cambiarlo movería el personal, no las tareas.
- works4cdp_assayspsi.turn (turno en que se hizo el granulométrico).
- Las tareas de noche sin equipo asignado (y por lo tanto sin sistema): hoy son 0, pero si
  apareciera una se informa y NO se cambia, porque no hay forma de saber si es de Analizadores.

OJO, EFECTO SOBRE EL HISTORIAL: works4cdp_taskp no tiene columna de turno. La vista semanal lo
resuelve al vuelo con Coalesce('task__turn', 'corrective_task__turno', 'C'), así que este cambio
reescribe el turno que se muestra en TODAS las órdenes de esas plantillas, incluidas las ya
reportadas como realizadas. No existe forma de cambiarlo solo de ahora en adelante sin agregarle
la columna a TaskP.

Es idempotente: una tarea que ya está en 'AB' no entra en la selección.

CÓMO SE USA. Primero en seco, que no escribe nada y lista lo que haría:

    docker exec -i django_backend python manage.py shell < qa/cambiar_turno_noche_a_ambos.py

y después, para aplicarlo de verdad:

    docker exec -i -e APLICAR=1 django_backend python manage.py shell < qa/cambiar_turno_noche_a_ambos.py

PARA DESHACER: la corrida real imprime al final el UPDATE exacto, con los ids que tocó. Se usa ese
y no uno escrito a mano: revertir a ciegas todos los 'AB' pisaría las 51 plantillas que ya estaban
en ambos turnos desde antes.
"""
import os
from collections import Counter, defaultdict

from django.db import transaction

from works4cdp.models import Task

# Cómo se traduce cada notación de noche a su equivalente de ambos turnos.
EQUIVALENTE = {'B': 'AB', 'N': 'DN'}

# El sistema exceptuado. Se compara por nombre normalizado y no por id (hoy es el 5) para que el
# script siga siendo legible si algún día cambia el id.
SISTEMA_EXCEPTUADO = 'analiz'

APLICAR = os.getenv('APLICAR') == '1'


def normalizar(turno):
    return (turno or '').strip().upper()


# Una sola consulta con la jerarquía resuelta; son menos de 500 plantillas.
todas = Task.objects.select_related('equipment__system', 'task_catalog').all()

a_cambiar = []        # [(tarea, turno_nuevo)]
exceptuadas = []      # del sistema Analizadores
sin_sistema = []      # sin equipo asignado: no se tocan

for tarea in todas:
    turno = normalizar(tarea.turn)
    if turno not in EQUIVALENTE:
        continue

    equipo = tarea.equipment
    sistema = equipo.system if equipo else None

    if sistema is None:
        sin_sistema.append(tarea)
    elif SISTEMA_EXCEPTUADO in (sistema.name or '').lower():
        exceptuadas.append(tarea)
    else:
        a_cambiar.append((tarea, EQUIVALENTE[turno]))

# --- INFORME ---
print()
print('MODO: ' + ('APLICAR (se escribe en la base)' if APLICAR else 'SIMULACIÓN (no escribe nada)'))
print()

distribucion = Counter(normalizar(t.turn) or 'NULL' for t in todas)
print('turno actual de las plantillas:')
for valor, cuenta in distribucion.most_common():
    print(f'  {valor:>4}  {cuenta:>4}')
print()

por_sistema = defaultdict(Counter)
for tarea, nuevo in a_cambiar:
    por_sistema[tarea.equipment.system.name][f'{normalizar(tarea.turn)} -> {nuevo}'] += 1

print('a cambiar, por sistema:')
for sistema in sorted(por_sistema):
    for cambio, cuenta in sorted(por_sistema[sistema].items()):
        print(f'  {sistema:<16} {cambio:<12} {cuenta:>4}')
print(f'  {"TOTAL":<16} {"":<12} {len(a_cambiar):>4}')
print()

print(f'se quedan en noche por ser del sistema Analizadores: {len(exceptuadas)}')
if exceptuadas:
    ids = ', '.join(str(t.id) for t in exceptuadas)
    print(f'  ids: {ids}')
print()

if sin_sistema:
    print(f'ATENCIÓN: {len(sin_sistema)} tarea(s) de noche sin equipo asignado. NO se tocan,')
    print('porque sin sistema no se puede saber si son de Analizadores. Revisarlas a mano:')
    for tarea in sin_sistema:
        print(f'  id {tarea.id}: {tarea.description or tarea.task_catalog}')
    print()

if not a_cambiar:
    print('No hay nada que cambiar. (¿Ya se corrió antes?)')
    raise SystemExit

# --- ESCRITURA ---
if not APLICAR:
    print('No se escribió nada. Para aplicarlo, repetir el comando con  -e APLICAR=1')
    raise SystemExit

# El undo se arma ANTES de escribir, agrupando por el valor que cada tarea tenía.
previos = defaultdict(list)
for tarea, _ in a_cambiar:
    previos[normalizar(tarea.turn)].append(tarea.id)

with transaction.atomic():
    for tarea, nuevo in a_cambiar:
        tarea.turn = nuevo
    Task.objects.bulk_update([t for t, _ in a_cambiar], ['turn'])

print(f'actualizadas: {len(a_cambiar)} plantillas')
print()

# --- VERIFICACIÓN DESPUÉS DE ESCRIBIR ---
print('turno de las plantillas después del cambio:')
despues = Counter(normalizar(t) or 'NULL' for t in Task.objects.values_list('turn', flat=True))
for valor, cuenta in despues.most_common():
    print(f'  {valor:>4}  {cuenta:>4}')
print()

quedan = [t for t in Task.objects.select_related('equipment__system')
          if normalizar(t.turn) in EQUIVALENTE]
fuera_de_analizadores = [
    t for t in quedan
    if t.equipment and t.equipment.system
    and SISTEMA_EXCEPTUADO not in (t.equipment.system.name or '').lower()
]
print(f'siguen en noche: {len(quedan)}  '
      f'(fuera del sistema Analizadores deberían ser 0, son {len(fuera_de_analizadores)})')
print()

print('--- PARA DESHACER ESTE CAMBIO, correr este SQL: ---')
for valor, ids in sorted(previos.items()):
    lista = ', '.join(str(i) for i in sorted(ids))
    print(f"UPDATE works4cdp_task SET turn = '{valor}' WHERE id IN ({lista});")
print('--- fin del undo ---')
