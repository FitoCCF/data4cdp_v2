"""Sincronización de los analizadores PSI hacia works4cdp_assayspsi.

Es el equivalente de clb_syncer (Couriers) para los PSI, y sigue el mismo patrón: un cliente HTTP
con timeout y reintentos, un transformador que valida cada campo, y un servicio que inserta solo lo
que falta.

NO se usa SSH. El PSI de Molienda C1 (192.168.59.101) tiene abiertos el 22 (ssh), el 80 (su web),
el 502 (Modbus) y el **8082**, donde corre el servicio `psi2dcs` — el mismo que ya se había
encontrado en el PSI de Molienda C2. Ese servicio expone `GET /api/data` sin autenticación, así que
no hace falta ninguna credencial: el analizador se consulta como se consulta un Courier.

Respuesta de /api/data (medido el 2026-11-12 en el PSI de Molienda C1):

    {"status": ..., "count": 100, "data": [
        {"fecha": "2026.11.10", "hora": "10:33:10", "id": 1678, "linea": 1,
         "promedio": "303.30", "desviacion": "128.58", "densidad": 1.7392592,
         "solidos_pct": 37.43, "m48": 3.73, "m65": 10.86, "m100": 23.49,
         "m150": 31.81, "m200": 39.67, "p80": 147.33}, ...]}

Son los **últimos 100 registros** (un buffer que rota; en la medición iban del id 1579 al 1678,
del 19/09 al 10/11), ordenados del más nuevo al más viejo. No admite filtrar por fecha: se trae
todo y se filtra acá.

Mapeo al modelo. Los campos del analizador caen justo en el bloque "DATOS PSI AL TOMAR MUESTRA" del
formato CON-PSG-CPR-FM.003; las columnas de peso y las del laboratorio las llena el operador:

    id          -> instance        promedio    -> aAvg       m48  -> aP48
    fecha       -> date            desviacion  -> aSD        m65  -> aP65
    hora        -> time            densidad    -> aDensity   m100 -> aP100
    linea       -> sample (tag Ln) solidos_pct -> aSol       m150 -> aP150
                                   p80         -> P80        m200 -> aP200

La línea se resuelve por el tag de la muestra: la API manda `linea: 1|2|3` y el equipo 3 tiene las
muestras L1, L2 y L3 (Alimentación Rougher 5, 3 y 4). No se inventa ninguna muestra: si falta la
que corresponde, ese registro se informa como omitido.
"""
from __future__ import annotations

import logging
import os
from datetime import date as Date, datetime, time as Time
from typing import Any, Dict, List, Optional

import requests
from django.conf import settings
from django.db import transaction
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from works4cdp.models import AssaysPsi, Equipment, Sample

logger = logging.getLogger(__name__)

# Puerto y ruta del servicio psi2dcs que corre en los analizadores.
API_PORT = 8082
API_ENDPOINT = '/api/data'

# IP de cada PSI, por id de equipo. Se puede sobreescribir por entorno (PSI_IP_<id>) para no tener
# que tocar el código si cambia una dirección.
PSI_EQUIPMENT_IP_MAP: Dict[int, str] = {
    3: '192.168.59.101',   # PSI Molienda C1
}


def ip_de_equipo(equipment_id: int) -> Optional[str]:
    """IP del PSI, con la variable de entorno PSI_IP_<id> ganando sobre el valor del código."""
    por_entorno = os.getenv(f'PSI_IP_{int(equipment_id)}')
    if por_entorno:
        return por_entorno.strip()
    mapa = getattr(settings, 'PSI_EQUIPMENT_IP_MAP', None) or PSI_EQUIPMENT_IP_MAP
    return mapa.get(int(equipment_id))


class PsiNoConfigurado(ValueError):
    """Se pidió sincronizar un equipo que no tiene IP de PSI conocida."""


