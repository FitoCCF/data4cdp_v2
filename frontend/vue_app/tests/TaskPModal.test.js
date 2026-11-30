// Modal de la orden de trabajo (TaskP), compartido por Tareas Programadas y el calendario mensual.
// El guardado anterior mandaba un PUT sin `date`, `day`, `week` ni `year`, que son obligatorios en el
// modelo: la API devolvía 400 y el modal no guardaba nada. Se comprueba el payload completo, el
// recálculo de día/semana al mover la fecha planificada, y que no se pierda el vínculo con la
// correctiva.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../src/api', () => ({ api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() } }))

import { api } from '../src/api'
import TaskPModal from '../src/components/TaskPModal.vue'

const ESTADOS = [{ id: 2, estado_nombre: 'P' }, { id: 1, estado_nombre: 'R' }, { id: 3, estado_nombre: 'D' }]
const GRUPOS = [{ id: 6, name: 'Grupo 6' }]

// Instancia de una correctiva del 17 de noviembre, como la devuelve /api/taskp/<id>/.
const ORDEN = {
  id: 7492,
  task: null,
  corrective_task: { id: 34, name: 'Cambio', turno: 'DN', equipment: 1, task_catalog: 17 },
  year: 2026, week: 3329, day: 'Martes', date: '2026-11-17',
  estado: { id: 2, estado_nombre: 'P' },
  completion_date: null, comments: null,
  rescheduled: false, reschedule_date: null, reschedule_reason: null, is_permanent_reschedule: false,
  group: null, priority: 1,
}

const montar = (item = ORDEN) => mount(TaskPModal, {
  props: { item, estados: ESTADOS, grupos: GRUPOS, descripcion: 'Correctiva: Cambio', ubicacion: 'C1 / Molienda / DCS / Courier' },
})
const campo = (w, id) => w.find(`#${id}`)
const guardar = async (w) => {
  await w.find('form').trigger('submit')
  await flushPromises()
}

beforeEach(() => {
  api.put.mockReset()
  api.put.mockResolvedValue({ data: { ...ORDEN } })
})

describe('TaskPModal: apertura', () => {
  it('no se muestra sin orden abierta', () => {
    expect(montar(null).find('.modal-backdrop').exists()).toBe(false)
  })

  it('conserva las clases de estilo del modal original', () => {
    const w = montar()
    for (const clase of ['.modal-backdrop', '.modal-dialog', '.modal-header', '.modal-tabs',
      '.tab-btn', '.task-info-card', '.form-section', '.form-row', '.form-group',
      '.form-control', '.modal-footer']) {
      expect(w.find(clase).exists(), clase).toBe(true)
    }
  })

  it('carga el formulario con los datos de la orden', () => {
    const w = montar()

    expect(w.text()).toContain('#7492')
    expect(campo(w, 'modal-date').element.value).toBe('2026-11-17')
    expect(campo(w, 'modal-estado').element.value).toBe('2')
    expect(w.text()).toContain('Correctiva')
    expect(w.text()).toContain('DN')
  })

  it('muestra el día y la semana que corresponden a la fecha planificada', () => {
    const w = montar()

    expect(w.find('.campo-derivado').text()).toContain('Martes')
    expect(w.find('.campo-derivado').text()).toContain('3329')
  })

  it('tiene las dos pestañas: cierre y reprogramación', () => {
    const w = montar()

    expect(w.findAll('.tab-btn')).toHaveLength(2)
    expect(w.text()).toContain('Cierre / Finalización')
    expect(w.text()).toContain('Reprogramación / Excepción')
  })
})

describe('TaskPModal: guardado', () => {
  it('manda date, day, week y year, que son obligatorios en el modelo', async () => {
    const w = montar()
    await guardar(w)

    expect(api.put).toHaveBeenCalledTimes(1)
    const [url, payload] = api.put.mock.calls[0]
    expect(url).toBe('taskp/7492/')
    expect(payload.date).toBe('2026-11-17')
    expect(payload.day).toBe('Martes')
    expect(payload.week).toBe(3329)
    expect(payload.year).toBe(2026)
  })

  it('al mover la fecha planificada recalcula día, semana y año', async () => {
    const w = montar()
    await campo(w, 'modal-date').setValue('2026-11-23') // lunes de la semana siguiente
    await guardar(w)

    const payload = api.put.mock.calls[0][1]
    expect(payload.date).toBe('2026-11-23')
    expect(payload.day).toBe('Lunes')
    expect(payload.week).toBe(3330) // la 3329 es del 16 al 22
    expect(payload.year).toBe(2026)
  })

  it('registra la fecha de término y el estado realizado', async () => {
    const w = montar()
    await campo(w, 'modal-estado').setValue('1')
    await campo(w, 'modal-completion-date').setValue('2026-11-18')
    await guardar(w)

    const payload = api.put.mock.calls[0][1]
    expect(payload.estado_id).toBe(1) // el select enlaza el id como número
    expect(payload.completion_date).toBe('2026-11-18')
  })

  it('no manda corrective_task_id: el vínculo con la correctiva no se puede perder', async () => {
    const w = montar()
    await guardar(w)

    expect(api.put.mock.calls[0][1]).not.toHaveProperty('corrective_task_id')
  })

  it('en una correctiva manda task_id en null y no inventa una plantilla', async () => {
    const w = montar()
    await guardar(w)

    expect(api.put.mock.calls[0][1].task_id).toBeNull()
  })

  it('la reprogramación viaja con su razón y su fecha', async () => {
    const w = montar()
    await w.findAll('.tab-btn')[1].trigger('click')
    await campo(w, 'modal-rescheduled-date').setValue('2026-11-25')
    await campo(w, 'modal-reschedule-reason').setValue('Falta de repuestos')
    await guardar(w)

    const payload = api.put.mock.calls[0][1]
    expect(payload.reschedule_date).toBe('2026-11-25')
    expect(payload.reschedule_reason).toBe('Falta de repuestos')
    // La fecha planificada no se movió: hay que pedirlo explícitamente.
    expect(payload.date).toBe('2026-11-17')
  })

  it('con la casilla marcada, la fecha planificada se mueve a la de reprogramación', async () => {
    const w = montar()
    await w.findAll('.tab-btn')[1].trigger('click')
    await campo(w, 'modal-rescheduled-date').setValue('2026-11-25')
    await w.findAll('input[type="checkbox"]').at(-1).setValue(true)
    await guardar(w)

    const payload = api.put.mock.calls[0][1]
    expect(payload.date).toBe('2026-11-25')
    expect(payload.day).toBe('Miércoles')
    expect(payload.week).toBe(3330)
  })

  it('avisa en pantalla si la API rechaza el guardado, sin cerrar el modal', async () => {
    api.put.mockRejectedValue({ response: { data: { week: ['This field is required.'] } } })
    const w = montar()
    await guardar(w)

    expect(w.find('.modal-error').text()).toContain('week')
    expect(w.emitted('saved')).toBeUndefined()
    expect(w.find('.modal-backdrop').exists()).toBe(true)
  })

  it('emite saved al guardar bien, para que la vista recargue', async () => {
    const w = montar()
    await guardar(w)

    expect(w.emitted('saved')).toHaveLength(1)
  })

  it('el botón Cancelar emite close y no guarda', async () => {
    const w = montar()
    await w.find('.btn-secondary').trigger('click')

    expect(w.emitted('close')).toHaveLength(1)
    expect(api.put).not.toHaveBeenCalled()
  })
})
