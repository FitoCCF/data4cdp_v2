// Vista semanal: edición solo en los Estados, celdas vacías en los días sin tarea programada, y el
// modal de la orden de trabajo. Cada fila puede tener hasta 7 órdenes (una por día, en `_taskIds`),
// así que el modal se abre desde la celda del Estado del día, que es la única que identifica una.
import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../src/api', () => ({ api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() } }))
vi.mock('xlsx', () => ({ utils: { book_new: () => ({}), aoa_to_sheet: () => ({}), book_append_sheet: () => {} }, writeFile: () => {} }))

import { api } from '../src/api'
import WeeklyTasksView from '../src/views/genericViews/WeeklyTasksView.vue'
import ExcelGrid from '../src/components/ExcelGrid.vue'
import TaskPModal from '../src/components/TaskPModal.vue'

beforeAll(() => {
  HTMLCanvasElement.prototype.getContext = () => ({ font: '', measureText: (t) => ({ width: String(t).length * 7 }) })
  if (!('innerText' in HTMLElement.prototype)) {
    Object.defineProperty(HTMLElement.prototype, 'innerText', {
      get() { return this.textContent }, set(v) { this.textContent = v }, configurable: true,
    })
  }
})

// Una correctiva programada el martes 17 y el miércoles 18, y una preventiva solo el martes.
const TAREAS = [
  {
    id: 7492, date: '2026-11-17', fecha: '2026-11-17', dia_semana: 'Martes', estado_id: 2,
    is_corrective: true, planta: 'Concentradora 1', area: 'Relaves C1', sistema: 'DCS',
    equipo: 'Cliente de control', equipo_desc: 'C1_Relaves', turno: 'AB',
    tarea_descripcion: 'Inspeccion 1002', tarea_detalle: 'Apagar clientes de control',
  },
  {
    id: 7539, date: '2026-11-18', fecha: '2026-11-18', dia_semana: 'Miércoles', estado_id: 2,
    is_corrective: true, planta: 'Concentradora 1', area: 'Relaves C1', sistema: 'DCS',
    equipo: 'Cliente de control', equipo_desc: 'C1_Relaves', turno: 'AB',
    tarea_descripcion: 'Inspeccion 1002', tarea_detalle: 'Apagar clientes de control',
  },
  {
    id: 8001, date: '2026-11-17', fecha: '2026-11-17', dia_semana: 'Martes', estado_id: 2,
    is_corrective: false, planta: 'Concentradora 1', area: 'Molienda', sistema: 'Analizadores',
    equipo: 'Courier', equipo_desc: '', turno: 'A',
    tarea_descripcion: 'Calibración semanal', tarea_detalle: '',
  },
]
const ORDEN_API = {
  id: 7492, task: null,
  corrective_task: { id: 34, name: 'Apagar', turno: 'DN', equipment: 365, task_catalog: 17 },
  year: 2026, week: 3329, day: 'Martes', date: '2026-11-17',
  estado: { id: 2, estado_nombre: 'P' }, completion_date: null, comments: null,
  rescheduled: false, reschedule_date: null, reschedule_reason: null, is_permanent_reschedule: false,
  group: null, priority: 1,
}