class PsiClient:
    """Cliente HTTP del servicio psi2dcs. Solo hace GET; nunca escribe en el analizador."""

    def __init__(self, ip: str, port: int = API_PORT, timeout: int = 8):
        self.ip = ip
        self.port = port
        self.timeout = timeout
        self.base_url = f'http://{ip}:{port}{API_ENDPOINT}'
        self.session = self._build_session()

    def _build_session(self) -> requests.Session:
        session = requests.Session()
        # Dos reintentos con backoff: la red de planta tiene cortes breves.
        reintentos = Retry(total=2, backoff_factor=0.3,
                           status_forcelist=[500, 502, 503, 504], allowed_methods=['GET'])
        adaptador = HTTPAdapter(max_retries=reintentos)
        session.mount('http://', adaptador)
        session.mount('https://', adaptador)
        return session

    def fetch(self) -> List[Dict[str, Any]]:
        """Los últimos registros del analizador. Lista vacía si no responde (igual que el Courier:
        que el equipo esté apagado no puede romper la pantalla)."""
        try:
            respuesta = self.session.get(self.base_url, timeout=self.timeout)
            respuesta.raise_for_status()
            cuerpo = respuesta.json()
        except (requests.RequestException, ValueError) as exc:
            logger.warning('El PSI %s no respondió o devolvió algo que no es JSON: %s', self.ip, exc)
            return []
        datos = cuerpo.get('data') if isinstance(cuerpo, dict) else cuerpo
        return datos if isinstance(datos, list) else []


class PsiTransformer:
    """Convierte un registro del analizador en campos del modelo. Nada se da por bueno."""

    # Granulometría del analizador: clave de la API -> campo del modelo.
    MALLAS = {'m48': 'aP48', 'm65': 'aP65', 'm100': 'aP100', 'm150': 'aP150', 'm200': 'aP200'}

    @staticmethod
    def parse_date(texto: Any) -> Optional[Date]:
        """'2026.11.10' y algunas variantes. None si no se entiende."""
        if isinstance(texto, Date):
            return texto
        for formato in ('%Y.%m.%d', '%Y-%m-%d', '%d.%m.%Y', '%d/%m/%Y', '%Y/%m/%d'):
            try:
                return datetime.strptime(str(texto).strip(), formato).date()
            except (ValueError, TypeError):
                continue
        return None

    @staticmethod
    def parse_time(texto: Any) -> Optional[Time]:
        """'10:33:10'. Se toleran los espacios que mete el PSI de C2 ('06: 7:42')."""
        if isinstance(texto, Time):
            return texto
        limpio = str(texto).replace(' ', '0').strip()
        for formato in ('%H:%M:%S', '%H:%M'):
            try:
                return datetime.strptime(limpio, formato).time()
            except (ValueError, TypeError):
                continue
        return None

    @staticmethod
    def parse_float(valor: Any) -> Optional[float]:
        """La API mezcla números y textos ('promedio' y 'desviacion' vienen como cadena)."""
        if valor is None or valor == '':
            return None
        try:
            return float(str(valor).replace(',', '.'))
        except (TypeError, ValueError):
            return None

    @classmethod
    def to_fields(cls, registro: Dict[str, Any]) -> Dict[str, Any]:
        """Campos del modelo que salen del analizador. Los de peso y laboratorio no se tocan."""
        campos = {
            'instance': registro.get('id'),
            'date': cls.parse_date(registro.get('fecha')),
            'time': cls.parse_time(registro.get('hora')),
            'aAvg': cls.parse_float(registro.get('promedio')),
            'aSD': cls.parse_float(registro.get('desviacion')),
            'aDensity': cls.parse_float(registro.get('densidad')),
            'aSol': cls.parse_float(registro.get('solidos_pct')),
            'P80': cls.parse_float(registro.get('p80')),
        }
        for clave, campo in cls.MALLAS.items():
            campos[campo] = cls.parse_float(registro.get(clave))
        return campos


