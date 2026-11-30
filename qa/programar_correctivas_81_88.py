"""ESCRITURA: programa en el calendario las correctivas que quedaron sin instancias de TaskP.

Por qué: hasta ahora nada creaba las ocurrencias programadas de una correctiva, así que las
cargadas desde el modal no aparecían ni en el calendario semanal ni en el mensual. Ya está resuelto
para las nuevas (works4cdp.services.correctivas.sincronizar_instancias, enganchado en
CorrectiveTaskViewSet), pero las que se cargaron antes del arreglo siguen sin días.

Qué hace: corre el mismo servicio que usa la API sobre las correctivas indicadas. Es idempotente:
no duplica los días que ya existan.

Alcance por defecto: ids 81 a 88, las ocho cargadas con el modal nuevo. NO toca las cuatro de junio
(ids 30 a 33), que se dejaron sin programar a propósito.

Uso:
    docker exec -i django_backend python manage.py shell < qa/programar_correctivas_81_88.py
"""
from works4cdp.models import CorrectiveTask, TaskP
from works4cdp.services.correctivas import sincronizar_instancias

IDS = range(81, 89)

print(f'{"id":>4}  {"reporte":10}  {"termino":10}  {"dias":>4}  creadas')
print('-' * 50)

total = 0
for correctiva in CorrectiveTask.objects.filter(id__in=IDS).order_by('id'):
    resumen = sincronizar_instancias(correctiva)
    creadas = len(resumen['creadas'])
    total += creadas
    print(f'{correctiva.id:>4}  {str(correctiva.creation_date):10}  '
          f'{str(correctiva.completion_date or "-"):10}  '
          f'{TaskP.objects.filter(corrective_task=correctiva).count():>4}  {creadas}')

print('-' * 50)
print(f'instancias creadas: {total}')

sin_programar = [
    c.id for c in CorrectiveTask.objects.all()
    if not TaskP.objects.filter(corrective_task=c).exists()
]
print(f'correctivas que siguen sin programar: {sorted(sin_programar)}')
