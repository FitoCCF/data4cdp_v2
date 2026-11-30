"""Programación en el calendario de una tarea correctiva.

Por qué existe: los dos calendarios (semanal y mensual) leen `works4cdp_taskp`, no
`works4cdp_correctivetask`. Una correctiva sin instancias de TaskP es invisible para ellos, y hasta
ahora NADA las creaba: no había señal, ni comando, ni servicio, y la pantalla de Tareas Programadas
tampoco permite elegir una correctiva. Resultado medido: 51 correctivas cargadas y nunca vistas en
ningún calendario.

Lo que lo hace posible es `CorrectiveTask.completion_date`: con la fecha de reporte (el inicio) y la
de término, el rango de días es un dato del propio registro y no hay que adivinar nada.

Reglas:
  - Una instancia de TaskP por cada día entre `creation_date` y `completion_date`, inclusive.
  - Sin fecha de término (correctiva abierta): se asegura que exista el día del reporte, para que la
    tarea se vea desde que se reportó, y NO SE BORRA NINGÚN OTRO DÍA. Sin término no se sabe hasta
    cuándo va el trabajo; no quiere decir que dure un día.
    Esto no es un detalle: la primera versión sí podaba, y al guardar desde la interfaz las 39
    correctivas de la parada de planta que no tenían término pasaron de 4 días a 1, borrando 117
    órdenes de trabajo que estaban bien programadas.
  - Con las dos fechas cargadas sí se sincroniza el rango completo: se agregan los días que faltan y
    se quitan los que sobran, pero SOLO si están en P. Un día ya marcado R es trabajo reportado y no
    se toca nunca; uno en D tampoco, porque lo deshabilitó alguien a propósito.
  - Las instancias nacen en P, con la prioridad de la correctiva, sin cuadrilla asignada y sin
    `TaskGroupAssignment`, que es como están las que ya existían.
"""
from __future__ import annotations

import logging
from typing import Dict, List

from django.db import transaction

from works4cdp.models import CorrectiveTask, Estado, TaskP, estado_es_pendiente
from works4cdp.services.calendario import campos_de_fecha, dias_del_rango

logger = logging.getLogger(__name__)

# Tope de días que se programan de una vez. Una correctiva que durase más de un año es un error de
# carga (un año mal tecleado), y sin tope generaría miles de filas.
MAX_DIAS = 366


class RangoDemasiadoLargo(ValueError):
    """El rango entre reporte y término supera MAX_DIAS."""


def dias_a_programar(correctiva: CorrectiveTask) -> List:
    """Días que le corresponden a una correctiva según sus dos fechas."""
    if correctiva.creation_date is None:
        return []
    if correctiva.completion_date is None:
        return [correctiva.creation_date]  # abierta: solo el día del reporte
    dias = dias_del_rango(correctiva.creation_date, correctiva.completion_date)
    if len(dias) > MAX_DIAS:
        raise RangoDemasiadoLargo(
            f'El rango del {correctiva.creation_date} al {correctiva.completion_date} son '
            f'{len(dias)} días. El máximo que se programa de una vez es {MAX_DIAS}.'
        )
    return dias


def _estado_pendiente() -> Estado | None:
    """El Estado 'P'. Se busca por nombre para no quedar atado a que siga siendo el id 2."""
    return next((e for e in Estado.objects.all() if estado_es_pendiente(e.estado_nombre)), None)


@transaction.atomic
def sincronizar_instancias(correctiva: CorrectiveTask) -> Dict[str, list]:
    """Deja las instancias de TaskP de esta correctiva igual al rango de sus fechas.

    Devuelve {'creadas': [...], 'borradas': [...], 'conservadas': [...]} con ids y fechas, donde
    'conservadas' son los días fuera del rango que NO se borraron por no estar en P.
    """
    dias = dias_a_programar(correctiva)
    esperados = set(dias)
    # Solo se poda cuando el rango está definido por las dos fechas.
    podar = correctiva.completion_date is not None

    existentes = list(
        TaskP.objects.select_for_update()
        .select_related('estado')
        .filter(corrective_task=correctiva)
    )
    por_fecha = {t.date: t for t in existentes}

    creadas, borradas, conservadas = [], [], []

    pendiente = _estado_pendiente()
    if pendiente is None:
        # Sin estado P no se puede crear nada; no es motivo para abortar el guardado del parte.
        logger.warning("No existe un Estado 'P': no se programan las instancias de la correctiva %s",
                       correctiva.id)
    else:
        for dia in dias:
            if dia in por_fecha:
                continue
            instancia = TaskP.objects.create(
                corrective_task=correctiva,
                task=None,
                estado=pendiente,
                priority=correctiva.priority,
                group=None,
                **campos_de_fecha(dia),
            )
            creadas.append({'id': instancia.id, 'date': dia})

    # Días que ya no están en el rango (la fecha se corrigió o se acortó el trabajo).
    for instancia in existentes:
        if instancia.date in esperados or not podar:
            continue
        if estado_es_pendiente(instancia.estado.estado_nombre):
            borradas.append({'id': instancia.id, 'date': instancia.date})
            instancia.delete()
        else:
            # R (trabajo reportado) o D (deshabilitada a mano): queda, y se informa.
            conservadas.append({'id': instancia.id, 'date': instancia.date,
                                'estado': instancia.estado.estado_nombre})

    resumen = {'creadas': creadas, 'borradas': borradas, 'conservadas': conservadas}
    if creadas or borradas or conservadas:
        logger.info("Correctiva %s programada del %s al %s: %s",
                    correctiva.id, correctiva.creation_date, correctiva.completion_date, resumen)
    return resumen
