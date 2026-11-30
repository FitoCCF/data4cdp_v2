"""ESCRITURA: repone los días 18, 19 y 20 de las correctivas de la parada de planta.

Qué pasó: la primera versión de works4cdp.services.correctivas.sincronizar_instancias trataba una
correctiva SIN fecha de término como "dura un día". Al guardarlas desde la interfaz, las de la
parada de planta —que estaban programadas del 17 al 20 pero nunca tuvieron fecha de término, porque
el campo no existía cuando se cargaron— perdieron los días 18, 19 y 20.

Ya está corregido: sin fecha de término la sincronización no borra nada. Esto repone lo borrado.

Alcance: correctivas 34 a 80, sin fecha de término y con fecha de reporte 2026-11-17. NO toca las
que fueron editadas con fechas reales, ni las de junio, ni las nuevas.
No modifica `completion_date`: deja los registros como estaban antes del borrado.

Es idempotente: solo crea los días que falten.

PARA DESHACER (vuelve a dejar solo el día del reporte):
    DELETE FROM works4cdp_taskp
     WHERE corrective_task_id BETWEEN 34 AND 80
       AND date BETWEEN DATE '2026-11-18' AND DATE '2026-11-20'
       AND estado_id = 2;

Uso:
    docker exec -i django_backend python manage.py shell < qa/restaurar_dias_parada.py
"""
import datetime

from works4cdp.models import CorrectiveTask, Estado, TaskP, estado_es_pendiente
from works4cdp.services.calendario import campos_de_fecha

DIAS = [datetime.date(2026, 11, d) for d in (17, 18, 19, 20)]

pendiente = next(e for e in Estado.objects.all() if estado_es_pendiente(e.estado_nombre))

objetivo = CorrectiveTask.objects.filter(
    id__gte=34, id__lte=80,
    completion_date__isnull=True,
    creation_date=datetime.date(2026, 11, 17),
).order_by('id')

print(f'correctivas a reponer: {objetivo.count()}')
print(f'{"id":>4}  dias antes  dias despues  creadas')
print('-' * 42)

total = 0
for correctiva in objetivo:
    existentes = {t.date for t in TaskP.objects.filter(corrective_task=correctiva)}
    creadas = 0
    for dia in DIAS:
        if dia in existentes:
            continue
        TaskP.objects.create(
            corrective_task=correctiva, task=None, estado=pendiente,
            priority=correctiva.priority, group=None, **campos_de_fecha(dia),
        )
        creadas += 1
    total += creadas
    despues = TaskP.objects.filter(corrective_task=correctiva).count()
    print(f'{correctiva.id:>4}  {len(existentes):>10}  {despues:>12}  {creadas:>7}')

print('-' * 42)
print(f'instancias repuestas: {total}')

en_rango = TaskP.objects.filter(
    corrective_task__isnull=False,
    date__gte=datetime.date(2026, 11, 16), date__lte=datetime.date(2026, 11, 22),
).count()
print(f'ordenes de correctivas del 16 al 22: {en_rango}')