beforeEach(() => {
  window.alert = vi.fn()
  api.get.mockReset(); api.put.mockReset(); api.post.mockReset()
  api.get.mockImplementation((url) => {
    const ruta = String(url).replace(/^\//, '')
    if (ruta.startsWith('weekly-tasks')) return Promise.resolve({ data: { tasks: TAREAS, calendar: [] } })
    if (ruta.startsWith('taskp/')) return Promise.resolve({ data: ORDEN_API })
    if (ruta === 'estados/') return Promise.resolve({ data: { results: [{ id: 2, estado_nombre: 'P' }, { id: 1, estado_nombre: 'R' }] } })
    if (ruta === 'userp/') return Promise.resolve({ data: { results: [{ id: 6, name: 'Grupo 6' }] } })
    return Promise.resolve({ data: { results: [] } })
  })
})

const montar = async () => {
  const wrapper = mount(WeeklyTasksView, { attachTo: document.body })
  await flushPromises()
  await flushPromises()
  return wrapper
}
const grid = (w) => w.findComponent(ExcelGrid)
// Fila de la correctiva: la que tiene la descripción del incidente.
const filaCorrectiva = (w) => grid(w).props('data').find((f) => String(f[4]).includes('Apagar'))

describe('Vista semanal: qué se puede editar', () => {
  it('los textos y los turnos son de solo lectura; los estados no', async () => {
    const config = grid(await montar()).props('columnsConfig')

    for (const col of [0, 1, 2, 3, 4, 5, 7, 9, 11, 13, 15, 17]) {
      expect(config[col]?.readOnly, `columna ${col}`).toBe(true)
    }
    for (const col of [6, 8, 10, 12, 14, 16, 18]) {
      expect(config[col]?.readOnly, `columna ${col}`).toBeUndefined()
      expect(config[col]?.type, `columna ${col}`).toBe('select')
    }
  })

  it('los siete estados ocultan el selector en los días sin tarea', async () => {
    const config = grid(await montar()).props('columnsConfig')

    for (const col of [6, 8, 10, 12, 14, 16, 18]) {
      expect(config[col]?.hideEmptySelect, `columna ${col}`).toBe(true)
    }
  })

  it('la descripción del incidente se reparte en varias líneas', async () => {
    const config = grid(await montar()).props('columnsConfig')

    expect(config[4].wrap).toBe(true)
    expect(config[4].width).toBe(360)
  })
})

describe('Vista semanal: días programados y sin programar', () => {
  it('la correctiva tiene estado el martes y el miércoles, y vacío el resto', async () => {
    const fila = filaCorrectiva(await montar())

    expect(fila[8]).toBe('2')   // martes
    expect(fila[10]).toBe('2')  // miércoles
    expect(fila[6]).toBe('')    // lunes: sin programar
    expect(fila[12]).toBe('')   // jueves
    expect(fila[18]).toBe('')   // domingo
  })

  it('cada día programado guarda el id de su propia orden', async () => {
    const fila = filaCorrectiva(await montar())

    expect(fila._taskIds[8]).toBe(7492)
    expect(fila._taskIds[10]).toBe(7539)
    expect(fila._taskIds[6]).toBeUndefined()
  })
})

describe('Vista semanal: modal de la orden de trabajo', () => {
  const dobleClic = async (w, colIndex, fila) => {
    grid(w).vm.$emit('cellDblClick', { index: 0, colIndex, row: fila })
    await flushPromises()
  }

  it('doble clic en el Estado de un día abre la orden de ese día', async () => {
    const w = await montar()
    await dobleClic(w, 10, filaCorrectiva(w)) // miércoles

    expect(api.get).toHaveBeenCalledWith('taskp/7539/')
    expect(w.findComponent(TaskPModal).props('item')).toEqual(ORDEN_API)
  })

  it('el modal recibe la ubicación y la descripción de la fila', async () => {
    const w = await montar()
    await dobleClic(w, 8, filaCorrectiva(w))

    const modal = w.findComponent(TaskPModal)
    expect(modal.props('ubicacion')).toBe('Concentradora 1 / Relaves C1 / DCS / Cliente de control C1_Relaves')
    expect(modal.props('descripcion')).toContain('Apagar')
  })

  it('doble clic en un día sin tarea no abre nada', async () => {
    const w = await montar()
    await dobleClic(w, 6, filaCorrectiva(w)) // lunes, sin programar

    expect(api.get).not.toHaveBeenCalledWith(expect.stringContaining('taskp/'))
    expect(w.findComponent(TaskPModal).props('item')).toBeNull()
  })

  it('doble clic en un texto de solo lectura no abre nada', async () => {
    const w = await montar()
    await dobleClic(w, 2, filaCorrectiva(w)) // Sistema

    expect(w.findComponent(TaskPModal).props('item')).toBeNull()
  })

  it('en la columna Tarea, con varios días programados avisa en vez de elegir por su cuenta', async () => {
    const w = await montar()
    await dobleClic(w, 4, filaCorrectiva(w))

    expect(w.findComponent(TaskPModal).props('item')).toBeNull()
    expect(window.alert).toHaveBeenCalledWith(expect.stringContaining('varios días'))
  })

  it('en la columna Tarea, con un solo día programado abre esa orden', async () => {
    const w = await montar()
    const preventiva = grid(w).props('data').find((f) => String(f[4]).includes('Calibración'))
    await dobleClic(w, 4, preventiva)

    expect(api.get).toHaveBeenCalledWith('taskp/8001/')
  })

  it('las filas de resumen no abren la orden', async () => {
    const w = await montar()
    const resumen = grid(w).props('data').find((f) => f.isSummary)
    if (resumen) {
      await dobleClic(w, 8, resumen)
      expect(w.findComponent(TaskPModal).props('item')).toBeNull()
    }
  })
})
