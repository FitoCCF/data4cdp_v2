"""
Punto único de cambio de estado de las tareas programadas (TaskP).

Por qué existe: el cambio de estado entraba por dos caminos distintos.
  - `WeeklyTaskView.post` hacía `TaskP.objects.filter(id=...).update(estado_id=...)`. Un `.update()`
    de queryset no ejecuta `Model.save()`, así que no disparaba señales, no llenaba
    `completion_date` y no tocaba `updated_at`. Y es justamente el camino por el que el operador
    marca las tareas en la vista semanal.
  - El PATCH del grid (`TaskPViewSet`) sí pasa por el serializer y por `save()`.

Centralizar acá deja una sola definición de "la tarea pasó a realizada", que es lo que después lee
el sincronizador hacia la lista de SharePoint que se edita desde Power Apps.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, Iterable, List

from django.db import transaction
from django.utils import timezone

from works4cdp.models import (
    Estado,
    TaskP,
    estado_es_deshabilitado,
    estado_es_pendiente,
    estado_es_realizado,
)

logger = logging.getLogger(__name__)

class EstadoInvalido(ValueError):
    """Se pidió un estado_id que no existe en works4cdp_estado."""


def es_realizado(estado: Estado) -> bool:
    """True si ese Estado es 'realizado'. La regla vive en models.estado_es_realizado."""
    return estado_es_realizado(estado.estado_nombre)


@transaction.atomic
def deshabilitar_hermanas_pendientes(tarea: TaskP) -> List[int]:
    """Al reportar una correctiva como realizada, deshabilita sus otras instancias pendientes.

    Por qué: una correctiva de parada de planta se agenda en varios días porque no se sabe cuál de
    ellos se va a usar (las 47 del 17 al 20 de noviembre de 2026 son el caso). Reportada en uno de
    esos días, los demás no se van a ejecutar: pasan a D en lugar de quedar pendientes para siempre
    y contar como atrasados.

    Se tocan las pendientes de CUALQUIER fecha, anterior o posterior, y no solo las de después. Si
    la tarea se hizo el 19, los días 17 y 18 tampoco se van a ejecutar ya.

    Una tarea que llevó VARIOS días se marca con un R por cada día trabajado: esta regla no estorba,
    porque pasar una instancia de D a R está permitido y lo único que mira es si está en P. Marcar
    el 18 y después el 19 deja 17=D, 18=R, 19=R, 20=D.
    Por eso los días anteriores NO pasan a R automáticamente: el sistema no puede saber en cuáles se
    trabajó, y ponerlos en R inventaría trabajo que nadie hizo. Lo marca el operador.

    Alcance a propósito acotado:
      - Solo instancias de correctivas. Una preventiva se repite por frecuencia y sus ocurrencias
        siguientes siguen siendo válidas después de hacer una.
      - Solo las que están en P. Una que ya está en R (otro día trabajado) no se pisa.

    Devuelve los ids que pasó a D.
    """
    if not tarea.corrective_task_id:
        return []

    deshabilitado = next(
        (e for e in Estado.objects.all() if estado_es_deshabilitado(e.estado_nombre)), None
    )
    if deshabilitado is None:
        # Sin estado D no se puede hacer nada; no es motivo para abortar el cambio de la tarea.
        logger.warning("No existe un Estado 'D' (deshabilitado): no se deshabilitan posteriores")
        return []

    hermanas = (TaskP.objects
                .select_for_update()
                .select_related('estado')
                .filter(corrective_task_id=tarea.corrective_task_id)
                .exclude(pk=tarea.pk))

    deshabilitadas = []
    for otra in hermanas:
        if otra.estado_id == deshabilitado.id:
            continue
        if not estado_es_pendiente(otra.estado.estado_nombre):
            continue
        otra.estado = deshabilitado
        otra.save(update_fields=['estado', 'updated_at'])
        deshabilitadas.append(otra.id)

    if deshabilitadas:
        logger.info(
            "Correctiva %s realizada el %s: %s instancia(s) pendiente(s) a D %s",
            tarea.corrective_task_id, tarea.date, len(deshabilitadas), deshabilitadas,
        )
    return deshabilitadas


def _normalizar(updates: Iterable[Dict[str, Any]]) -> List[Dict[str, int]]:
    """Valida la forma de cada item y convierte los ids a entero (llegan como texto del frontend)."""
    normalizados = []
    for item in updates:
        if not isinstance(item, dict) or 'id' not in item or 'estado_id' not in item:
            raise ValueError("Cada elemento requiere 'id' y 'estado_id'")
        try:
            normalizados.append({'id': int(item['id']), 'estado_id': int(item['estado_id'])})
        except (TypeError, ValueError):
            raise ValueError("'id' y 'estado_id' deben ser enteros")
    return normalizados


@transaction.atomic
def aplicar_cambios_estado(updates: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """Aplica cambios de estado en bloque. Todo o nada: se valida antes de escribir.

    Devuelve un resumen con las tareas que pasaron a R, que son las que el sincronizador tiene que
    publicar en la lista de SharePoint.
    """
    normalizados = _normalizar(updates)
    if not normalizados:
        return {'cambiadas': 0, 'sin_cambio': 0, 'no_encontradas': [], 'realizadas': []}

    # Un estado_id inexistente antes reventaba con 500 por violación de clave foránea.
    estados = Estado.objects.in_bulk()
    invalidos = sorted({i['estado_id'] for i in normalizados} - set(estados))
    if invalidos:
        raise EstadoInvalido(f"estado_id inexistente: {invalidos}")

    ids = [i['id'] for i in normalizados]
    # select_for_update evita que dos operadores marcando la misma semana se pisen entre sí.
    tareas = TaskP.objects.select_for_update().select_related('estado').in_bulk(ids)
    no_encontradas = sorted(set(ids) - set(tareas))

    cambiadas, sin_cambio, realizadas, deshabilitadas = 0, 0, [], []
    for item in normalizados:
        tarea = tareas.get(item['id'])
        if tarea is None:
            continue
        nuevo = estados[item['estado_id']]
        if tarea.estado_id == nuevo.id:
            sin_cambio += 1
            continue

        tarea.estado = nuevo
        campos = ['estado', 'updated_at']
        if es_realizado(nuevo):
            # En un P -> R real se registra el momento del cambio. Se sobrescribe a propósito:
            # si la tarea ya traía fecha de una marcación anterior que se deshizo, vale la nueva.
            tarea.completion_date = timezone.now()
            campos.append('completion_date')
            realizadas.append(tarea.id)
        # Al salir de R NO se borra completion_date: queda como señal de que esta tarea llegó a
        # reportarse realizada y de que ya existe (o debe existir) un item en la lista externa, que
        # hay que corregir al estado actual en vez de dejarlo desactualizado.
        tarea.save(update_fields=campos)
        cambiadas += 1

        # Una correctiva agendada varios días (parada de planta): al reportarse en uno, los demás
        # días pendientes ya no se van a ejecutar.
        if es_realizado(nuevo):
            deshabilitadas.extend(deshabilitar_hermanas_pendientes(tarea))

    resumen = {
        'cambiadas': cambiadas,
        'sin_cambio': sin_cambio,
        'no_encontradas': no_encontradas,
        'realizadas': realizadas,
        'deshabilitadas': deshabilitadas,
    }
    if no_encontradas:
        logger.warning("Cambio de estado con ids inexistentes: %s", no_encontradas)
    logger.info("Cambios de estado aplicados: %s", resumen)
    return resumen
