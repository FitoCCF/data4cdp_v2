// Vista Tareas Programadas (/stasks): una instancia de TaskP puede venir de una plantilla preventiva
// o de una tarea correctiva. Antes, las filas de correctivas salían con planta, área, sistema, equipo
// y descripción vacíos, porque la vista buscaba el equipo solo por `task` y caía en `item.equipment`,
// un campo que el modelo TaskP no tiene. Se comprueba que ahora se llenan y que se distinguen.
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../src/api', () => ({ api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() } }))

import { api } from '../src/api'
import STasksViews from '../src/views/genericViews/STasksViews.vue'
import ExcelGrid from '../src/components/ExcelGrid.vue'

beforeAll(() => {
  HTMLCanvasElement.prototype.getContext = () => ({ font: '', measureText: (t) => ({ width: String(t).length * 7 }) })
  if (!('innerText' in HTMLElement.prototype)) {
    Object.defineProperty(HTMLElement.prototype, 'innerText', {
      get() { return this.textContent }, set(v) { this.textContent = v }, configurable: true,
    })
  }
})

// Jerarquía: el equipo 365 es el de la correctiva; el 2, el de la plantilla preventiva.
const PLANTS = [{ id: 1, name: 'Concentradora 1' }]
const AREAS = [{ id: 10, name: 'Relaves C1', plant: 1 }]
const SYSTEMS = [{ id: 12, name: 'DCS' }]
const EQUIPMENTS = [
  { id: 365, name: 'Cliente de control', description: 'C1_Relaves', area: 10, system: 12 },
  { id: 2, name: 'Courier', description: 'Molibdeno C1', area: 10, system: 12 },
]
const CATALOGS = [
  { id: 17, name: 'Inspeccion 1002', description: 'Inspección de clientes de control' },
  { id: 5, name: 'Lubricacion', description: 'Lubricación mensual' },
]
const TASKS = [{ id: 100, task_catalog: 5, equipment: 2, name: 'Lubricar' }]

const comunes = {
  year: 2026, week: 3329, day: 'Martes', date: '2026-11-17',
  estado: { id: 2, estado_nombre: 'P' }, priority: 1, group: null,
  rescheduled: false, is_permanent_reschedule: false,
  completion_date: null, comments: null, reschedule_date: null, reschedule_user_id: null, reschedule_reason: null,
}
// Una preventiva y una correctiva del 17 de noviembre, como las manda la API.
const PREVENTIVA = { id: 7000, task: { id: 100, task_catalog: 5, equipment: 2 }, corrective_task: null, ...comunes }
const CORRECTIVA = {
  id: 7538,
  task: null,
  corrective_task: {
    id: 80, name: 'Apagar', description: 'Apagar clientes de control por trabajos de contratistas',
    turno: 'DN', equipment: 365, task_catalog: 17, priority: 1, creation_date: '2026-11-17',
  },
  ...comunes,
}

const COL = {
  id: 0, tarea: 1, planta: 2, area: 3, sistema: 4, equipo: 5,
  anio: 6, semana: 7, dia: 8, fecha: 9, grupo: 10, estado: 11, prioridad: 12,
  tipo: 19, correctiva: 20,
}