class PsiSyncService:
    """Trae los registros del analizador y guarda los que todavía no están."""

    @staticmethod
    def _muestras_por_linea(equipment_id: int) -> Dict[int, Sample]:
        """Muestras del equipo indexadas por el número de línea de su tag ('L1' -> 1)."""
        por_linea: Dict[int, Sample] = {}
        for muestra in Sample.objects.filter(equipment_id=equipment_id):
            tag = (muestra.tag or '').strip().upper()
            if tag.startswith('L') and tag[1:].isdigit():
                por_linea[int(tag[1:])] = muestra
        return por_linea

    @classmethod
    @transaction.atomic
    def sync_equipment(cls, equipment_id: int, target_date: Optional[Date] = None) -> Dict[str, Any]:
        """Sincroniza un PSI. Si se da `target_date`, solo importa los registros de ese día.

        Nunca actualiza una fila existente: lo que el operador ya cargó a mano (pesos, laboratorio)
        no se pisa. Un registro se considera repetido si ya hay uno con la misma muestra, fecha y
        hora, o con la misma muestra e `instance` (el id del analizador).
        """
        equipo = Equipment.objects.filter(pk=equipment_id).first()
        if equipo is None:
            raise PsiNoConfigurado(f'No existe el equipo {equipment_id}.')

        ip = ip_de_equipo(equipment_id)
        if not ip:
            raise PsiNoConfigurado(
                f'El equipo {equipment_id} ({equipo.name} {equipo.description}) no tiene IP de PSI '
                f'configurada. Agréguela a PSI_EQUIPMENT_IP_MAP o defina PSI_IP_{equipment_id}.'
            )

        muestras = cls._muestras_por_linea(equipment_id)
        if not muestras:
            return {'ok': False, 'ip': ip, 'leidos': 0, 'insertados': 0, 'repetidos': 0,
                    'omitidos': 0, 'detalle': [],
                    'error': (f'{equipo.name} {equipo.description} no tiene muestras con tag L1, L2… '
                              f'Cree las muestras antes de sincronizar.')}

        registros = PsiClient(ip).fetch()
        if not registros:
            return {'ok': False, 'ip': ip, 'leidos': 0, 'insertados': 0, 'repetidos': 0,
                    'omitidos': 0, 'detalle': [],
                    'error': f'El analizador {ip} no respondió o no devolvió registros.'}

        # Lo que ya está guardado, para no traerlo dos veces.
        existentes = AssaysPsi.objects.filter(sample__equipment_id=equipment_id)
        if target_date:
            existentes = existentes.filter(date=target_date)
        claves = {(a.sample_id, a.date, a.time) for a in existentes}
        instancias = {(a.sample_id, a.instance) for a in existentes if a.instance is not None}

        insertados, repetidos, omitidos, detalle = 0, 0, 0, []
        nuevos: List[AssaysPsi] = []

        for registro in registros:
            campos = PsiTransformer.to_fields(registro)
            linea = registro.get('linea')
            muestra = muestras.get(linea)

            if muestra is None:
                omitidos += 1
                detalle.append(f"línea {linea}: el equipo no tiene una muestra con tag L{linea}")
                continue
            if campos['date'] is None or campos['time'] is None:
                omitidos += 1
                detalle.append(f"id {registro.get('id')}: fecha u hora ilegibles "
                               f"({registro.get('fecha')!r} {registro.get('hora')!r})")
                continue
            if target_date and campos['date'] != target_date:
                continue

            clave = (muestra.id, campos['date'], campos['time'])
            if clave in claves or (muestra.id, campos['instance']) in instancias:
                repetidos += 1
                continue

            claves.add(clave)
            if campos['instance'] is not None:
                instancias.add((muestra.id, campos['instance']))
            nuevos.append(AssaysPsi(sample=muestra, **campos))
            insertados += 1

        if nuevos:
            AssaysPsi.objects.bulk_create(nuevos)

        resumen = {
            'ok': True, 'ip': ip, 'equipo': f'{equipo.name} {equipo.description}'.strip(),
            'leidos': len(registros), 'insertados': insertados, 'repetidos': repetidos,
            'omitidos': omitidos, 'detalle': detalle[:10],
            'fecha': target_date.isoformat() if target_date else None,
        }
        logger.info('Sincronización del PSI %s: %s', ip, resumen)
        return resumen
