"""Pruebas de los servicios: sincronización con los Courier (clb_syncer, la red siempre se simula)
y cambio de estado de tareas programadas (taskp_status)."""
import datetime
from unittest import mock

import requests
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from works4cdp.models import (
    Assay, AssaysPsi, TaskP, estado_es_deshabilitado, estado_es_pendiente, estado_es_realizado,
)
from works4cdp.services.calendario import (
    campos_de_fecha, dias_del_rango, nombre_dia, semana_extendida,
)
from works4cdp.services.correctivas import RangoDemasiadoLargo, sincronizar_instancias
from works4cdp.services.psi_syncer import (
    PsiNoConfigurado, PsiSyncService, PsiTransformer, ip_de_equipo,
)
from works4cdp.services.clb_syncer import (
    AssaySyncService, AssayTransformer, CLBClient, assay_sort_key, natural_sort_key,
)
from works4cdp.services.taskp_status import (
    EstadoInvalido, aplicar_cambios_estado, deshabilitar_hermanas_pendientes,
)
from works4cdp.tests import factories as f


class AssayTransformerTests(SimpleTestCase):

    def test_clean_string(self):
        self.assertIsNone(AssayTransformer.clean_string(None))
        self.assertIsNone(AssayTransformer.clean_string('   '))
        self.assertIsNone(AssayTransformer.clean_string('n/a'))
        self.assertEqual(AssayTransformer.clean_string(' 12 '), '12')

    def test_parse_date_formatos_soportados(self):
        esperado = datetime.date(2026, 3, 4)
        for texto in ('04.03.2026', '2026-03-04', '04/03/2026', '2026/03/04'):
            self.assertEqual(AssayTransformer.parse_date(texto), esperado, texto)

    def test_parse_date_invalida(self):
        self.assertIsNone(AssayTransformer.parse_date('31.02.2026'))
        self.assertIsNone(AssayTransformer.parse_date('ayer'))

    def test_parse_time(self):
        self.assertEqual(AssayTransformer.parse_time('08:15:30'), datetime.time(8, 15, 30))
        self.assertEqual(AssayTransformer.parse_time('08:15'), datetime.time(8, 15))
        self.assertIsNone(AssayTransformer.parse_time('25:00'))

    def test_parse_int_redondea_y_tolera_basura(self):
        self.assertEqual(AssayTransformer.parse_int('12.0'), 12)
        self.assertEqual(AssayTransformer.parse_int('12.6'), 13)
        self.assertIsNone(AssayTransformer.parse_int('abc'))
        self.assertIsNone(AssayTransformer.parse_int(''))

    def test_parse_float_acepta_coma_decimal(self):
        self.assertEqual(AssayTransformer.parse_float('0,84'), 0.84)
        self.assertEqual(AssayTransformer.parse_float(1.5), 1.5)
        self.assertIsNone(AssayTransformer.parse_float('x'))

    def test_build_timestamp(self):
        ts = AssayTransformer.build_timestamp(datetime.date(2026, 1, 2), None)
        self.assertTrue(timezone.is_aware(ts))
        self.assertEqual(ts.time(), datetime.time(0, 0))
        self.assertIsNone(AssayTransformer.build_timestamp(None, datetime.time(1, 0)))


class SortKeyTests(SimpleTestCase):

    def test_orden_natural(self):
        tags = ['C_01_S10', 'C_01_S2', 'c_01_s01']
        self.assertEqual(sorted(tags, key=natural_sort_key), ['c_01_s01', 'C_01_S2', 'C_01_S10'])

    def test_assay_sort_key_tolera_muestra_hora_e_instancia_nulas(self):
        assay = Assay(sample=None, instance=None, time=None)
        self.assertEqual(assay_sort_key(assay), ([''], 0, datetime.time(0, 0)))


class CLBClientTests(SimpleTestCase):

    def test_modo_dev_devuelve_datos_simulados_sin_red(self):
        client = CLBClient('10.0.0.1', is_dev=True)
        with mock.patch.object(client.session, 'get') as get:
            rows = client.fetch_tag_entries('c_01_s01', target_date=datetime.date(2026, 1, 2))
        get.assert_not_called()
        self.assertEqual(rows[0]['date'], '02.01.2026')

    def test_error_de_red_devuelve_lista_vacia(self):
        client = CLBClient('10.0.0.1', is_dev=False)
        with mock.patch.object(client.session, 'get', side_effect=requests.ConnectionError('caído')):
            self.assertEqual(client.fetch_tag_entries('c_01_s01'), [])

    def test_lee_la_lista_por_tag_en_minusculas(self):
        client = CLBClient('10.0.0.1', is_dev=False)
        response = mock.Mock()
        response.json.return_value = {'c_01_s01': [{'n1fe': 1}]}
        with mock.patch.object(client.session, 'get', return_value=response) as get:
            self.assertEqual(client.fetch_tag_entries('C_01_S01'), [{'n1fe': 1}])
        self.assertIn('name=C_01_S01', get.call_args.args[0])


def courier_row(fecha='15.01.2026', hora='08:00:00', instancia=1, **lecturas):
    return {'date': fecha, 'hour': hora, 'instance': instancia, 'n1fe': '100', 'a2cu': '0,84', **lecturas}


