"""Campos de calendario de una tarea programada (works4cdp_taskp).

La fecha está desnormalizada en cuatro columnas: `date`, `day` (nombre del día en castellano),
`week` y `year`. Las vistas semanal y mensual consultan por `week` + `year`, así que una fila con la
fecha bien y la semana mal se ve el día equivocado, o no se ve.

`week` NO es la semana ISO: es un contador corrido desde 1963.

    week = (año ISO − 1963) × 52 + 6 + semana ISO

Es la misma fórmula que ya usaban el frontend (`utils/fechaTaskp.js`,
`MonthlyCalendarView.getExtendedWeek`) y el script suelto `backend/taskp.py`. Comprobada contra las
7480 filas que ya existen: 2026 ISO 47 -> 3329, ISO 46 -> 3328, 2025 ISO 1 -> 3231.

`year` es el año del CALENDARIO de la fecha, no el año ISO. Se midió en la base: las filas del 28 al
31 de diciembre de 2026 tienen year 2026 y week 3335, y las del 1 al 3 de enero de 2027 tienen year
2027 con la misma week 3335. Esa colisión es un problema conocido de la numeración (la fórmula asume
52 semanas por año y 2026 tiene 53), pero acá se respeta lo que hay para no partir la convención.
"""
from __future__ import annotations

import datetime

# Índice 0 = lunes, como datetime.date.weekday().
DIAS_ES = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']

# Desfase de la numeración de semanas y año base, tal como están en los datos.
ANIO_BASE = 1963
SEMANAS_POR_ANIO = 52
DESFASE = 6


def nombre_dia(fecha: datetime.date) -> str:
    """Nombre del día en castellano, como lo guarda la columna `day`."""
    return DIAS_ES[fecha.weekday()]


def semana_extendida(fecha: datetime.date) -> int:
    """Contador de semana corrido desde 1963, que es lo que guarda `week`."""
    anio_iso, semana_iso, _ = fecha.isocalendar()
    return semana_iso + DESFASE + (anio_iso - ANIO_BASE) * SEMANAS_POR_ANIO


def campos_de_fecha(fecha: datetime.date) -> dict:
    """Los cuatro campos de calendario que van juntos en una fila de TaskP."""
    return {
        'date': fecha,
        'day': nombre_dia(fecha),
        'week': semana_extendida(fecha),
        'year': fecha.year,
    }


def dias_del_rango(desde: datetime.date, hasta: datetime.date) -> list[datetime.date]:
    """Todos los días entre dos fechas, inclusive. Lista vacía si el rango está al revés."""
    if desde is None or hasta is None or hasta < desde:
        return []
    return [desde + datetime.timedelta(days=i) for i in range((hasta - desde).days + 1)]