beforeEach(() => {
  window.alert = () => {}
  api.get.mockReset(); api.post.mockReset(); api.put.mockReset()
  api.get.mockImplementation((url) => {
    const ruta = url.replace(/^\//, '')
    const pagina = (results) => Promise.resolve({ data: { count: results.length, results } })
    if (ruta === 'taskp/') return pagina([PREVENTIVA, CORRECTIVA])
    if (ruta === 'tasks/') return pagina(TASKS)
    if (ruta === 'taskcatalogs/') return pagina(CATALOGS)
    if (ruta === 'plants/') return pagina(PLANTS)
    if (ruta === 'areas/') return pagina(AREAS)
    if (ruta === 'systems/') return pagina(SYSTEMS)
    if (ruta === 'equipments/') return pagina(EQUIPMENTS)
    if (ruta === 'userp/') return pagina([{ id: 3, name: 'Grupo 3' }])
    if (ruta === 'estados/') return pagina([{ id: 2, estado_nombre: 'P' }, { id: 1, estado_nombre: 'R' }])
    return pagina([])
  })
  api.put.mockResolvedValue({ data: {} })
  api.post.mockResolvedValue({ data: {} })
})

const montar = async () => {
  const wrapper = mount(STasksViews, { attachTo: document.body })
  await flushPromises()
  await flushPromises() // la jerarquía se carga en una segunda tanda de promesas
  return wrapper
}
const filas = (w) => w.findComponent(ExcelGrid).props('data')
const filaDe = (w, id) => filas(w).find((f) => String(f[COL.id]) === String(id))

describe('Tareas Programadas: filas que vienen de una correctiva', () => {
  it('la fila de la correctiva trae la jerarquía completa del equipo de la correctiva', async () => {
    const fila = filaDe(await montar(), 7538)

    expect(fila[COL.planta]).toBe('Concentradora 1')
    expect(fila[COL.area]).toBe('Relaves C1')
    expect(fila[COL.sistema]).toBe('DCS')
    expect(fila[COL.equipo]).toBe('Cliente de control')
  })

  it('la fila de la preventiva sigue resolviendo su jerarquía por la plantilla', async () => {
    const fila = filaDe(await montar(), 7000)

    expect(fila[COL.planta]).toBe('Concentradora 1')
    expect(fila[COL.equipo]).toBe('Courier')
  })

  it('la columna Tipo distingue las dos clases de fila', async () => {
    const w = await montar()

    expect(filaDe(w, 7538)[COL.tipo]).toBe('Correctiva')
    expect(filaDe(w, 7000)[COL.tipo]).toBe('Preventiva')
  })

  it('la columna Tarea Correctiva muestra la descripción del catálogo, y está vacía en las preventivas', async () => {
    const w = await montar()

    expect(filaDe(w, 7538)[COL.correctiva]).toBe('Inspección de clientes de control')
    expect(filaDe(w, 7000)[COL.correctiva]).toBe('')
  })

  it('la columna 1 (plantilla preventiva) queda vacía en una correctiva: no tiene plantilla', async () => {
    expect(filaDe(await montar(), 7538)[COL.tarea]).toBe('')
  })

  it('una fila sin plantilla y sin correctiva no se hace pasar por preventiva', async () => {
    // En la base hay 8 así (ids 7459..7473, junio): la vista semanal las descarta, pero acá se ven.
    const huerfana = { id: 7459, task: null, corrective_task: null, ...comunes }
    api.get.mockImplementation((url) => {
      const ruta = url.replace(/^\//, '')
      const pagina = (results) => Promise.resolve({ data: { count: results.length, results } })
      if (ruta === 'taskp/') return pagina([huerfana])
      if (ruta === 'tasks/') return pagina(TASKS)
      if (ruta === 'taskcatalogs/') return pagina(CATALOGS)
      if (ruta === 'plants/') return pagina(PLANTS)
      if (ruta === 'areas/') return pagina(AREAS)
      if (ruta === 'systems/') return pagina(SYSTEMS)
      if (ruta === 'equipments/') return pagina(EQUIPMENTS)
      return pagina([])
    })
    const fila = filaDe(await montar(), 7459)

    expect(fila[COL.tipo]).toBe('Sin origen')
    expect(fila[COL.correctiva]).toBe('')
    expect(fila[COL.equipo]).toBe('') // no hay de dónde sacar el equipo
  })

  it('las dos columnas calculadas van al final y son de solo lectura', async () => {
    const grid = (await montar()).findComponent(ExcelGrid)

    const headers = grid.props('headers')
    expect(headers).toHaveLength(21)
    expect(headers.slice(19)).toEqual(['Tipo', 'Tarea Correctiva'])
    expect(grid.props('columnsConfig')[19].readOnly).toBe(true)
    expect(grid.props('columnsConfig')[20].readOnly).toBe(true)
  })
})

describe('Tareas Programadas: guardado de una fila de correctiva', () => {
  it('no manda las columnas calculadas y no inventa una plantilla', async () => {
    const w = await montar()
    w.findComponent(ExcelGrid).vm.$emit('save', [filaDe(w, 7538)])
    await flushPromises()

    expect(api.put).toHaveBeenCalledTimes(1)
    const [url, payload] = api.put.mock.calls[0]
    expect(url).toBe('taskp/7538/')
    // Las dos columnas calculadas no son campos de TaskP.
    expect(payload).not.toHaveProperty('tipo_tarea')
    expect(payload).not.toHaveProperty('correctiva_desc')
    // Sin plantilla: el texto de la columna 1 no se convierte en un task_id inventado.
    expect(payload.task_id).toBeNull()
    // Y lo que sí es de la fila viaja igual.
    expect(payload.week).toBe(3329)
    expect(payload.date).toBe('2026-11-17')
    expect(payload.estado_id).toBe(2)
  })

  it('el vínculo con la correctiva no se toca: no se manda corrective_task_id', async () => {
    const w = await montar()
    w.findComponent(ExcelGrid).vm.$emit('save', [filaDe(w, 7538)])
    await flushPromises()

    // El serializer deja corrective_task como está si no se envía; mandarlo en null lo borraría.
    expect(api.put.mock.calls[0][1]).not.toHaveProperty('corrective_task_id')
  })
})