class AssaySyncServiceTests(TestCase):

    def setUp(self):
        h = f.make_hierarchy(plant_tag='C1', plant_name='Concentradora 1')
        self.equipment = h['equipment']
        # Se reemplaza el mapa de IPs reales por uno de prueba y se restaura al terminar cada test.
        self.ip_map = {self.equipment.id: '10.0.0.1'}
        patcher = mock.patch.dict('works4cdp.services.clb_syncer.EQUIPMENT_IP_MAP', self.ip_map, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.s2 = f.make_sample(self.equipment, tag='C_01_S2')
        self.s10 = f.make_sample(self.equipment, tag='C_01_S10')
        self.fecha = datetime.date(2026, 1, 15)

    def sync(self, rows_by_tag):
        fake = lambda tag, target_date=None: rows_by_tag.get(tag, [])
        with mock.patch.object(CLBClient, 'fetch_tag_entries', side_effect=fake):
            return AssaySyncService.sync_equipment(self.equipment.id, target_date=self.fecha)

    def test_inserta_y_asigna_chemical_id_en_orden_natural(self):
        result = self.sync({'c_01_s10': [courier_row()], 'c_01_s2': [courier_row()]})
        self.assertEqual(result['inserted'], 2)
        primero = Assay.objects.get(sample=self.s2)
        segundo = Assay.objects.get(sample=self.s10)
        # Concentradora 1 sin datos previos: la serie arranca en 26001; S2 va antes que S10.
        self.assertEqual((primero.chemical_id, segundo.chemical_id), (26001, 26002))
        self.assertEqual(primero.a2cu, 0.84)
        self.assertIsNone(primero.pCu)  # campos de laboratorio quedan para llenado manual

    def test_es_idempotente(self):
        rows = {'c_01_s2': [courier_row()]}
        self.sync(rows)
        result = self.sync(rows)
        self.assertEqual(result['inserted'], 0)
        self.assertEqual(Assay.objects.count(), 1)

    def test_ignora_lecturas_de_otra_fecha_y_duplicadas_en_el_mismo_archivo(self):
        result = self.sync({'c_01_s2': [courier_row(), courier_row(), courier_row(fecha='14.01.2026')]})
        self.assertEqual(result['found_in_api'], 2)
        self.assertEqual(result['inserted'], 1)

    def test_asigna_codigo_a_ensayos_previos_sin_chemical_id(self):
        f.make_assay(self.s2, date=self.fecha, chemical_id=None)
        result = self.sync({})
        self.assertEqual(result['updated_chemical_ids'], 1)
        self.assertEqual(Assay.objects.get().chemical_id, 26001)

    def test_continua_la_serie_existente_e_ignora_timestamps_unix(self):
        f.make_assay(self.s2, date=datetime.date(2026, 1, 1), chemical_id=26500)
        f.make_assay(self.s2, date=datetime.date(2026, 1, 1), time=datetime.time(9, 0), chemical_id=1741018740)
        self.sync({'c_01_s2': [courier_row()]})
        self.assertEqual(Assay.objects.get(date=self.fecha).chemical_id, 26501)

    def test_un_codigo_mal_tipeado_en_un_ensayo_antiguo_no_rompe_la_serie(self):
        # Caso real (2026-10-24): ensayos de 2023 con 53098/53099 hacían saltar la serie a 53100.
        f.make_assay(self.s2, date=datetime.date(2023, 6, 14), chemical_id=53098)
        f.make_assay(self.s2, date=datetime.date(2026, 1, 1), chemical_id=26500)
        self.sync({'c_01_s2': [courier_row()]})
        self.assertEqual(Assay.objects.get(date=self.fecha).chemical_id, 26501)

    def test_equipo_sin_ip_configurada(self):
        result = AssaySyncService.sync_equipment(999999, target_date=self.fecha)
        self.assertEqual(result['status'], 'error')

    def test_equipo_sin_muestras(self):
        from works4cdp.services import clb_syncer
        otro = f.make_equipment(self.equipment.system, name='Sin muestras')
        clb_syncer.EQUIPMENT_IP_MAP[otro.id] = '10.0.0.2'  # se restaura con patcher.stop
        result = AssaySyncService.sync_equipment(otro.id, target_date=self.fecha)
        self.assertEqual((result['status'], result['inserted']), ('ok', 0))


class NextChemicalIdTests(TestCase):

    def test_base_por_planta_sin_datos(self):
        c1 = f.make_plant(tag='C1', name='Concentradora 1')
        c2 = f.make_plant(tag='C2', name='Concentradora 2')
        self.assertEqual(AssaySyncService.get_next_chemical_id_for_plant(plant=c1), 26001)
        self.assertEqual(AssaySyncService.get_next_chemical_id_for_plant(plant=c2), 10001)

    def test_base_por_equipo_sin_planta(self):
        self.assertEqual(AssaySyncService.get_next_chemical_id_for_plant(equipment_id=1), 26001)
        self.assertEqual(AssaySyncService.get_next_chemical_id_for_plant(equipment_id=5), 10001)


class TaskPStatusTests(TestCase):
    """Cambio de estado de tareas programadas (services/taskp_status.py)."""

    def setUp(self):
        h = f.make_hierarchy()
        self.pendiente = f.make_estado('P')
        self.realizado = f.make_estado('R')
        self.deshabilitado = f.make_estado('D')
        task = f.make_task(f.make_catalog('Calibración'), h['equipment'])
        self.taskp = f.make_taskp(self.pendiente, task=task)

    def test_p_a_r_llena_completion_date_y_updated_at(self):
        resumen = aplicar_cambios_estado([{'id': self.taskp.id, 'estado_id': self.realizado.id}])
        self.taskp.refresh_from_db()
        self.assertEqual(self.taskp.estado, self.realizado)
        self.assertIsNotNone(self.taskp.completion_date)
        self.assertIsNotNone(self.taskp.updated_at)
        self.assertEqual(resumen['realizadas'], [self.taskp.id])
        self.assertEqual(resumen['cambiadas'], 1)

    def test_ids_en_texto_se_aceptan(self):
        # El frontend manda los ids del grid como cadenas.
        aplicar_cambios_estado([{'id': str(self.taskp.id), 'estado_id': str(self.realizado.id)}])
        self.taskp.refresh_from_db()
        self.assertEqual(self.taskp.estado, self.realizado)

    def test_salir_de_r_no_borra_completion_date(self):
        """completion_date queda como señal de que la tarea llegó a reportarse realizada: el item
        ya existe en la lista externa y hay que corregirlo, no perderlo de vista."""
        aplicar_cambios_estado([{'id': self.taskp.id, 'estado_id': self.realizado.id}])
        self.taskp.refresh_from_db()
        fecha = self.taskp.completion_date
        resumen = aplicar_cambios_estado([{'id': self.taskp.id, 'estado_id': self.pendiente.id}])
        self.taskp.refresh_from_db()
        self.assertEqual(self.taskp.estado, self.pendiente)
        self.assertEqual(self.taskp.completion_date, fecha)
        self.assertEqual(resumen['realizadas'], [])

    def test_remarcar_r_actualiza_la_fecha(self):
        aplicar_cambios_estado([{'id': self.taskp.id, 'estado_id': self.realizado.id}])
        self.taskp.refresh_from_db()
        primera = self.taskp.completion_date
        aplicar_cambios_estado([{'id': self.taskp.id, 'estado_id': self.pendiente.id}])
        aplicar_cambios_estado([{'id': self.taskp.id, 'estado_id': self.realizado.id}])
        self.taskp.refresh_from_db()
        self.assertGreater(self.taskp.completion_date, primera)

    def test_estado_igual_no_cuenta_como_cambio(self):
        resumen = aplicar_cambios_estado([{'id': self.taskp.id, 'estado_id': self.pendiente.id}])
        self.assertEqual(resumen['cambiadas'], 0)
        self.assertEqual(resumen['sin_cambio'], 1)
        self.taskp.refresh_from_db()
        self.assertIsNone(self.taskp.completion_date)

    def test_estado_inexistente_no_escribe_nada(self):
        with self.assertRaises(EstadoInvalido):
            aplicar_cambios_estado([
                {'id': self.taskp.id, 'estado_id': self.realizado.id},
                {'id': self.taskp.id, 'estado_id': 99999},
            ])
        self.taskp.refresh_from_db()
        self.assertEqual(self.taskp.estado, self.pendiente)

    def test_item_mal_formado_rechazado(self):
        with self.assertRaises(ValueError):
            aplicar_cambios_estado([{'id': self.taskp.id}])
        with self.assertRaises(ValueError):
            aplicar_cambios_estado([{'id': 'x', 'estado_id': self.realizado.id}])

    def test_id_inexistente_se_reporta_sin_fallar(self):
        resumen = aplicar_cambios_estado([
            {'id': self.taskp.id, 'estado_id': self.realizado.id},
            {'id': 999999, 'estado_id': self.realizado.id},
        ])
        self.assertEqual(resumen['no_encontradas'], [999999])
        self.assertEqual(resumen['cambiadas'], 1)

    def test_otros_estados_no_llenan_completion_date(self):
        aplicar_cambios_estado([{'id': self.taskp.id, 'estado_id': self.deshabilitado.id}])
        self.taskp.refresh_from_db()
        self.assertIsNone(self.taskp.completion_date)

    def test_save_directo_tambien_llena_completion_date(self):
        """La regla vive en TaskP.save(), así que el PATCH del grid y el admin también la aplican."""
        self.taskp.estado = self.realizado
        self.taskp.save(update_fields=['estado'])
        self.taskp.refresh_from_db()
        self.assertIsNotNone(self.taskp.completion_date)

    def test_predicado_de_estado_realizado(self):
        self.assertTrue(estado_es_realizado('R'))
        self.assertTrue(estado_es_realizado(' r '))
        self.assertTrue(estado_es_realizado('Realizada'))
        self.assertFalse(estado_es_realizado('P'))
        self.assertFalse(estado_es_realizado(None))
        self.assertFalse(estado_es_realizado(''))


class ParadaDePlantaTests(TestCase):
    """Una correctiva agendada varios días: al realizar una, las posteriores pasan a D.

    Es el caso de la parada de planta: no se sabe qué día se va a hacer, solo que cae entre dos
    fechas, así que la tarea queda agendada todos los días del rango.
    """

    def setUp(self):
        h = f.make_hierarchy()
        self.pendiente = f.make_estado('P')
        self.realizado = f.make_estado('R')
        self.deshabilitado = f.make_estado('D')
        self.correctiva = f.make_corrective(h['equipment'], f.make_user())
        # Cuatro días, como del 17 al 20 de noviembre.
        self.dias = [
            f.make_taskp(self.pendiente, corrective_task=self.correctiva,
                         date=datetime.date(2026, 11, 17 + i), week=3329)
            for i in range(4)
        ]
        # Una preventiva en el medio, para comprobar que no la toca.
        task = f.make_task(f.make_catalog('Calibración'), h['equipment'])
        self.preventivas = [
            f.make_taskp(self.pendiente, task=task, date=datetime.date(2026, 11, 17 + i), week=3329)
            for i in range(4)
        ]

    def estados(self, tareas):
        return [t.estado.estado_nombre for t in
                sorted((type(x).objects.get(pk=x.pk) for x in tareas), key=lambda t: t.date)]

    def test_realizar_el_primer_dia_deshabilita_los_tres_siguientes(self):
        aplicar_cambios_estado([{'id': self.dias[0].id, 'estado_id': self.realizado.id}])

        self.assertEqual(self.estados(self.dias), ['R', 'D', 'D', 'D'])

    def test_realizar_un_dia_del_medio_deshabilita_los_de_antes_y_los_de_despues(self):
        aplicar_cambios_estado([{'id': self.dias[2].id, 'estado_id': self.realizado.id}])

        # Si se hizo el 19, el 17 y el 18 tampoco se van a ejecutar: no quedan pendientes atrasados.
        self.assertEqual(self.estados(self.dias), ['D', 'D', 'R', 'D'])

    def test_realizar_el_ultimo_dia_deshabilita_los_tres_anteriores(self):
        resumen = aplicar_cambios_estado([{'id': self.dias[3].id, 'estado_id': self.realizado.id}])

        self.assertEqual(len(resumen['deshabilitadas']), 3)
        self.assertEqual(self.estados(self.dias), ['D', 'D', 'D', 'R'])

    def test_tarea_hecha_en_dos_dias_marcando_uno_y_despues_el_otro(self):
        """Se trabajó el 18 y el 19. El operador marca cada día: la regla no lo estorba."""
        aplicar_cambios_estado([{'id': self.dias[1].id, 'estado_id': self.realizado.id}])
        self.assertEqual(self.estados(self.dias), ['D', 'R', 'D', 'D'])

        # El 19 quedó en D, y pasarlo a R está permitido: es el segundo día de trabajo.
        aplicar_cambios_estado([{'id': self.dias[2].id, 'estado_id': self.realizado.id}])

        self.assertEqual(self.estados(self.dias), ['D', 'R', 'R', 'D'])

    def test_tarea_hecha_en_dos_dias_marcando_los_dos_de_una_vez(self):
        """Los dos días en el mismo guardado de la vista semanal, que manda todo junto."""
        resumen = aplicar_cambios_estado([
            {'id': self.dias[1].id, 'estado_id': self.realizado.id},
            {'id': self.dias[2].id, 'estado_id': self.realizado.id},
        ])

        self.assertEqual(sorted(resumen['realizadas']), sorted([self.dias[1].id, self.dias[2].id]))
        self.assertEqual(self.estados(self.dias), ['D', 'R', 'R', 'D'])

    def test_los_dos_dias_en_orden_inverso_dan_el_mismo_resultado(self):
        """El orden del lote no debe cambiar el resultado."""
        aplicar_cambios_estado([
            {'id': self.dias[2].id, 'estado_id': self.realizado.id},
            {'id': self.dias[1].id, 'estado_id': self.realizado.id},
        ])

        self.assertEqual(self.estados(self.dias), ['D', 'R', 'R', 'D'])

    def test_los_dias_anteriores_nunca_pasan_a_R_solos(self):
        """Pasarlos a R inventaría trabajo: el sistema no sabe en qué días se trabajó."""
        aplicar_cambios_estado([{'id': self.dias[3].id, 'estado_id': self.realizado.id}])

        realizadas = [e for e in self.estados(self.dias) if e == 'R']
        self.assertEqual(len(realizadas), 1)

    def test_el_resumen_informa_las_que_deshabilito(self):
        resumen = aplicar_cambios_estado([{'id': self.dias[0].id, 'estado_id': self.realizado.id}])

        self.assertEqual(resumen['realizadas'], [self.dias[0].id])
        self.assertEqual(sorted(resumen['deshabilitadas']), sorted(d.id for d in self.dias[1:]))

    def test_la_regla_es_solo_para_correctivas_tambien_por_la_funcion_directa(self):
        preventiva = self.preventivas[0]
        preventiva.estado = self.realizado
        preventiva.save(update_fields=['estado'])

        self.assertEqual(deshabilitar_hermanas_pendientes(preventiva), [])
        self.assertEqual(self.estados(self.preventivas), ['R', 'P', 'P', 'P'])

    def test_no_toca_las_instancias_de_una_preventiva(self):
        """Una preventiva se repite por frecuencia: haber hecho una no anula las siguientes."""
        aplicar_cambios_estado([{'id': self.preventivas[0].id, 'estado_id': self.realizado.id}])

        self.assertEqual(self.estados(self.preventivas), ['R', 'P', 'P', 'P'])

    def test_no_toca_las_instancias_de_otra_correctiva(self):
        otra = f.make_corrective(f.make_hierarchy()['equipment'], f.make_user(email='b@example.com'),
                                 name='Otra falla')
        ajena = f.make_taskp(self.pendiente, corrective_task=otra,
                             date=datetime.date(2026, 11, 20), week=3329)

        aplicar_cambios_estado([{'id': self.dias[0].id, 'estado_id': self.realizado.id}])

        ajena.refresh_from_db()
        self.assertEqual(ajena.estado, self.pendiente)

    def test_una_hermana_ya_realizada_no_se_pisa(self):
        """Si alguien ya reportó dos días, el segundo reporte no borra el primero."""
        self.dias[3].estado = self.realizado
        self.dias[3].save(update_fields=['estado'])

        aplicar_cambios_estado([{'id': self.dias[0].id, 'estado_id': self.realizado.id}])

        self.assertEqual(self.estados(self.dias), ['R', 'D', 'D', 'R'])

    def test_volver_a_marcar_R_no_vuelve_a_deshabilitar(self):
        """La segunda vez no hay cambio de estado, así que no se reaplica la regla."""
        aplicar_cambios_estado([{'id': self.dias[0].id, 'estado_id': self.realizado.id}])
        # Alguien reabre el último día a mano.
        self.dias[3].estado = self.pendiente
        self.dias[3].save(update_fields=['estado'])

        resumen = aplicar_cambios_estado([{'id': self.dias[0].id, 'estado_id': self.realizado.id}])

        self.assertEqual(resumen['sin_cambio'], 1)
        self.assertEqual(resumen['deshabilitadas'], [])
        self.dias[3].refresh_from_db()
        self.assertEqual(self.dias[3].estado, self.pendiente)

    def test_la_fecha_de_realizacion_queda_registrada(self):
        aplicar_cambios_estado([{'id': self.dias[1].id, 'estado_id': self.realizado.id}])

        self.dias[1].refresh_from_db()
        self.assertIsNotNone(self.dias[1].completion_date)
        # Las deshabilitadas no se dan por hechas.
        self.dias[3].refresh_from_db()
        self.assertEqual(self.dias[3].estado, self.deshabilitado)
        self.assertIsNone(self.dias[3].completion_date)
        # Y las anteriores tampoco: deshabilitada no es realizada.
        self.dias[0].refresh_from_db()
        self.assertEqual(self.dias[0].estado, self.deshabilitado)
        self.assertIsNone(self.dias[0].completion_date)

    def test_predicados_de_estado(self):
        self.assertTrue(estado_es_pendiente('P'))
        self.assertTrue(estado_es_pendiente('Pendiente'))
        self.assertFalse(estado_es_pendiente('R'))
        self.assertTrue(estado_es_deshabilitado('D'))
        self.assertTrue(estado_es_deshabilitado('Deshabilitada'))
        self.assertFalse(estado_es_deshabilitado(None))


class CalendarioTests(SimpleTestCase):
    """Nombre del día y numeración de semana (services/calendario.py).

    Los valores esperados salen de las 7480 filas que ya existen en works4cdp_taskp.
    """

    def test_nombre_del_dia_en_castellano(self):
        self.assertEqual(nombre_dia(datetime.date(2026, 11, 16)), 'Lunes')
        self.assertEqual(nombre_dia(datetime.date(2026, 11, 18)), 'Miércoles')
        self.assertEqual(nombre_dia(datetime.date(2026, 11, 21)), 'Sábado')
        self.assertEqual(nombre_dia(datetime.date(2026, 11, 22)), 'Domingo')

    def test_semana_extendida_coincide_con_la_base(self):
        # 16 al 22 de noviembre de 2026 = semana 3329 (ISO 47)
        for dia in range(16, 23):
            self.assertEqual(semana_extendida(datetime.date(2026, 11, dia)), 3329, dia)
        self.assertEqual(semana_extendida(datetime.date(2026, 11, 9)), 3328)
        self.assertEqual(semana_extendida(datetime.date(2026, 11, 23)), 3330)
        self.assertEqual(semana_extendida(datetime.date(2025, 1, 1)), 3231)

    def test_campos_de_fecha_usa_el_anio_del_calendario_no_el_iso(self):
        # El 1 de enero de 2027 es semana ISO 53 de 2026; en la base esas filas tienen year 2027.
        campos = campos_de_fecha(datetime.date(2027, 1, 1))
        self.assertEqual(campos['year'], 2027)
        self.assertEqual(campos['day'], 'Viernes')

    def test_dias_del_rango(self):
        dias = dias_del_rango(datetime.date(2026, 11, 16), datetime.date(2026, 11, 18))
        self.assertEqual(dias, [datetime.date(2026, 11, 16), datetime.date(2026, 11, 17),
                                datetime.date(2026, 11, 18)])
        self.assertEqual(dias_del_rango(datetime.date(2026, 11, 18), datetime.date(2026, 11, 16)), [])
        self.assertEqual(dias_del_rango(None, datetime.date(2026, 11, 16)), [])


class ProgramarCorrectivaTests(TestCase):
    """Una correctiva se programa en el calendario según sus dos fechas
    (services/correctivas.sincronizar_instancias)."""

    def setUp(self):
        h = f.make_hierarchy()
        self.equipo = h['equipment']
        self.pendiente = f.make_estado('P')
        self.realizado = f.make_estado('R')
        self.deshabilitado = f.make_estado('D')
        self.correctiva = f.make_corrective(self.equipo, f.make_user(),
                                            creation_date=datetime.date(2026, 11, 17))

    def fechas(self):
        return sorted(t.date for t in TaskP.objects.filter(corrective_task=self.correctiva))

    def test_del_17_al_20_crea_una_instancia_por_dia(self):
        self.correctiva.completion_date = datetime.date(2026, 11, 20)
        self.correctiva.save()

        resumen = sincronizar_instancias(self.correctiva)

        self.assertEqual(len(resumen['creadas']), 4)
        self.assertEqual(self.fechas(), [datetime.date(2026, 11, d) for d in (17, 18, 19, 20)])

    def test_las_instancias_nacen_en_P_con_la_semana_y_el_dia_correctos(self):
        self.correctiva.completion_date = datetime.date(2026, 11, 18)
        self.correctiva.save()

        sincronizar_instancias(self.correctiva)

        instancia = TaskP.objects.get(corrective_task=self.correctiva, date=datetime.date(2026, 11, 18))
        self.assertEqual(instancia.estado, self.pendiente)
        self.assertEqual(instancia.day, 'Miércoles')
        self.assertEqual(instancia.week, 3329)
        self.assertEqual(instancia.year, 2026)
        self.assertEqual(instancia.priority, self.correctiva.priority)
        self.assertIsNone(instancia.group)
        self.assertIsNone(instancia.task)

    def test_sin_fecha_de_termino_se_programa_solo_el_dia_del_reporte(self):
        sincronizar_instancias(self.correctiva)

        self.assertEqual(self.fechas(), [datetime.date(2026, 11, 17)])

    def test_al_cargar_el_termino_se_agregan_los_dias_que_faltan(self):
        sincronizar_instancias(self.correctiva)  # abierta: solo el 17
        self.correctiva.completion_date = datetime.date(2026, 11, 19)
        self.correctiva.save()

        resumen = sincronizar_instancias(self.correctiva)

        self.assertEqual(len(resumen['creadas']), 2)  # el 17 ya estaba
        self.assertEqual(self.fechas(), [datetime.date(2026, 11, d) for d in (17, 18, 19)])

    def test_es_idempotente(self):
        self.correctiva.completion_date = datetime.date(2026, 11, 20)
        self.correctiva.save()
        sincronizar_instancias(self.correctiva)

        resumen = sincronizar_instancias(self.correctiva)

        self.assertEqual(resumen['creadas'], [])
        self.assertEqual(resumen['borradas'], [])
        self.assertEqual(len(self.fechas()), 4)

    def test_acortar_el_rango_borra_los_dias_pendientes_que_sobran(self):
        self.correctiva.completion_date = datetime.date(2026, 11, 20)
        self.correctiva.save()
        sincronizar_instancias(self.correctiva)

        self.correctiva.completion_date = datetime.date(2026, 11, 18)
        self.correctiva.save()
        resumen = sincronizar_instancias(self.correctiva)

        self.assertEqual(len(resumen['borradas']), 2)
        self.assertEqual(self.fechas(), [datetime.date(2026, 11, 17), datetime.date(2026, 11, 18)])

    def test_un_dia_ya_realizado_no_se_borra_aunque_quede_fuera_del_rango(self):
        self.correctiva.completion_date = datetime.date(2026, 11, 20)
        self.correctiva.save()
        sincronizar_instancias(self.correctiva)
        hecho = TaskP.objects.get(corrective_task=self.correctiva, date=datetime.date(2026, 11, 20))
        hecho.estado = self.realizado
        hecho.save(update_fields=['estado'])

        self.correctiva.completion_date = datetime.date(2026, 11, 18)
        self.correctiva.save()
        resumen = sincronizar_instancias(self.correctiva)

        self.assertEqual([c['date'] for c in resumen['conservadas']], [datetime.date(2026, 11, 20)])
        self.assertIn(datetime.date(2026, 11, 20), self.fechas())

    def test_un_dia_deshabilitado_tampoco_se_borra(self):
        self.correctiva.completion_date = datetime.date(2026, 11, 20)
        self.correctiva.save()
        sincronizar_instancias(self.correctiva)
        apagado = TaskP.objects.get(corrective_task=self.correctiva, date=datetime.date(2026, 11, 19))
        apagado.estado = self.deshabilitado
        apagado.save(update_fields=['estado'])

        self.correctiva.completion_date = datetime.date(2026, 11, 17)
        self.correctiva.save()
        resumen = sincronizar_instancias(self.correctiva)

        self.assertEqual([c['estado'] for c in resumen['conservadas']], ['D'])
        self.assertIn(datetime.date(2026, 11, 19), self.fechas())

    def test_mover_el_rango_completo(self):
        self.correctiva.completion_date = datetime.date(2026, 11, 18)
        self.correctiva.save()
        sincronizar_instancias(self.correctiva)

        self.correctiva.creation_date = datetime.date(2026, 11, 23)
        self.correctiva.completion_date = datetime.date(2026, 11, 24)
        self.correctiva.save()
        sincronizar_instancias(self.correctiva)

        self.assertEqual(self.fechas(), [datetime.date(2026, 11, 23), datetime.date(2026, 11, 24)])
        # La semana cambia con la fecha: el 23 ya es la 3330.
        self.assertEqual(
            TaskP.objects.get(corrective_task=self.correctiva, date=datetime.date(2026, 11, 23)).week,
            3330,
        )

    def test_un_rango_absurdo_se_rechaza_en_vez_de_crear_miles_de_filas(self):
        self.correctiva.completion_date = datetime.date(2099, 11, 17)
        self.correctiva.save()

        with self.assertRaises(RangoDemasiadoLargo):
            sincronizar_instancias(self.correctiva)
        self.assertEqual(self.fechas(), [])

    def test_no_toca_las_instancias_de_otra_correctiva(self):
        otra = f.make_corrective(self.equipo, f.make_user(email='b@example.com'), name='Otra')
        ajena = f.make_taskp(self.pendiente, corrective_task=otra, date=datetime.date(2026, 11, 19))

        self.correctiva.completion_date = datetime.date(2026, 11, 18)
        self.correctiva.save()
        sincronizar_instancias(self.correctiva)

        ajena.refresh_from_db()
        self.assertEqual(ajena.date, datetime.date(2026, 11, 19))


class CorrectivaSinTerminoNoPierdeDiasTests(TestCase):
    """Sin fecha de término no se borra ningún día ya programado.

    Regresión: la primera versión de sincronizar_instancias trataba "sin término" como "dura un
    día". Al guardar desde la interfaz, las 39 correctivas de la parada de planta que no tenían
    término pasaron de 4 días a 1 y se perdieron 117 órdenes de trabajo.
    """

    def setUp(self):
        h = f.make_hierarchy()
        self.pendiente = f.make_estado('P')
        self.realizado = f.make_estado('R')
        self.correctiva = f.make_corrective(h['equipment'], f.make_user(),
                                            creation_date=datetime.date(2026, 11, 17))
        # Cuatro días cargados a mano, como los de la parada.
        for i in range(4):
            f.make_taskp(self.pendiente, corrective_task=self.correctiva,
                         date=datetime.date(2026, 11, 17 + i), week=3329)

    def fechas(self):
        return sorted(t.date for t in TaskP.objects.filter(corrective_task=self.correctiva))

    def test_guardar_una_correctiva_abierta_conserva_todos_sus_dias(self):
        resumen = sincronizar_instancias(self.correctiva)

        self.assertEqual(resumen['borradas'], [])
        self.assertEqual(len(self.fechas()), 4)

    def test_sigue_creando_el_dia_del_reporte_si_falta(self):
        TaskP.objects.filter(corrective_task=self.correctiva).delete()

        sincronizar_instancias(self.correctiva)

        self.assertEqual(self.fechas(), [datetime.date(2026, 11, 17)])

    def test_al_cargar_el_termino_si_se_poda_el_sobrante(self):
        self.correctiva.completion_date = datetime.date(2026, 11, 18)
        self.correctiva.save()

        resumen = sincronizar_instancias(self.correctiva)

        self.assertEqual(len(resumen['borradas']), 2)
        self.assertEqual(self.fechas(), [datetime.date(2026, 11, 17), datetime.date(2026, 11, 18)])


# Una respuesta del servicio psi2dcs, copiada de la que devuelve el PSI de Molienda C1.
RESPUESTA_PSI = {
    'status': 'ok', 'count': 3,
    'data': [
        {'fecha': '2026.11.10', 'hora': '10:33:10', 'id': 1678, 'linea': 1, 'promedio': '303.30',
         'desviacion': '128.58', 'densidad': 1.739259222183226, 'solidos_pct': 37.43,
         'm48': 3.73, 'm65': 10.86, 'm100': 23.49, 'm150': 31.81, 'm200': 39.67, 'p80': 147.33},
        {'fecha': '2026.11.10', 'hora': '10:31:14', 'id': 1677, 'linea': 2, 'promedio': '351.79',
         'desviacion': '121.98', 'densidad': 1.736, 'solidos_pct': 35.47,
         'm48': 9.08, 'm65': 20.0, 'm100': 31.56, 'm150': 41.93, 'm200': 50.03, 'p80': 204.2},
        {'fecha': '2026.11.09', 'hora': '08:12:00', 'id': 1670, 'linea': 3, 'promedio': '356.99',
         'desviacion': '149.05', 'densidad': 1.753, 'solidos_pct': 38.13,
         'm48': 11.68, 'm65': 23.35, 'm100': 34.55, 'm150': 45.39, 'm200': 52.36, 'p80': 232.88},
    ],
}


def _respuesta(payload):
    """Simula requests.Session.get: el analizador nunca se toca en las pruebas."""
    doble = mock.MagicMock()
    doble.json.return_value = payload
    doble.raise_for_status.return_value = None
    return doble


class PsiTransformerTests(SimpleTestCase):
    """Conversión de un registro del analizador a campos del modelo."""

    def test_fecha_del_psi(self):
        self.assertEqual(PsiTransformer.parse_date('2026.11.10'), datetime.date(2026, 11, 10))
        self.assertEqual(PsiTransformer.parse_date('2026-11-10'), datetime.date(2026, 11, 10))
        self.assertIsNone(PsiTransformer.parse_date('ayer'))
        self.assertIsNone(PsiTransformer.parse_date(None))

    def test_hora_con_espacios_como_la_del_psi_de_c2(self):
        self.assertEqual(PsiTransformer.parse_time('10:33:10'), datetime.time(10, 33, 10))
        # El PSI de Molienda C2 manda '06: 7:42'; el espacio se toma como cero.
        self.assertEqual(PsiTransformer.parse_time('06: 7:42'), datetime.time(6, 7, 42))
        self.assertIsNone(PsiTransformer.parse_time('25:00:00'))

    def test_numeros_que_llegan_como_texto(self):
        # 'promedio' y 'desviacion' vienen como cadena en la API.
        self.assertEqual(PsiTransformer.parse_float('303.30'), 303.3)
        self.assertEqual(PsiTransformer.parse_float('1,75'), 1.75)
        self.assertIsNone(PsiTransformer.parse_float(''))
        self.assertIsNone(PsiTransformer.parse_float('n/a'))

    def test_mapeo_completo_de_un_registro(self):
        campos = PsiTransformer.to_fields(RESPUESTA_PSI['data'][0])

        self.assertEqual(campos['instance'], 1678)
        self.assertEqual(campos['date'], datetime.date(2026, 11, 10))
        self.assertEqual(campos['time'], datetime.time(10, 33, 10))
        self.assertEqual(campos['aAvg'], 303.3)
        self.assertEqual(campos['aSD'], 128.58)
        self.assertEqual(campos['aSol'], 37.43)
        self.assertEqual(campos['P80'], 147.33)
        self.assertEqual(campos['aP48'], 3.73)
        self.assertEqual(campos['aP200'], 39.67)
        # Lo que carga el operador no viene del analizador.
        for campo in ('tara', 'tweight', 'dweight', 'psolid', 'pP48'):
            self.assertNotIn(campo, campos)


class PsiSyncServiceTests(TestCase):
    """Sincronización del PSI hacia works4cdp_assayspsi. La red siempre se simula."""

    def setUp(self):
        h = f.make_hierarchy()
        self.equipo = h['equipment']
        # Las tres líneas del PSI de Molienda C1, con los tags que resuelven el mapeo.
        self.L1 = f.make_sample(self.equipo, tag='L1', name='Alimentación Rougher 5')
        self.L2 = f.make_sample(self.equipo, tag='L2', name='Alimentación Rougher 3')
        self.L3 = f.make_sample(self.equipo, tag='L3', name='Alimentación Rougher 4')
        self.ip = {self.equipo.id: '192.168.59.101'}

    def sincronizar(self, payload=None, **kwargs):
        with mock.patch.object(PsiSyncService, '_muestras_por_linea',
                               wraps=PsiSyncService._muestras_por_linea), \
             mock.patch('works4cdp.services.psi_syncer.PSI_EQUIPMENT_IP_MAP', self.ip), \
             mock.patch('requests.Session.get', return_value=_respuesta(payload or RESPUESTA_PSI)):
            return PsiSyncService.sync_equipment(equipment_id=self.equipo.id, **kwargs)

    def test_trae_los_registros_y_los_asigna_a_su_linea(self):
        resumen = self.sincronizar()

        self.assertTrue(resumen['ok'])
        self.assertEqual((resumen['leidos'], resumen['insertados'], resumen['repetidos']), (3, 3, 0))
        self.assertEqual(AssaysPsi.objects.count(), 3)
        # linea 1 -> tag L1, y así.
        self.assertEqual(AssaysPsi.objects.get(instance=1678).sample, self.L1)
        self.assertEqual(AssaysPsi.objects.get(instance=1677).sample, self.L2)
        self.assertEqual(AssaysPsi.objects.get(instance=1670).sample, self.L3)

    def test_los_valores_llegan_completos(self):
        self.sincronizar()
        a = AssaysPsi.objects.get(instance=1678)

        self.assertEqual(a.date, datetime.date(2026, 11, 10))
        self.assertEqual(a.time, datetime.time(10, 33, 10))
        self.assertEqual((a.aAvg, a.aSD, a.aSol, a.P80), (303.3, 128.58, 37.43, 147.33))
        self.assertEqual((a.aP48, a.aP65, a.aP100, a.aP150, a.aP200), (3.73, 10.86, 23.49, 31.81, 39.67))
        self.assertAlmostEqual(a.aDensity, 1.739259, places=5)

    def test_no_llena_lo_que_carga_el_operador(self):
        self.sincronizar()
        a = AssaysPsi.objects.get(instance=1678)

        for campo in ('tara', 'tweight', 'dweight', 'psolid', 'pW48', 'pP48', 'pP200'):
            self.assertIsNone(getattr(a, campo), campo)

    def test_sincronizar_dos_veces_no_duplica(self):
        self.sincronizar()
        resumen = self.sincronizar()

        self.assertEqual(resumen['insertados'], 0)
        self.assertEqual(resumen['repetidos'], 3)
        self.assertEqual(AssaysPsi.objects.count(), 3)

    def test_no_pisa_lo_que_el_operador_ya_cargo(self):
        self.sincronizar()
        a = AssaysPsi.objects.get(instance=1678)
        a.tara, a.tweight, a.dweight = 114.5, 1035.5, 300.0
        a.save()

        self.sincronizar()

        a.refresh_from_db()
        self.assertEqual((a.tara, a.tweight, a.dweight), (114.5, 1035.5, 300.0))
        self.assertEqual(AssaysPsi.objects.count(), 3)

    def test_con_fecha_solo_importa_ese_dia(self):
        resumen = self.sincronizar(target_date=datetime.date(2026, 11, 10))

        self.assertEqual(resumen['insertados'], 2)  # el del 09 queda afuera
        self.assertEqual(AssaysPsi.objects.count(), 2)

    def test_una_linea_sin_muestra_se_informa_y_no_rompe(self):
        self.L3.delete()

        resumen = self.sincronizar()

        self.assertEqual(resumen['insertados'], 2)
        self.assertEqual(resumen['omitidos'], 1)
        self.assertIn('L3', resumen['detalle'][0])

    def test_un_registro_con_hora_ilegible_se_omite(self):
        payload = {'data': [dict(RESPUESTA_PSI['data'][0], hora='--')]}

        resumen = self.sincronizar(payload)

        self.assertEqual(resumen['insertados'], 0)
        self.assertEqual(resumen['omitidos'], 1)
        self.assertEqual(AssaysPsi.objects.count(), 0)

    def test_si_el_analizador_no_responde_no_se_rompe_nada(self):
        with mock.patch('works4cdp.services.psi_syncer.PSI_EQUIPMENT_IP_MAP', self.ip), \
             mock.patch('requests.Session.get', side_effect=requests.ConnectionError('apagado')):
            resumen = PsiSyncService.sync_equipment(equipment_id=self.equipo.id)

        self.assertFalse(resumen['ok'])
        self.assertIn('no respondió', resumen['error'])
        self.assertEqual(AssaysPsi.objects.count(), 0)

    def test_equipo_sin_ip_configurada(self):
        with mock.patch('works4cdp.services.psi_syncer.PSI_EQUIPMENT_IP_MAP', {}):
            with self.assertRaises(PsiNoConfigurado):
                PsiSyncService.sync_equipment(equipment_id=self.equipo.id)

    def test_equipo_sin_muestras_avisa_en_vez_de_insertar_sueltas(self):
        AssaysPsi.objects.all().delete()
        for s in (self.L1, self.L2, self.L3):
            s.delete()

        with mock.patch('works4cdp.services.psi_syncer.PSI_EQUIPMENT_IP_MAP', self.ip):
            resumen = PsiSyncService.sync_equipment(equipment_id=self.equipo.id)

        self.assertFalse(resumen['ok'])
        self.assertIn('muestras', resumen['error'])
        self.assertEqual(AssaysPsi.objects.count(), 0)

    def test_la_ip_se_puede_fijar_por_variable_de_entorno(self):
        import os
        with mock.patch.dict(os.environ, {f'PSI_IP_{self.equipo.id}': '10.1.2.3'}):
            self.assertEqual(ip_de_equipo(self.equipo.id), '10.1.2.3')
