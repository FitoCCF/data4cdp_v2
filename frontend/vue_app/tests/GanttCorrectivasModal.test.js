// Gantt de tareas correctivas en modal: el mismo gráfico que el PDF A3, de solo lectura.
// Una fila por correctiva, una celda por día, agrupadas por planta · área · sistema.
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'

vi.mock('../src/api', () => ({ api: { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() } }))

import { api } from '../src/api'
import GanttCorrectivasModal from '../src/components/GanttCorrectivasModal.vue'
import { resumirTarea, turnoVisible } from '../src/utils/resumenTarea'

const CATALOGOS = [
  { id: 70, name: 'Cambio 036', description: 'Cambio/Instalación de Switch Industrial' },
  { id: 12, name: 'Pruebas 103', description: 'Pruebas de redundancia' },
]
const base = {
  planta: 'Concentradora 1', area: 'Chancado Primario', sistema: 'Redes',
  equipo: 'Control - Supervisión', equipo_desc: 'Red', creation_date: '2026-11-17',
}
// Una correctiva de switch programada del 17 al 20, y una de pruebas el 17, con turno B.
const instancia = (id, correctiva, fecha, estado) => ({
  id, date: fecha, task: null, estado: { id: 2, estado_nombre: estado },
  corrective_task: correctiva,
})
const SWITCH = { ...base, id: 67, name: 'Cambio', description: 'Instalar switch Sala de control Chancadora CHANCADORA_PRIM_C1_C2 172.24.7.77', turno: 'DN', task_catalog: 70, task_catalog_name: 'Cambio 036', completion_date: null }
const PRUEBAS = { ...base, id: 12, area: 'Data Center C1', sistema: 'DCS', equipo: 'Servidor Aspectos C1', equipo_desc: '', name: 'Pruebas', description: 'Diagnóstico y pruebas de redundancia de los servidores', turno: 'B', task_catalog: 12, task_catalog_name: 'Pruebas 103', completion_date: '2026-11-18' }

const INSTANCIAS = [
  instancia(7001, SWITCH, '2026-11-17', 'P'),
  instancia(7002, SWITCH, '2026-11-18', 'R'),
  instancia(7003, SWITCH, '2026-11-19', 'D'),
  instancia(7004, SWITCH, '2026-11-20', 'P'),
  instancia(7101, PRUEBAS, '2026-11-17', 'P'),
  // Una preventiva, que el Gantt no debe mostrar.
  { id: 8001, date: '2026-11-17', corrective_task: null, task: { id: 100, name: 'Calibración' }, estado: { id: 2, estado_nombre: 'P' } },
]

beforeEach(() => {
  api.get.mockReset()
  api.get.mockImplementation((url) => {
    if (url.startsWith('taskp')) return Promise.resolve({ data: { results: INSTANCIAS } })
    if (url.startsWith('taskcatalogs')) return Promise.resolve({ data: { results: CATALOGOS } })
    return Promise.resolve({ data: { results: [] } })
  })
})

const montar = async (props = { desde: '2026-11-16', hasta: '2026-11-22' }) => {
  const w = mount(GanttCorrectivasModal, { props })
  await flushPromises()
  return w
}
const filas = (w) => w.findAll('tbody tr').filter((tr) => !tr.classes('grupo'))

describe('GanttCorrectivasModal: apertura', () => {
  it('sin rango no se muestra', async () => {
    expect((await montar({ desde: null, hasta: null })).find('.modal-backdrop').exists()).toBe(false)
  })

  it('pide solo el rango indicado', async () => {
    await montar()

    const [, opciones] = api.get.mock.calls.find(([u]) => u.startsWith('taskp'))
    expect(opciones.params.date__gte).toBe('2026-11-16')
    expect(opciones.params.date__lte).toBe('2026-11-22')
  })

  it('dibuja una columna por día del rango', async () => {
    const w = await montar()

    const columnas = w.findAll('thead tr:first-child th.col-dia')
    expect(columnas).toHaveLength(7)
    expect(columnas[0].text()).toContain('16/11')
    expect(columnas[6].text()).toContain('22/11')
  })
})

describe('GanttCorrectivasModal: contenido', () => {
  it('muestra solo correctivas: la preventiva no aparece', async () => {
    const w = await montar()

    expect(filas(w)).toHaveLength(2)
    expect(w.text()).not.toContain('Calibración')
  })

  it('la primera columna es la categoría del catálogo, no su código', async () => {
    const w = await montar()

    expect(w.find('td.categoria').text()).toBe('Cambio/Instalación de Switch Industrial')
    expect(w.text()).not.toContain('Cambio 036')
  })

  it('el detalle es la descripción de la tarea', async () => {
    expect((await montar()).text()).toContain('Instalar switch Sala de control Chancadora')
  })

  it('agrupa por planta · área · sistema', async () => {
    const w = await montar()

    const grupos = w.findAll('tbody tr.grupo').map((tr) => tr.text())
    expect(grupos[0]).toContain('Concentradora 1 · Chancado Primario · Redes')
    expect(grupos[1]).toContain('Concentradora 1 · Data Center C1 · DCS')
  })

  it('cada día programado es una celda con la letra del estado', async () => {
    const w = await montar()

    const celdas = filas(w)[0].findAll('td.celda .orden')
    expect(celdas.map((c) => c.text())).toEqual(['P', 'R', 'D', 'P'])
    expect(celdas[1].classes()).toContain('e-R')
    expect(celdas[2].classes()).toContain('e-D')
  })

  it('los días sin orden quedan vacíos', async () => {
    const w = await montar()

    // 7 columnas y 4 órdenes: lunes, sábado y domingo quedan vacíos.
    expect(filas(w)[0].findAll('td.celda')).toHaveLength(7)
    expect(filas(w)[0].findAll('td.celda .orden')).toHaveLength(4)
  })

  it('traduce el turno: B es noche', async () => {
    const w = await montar()

    expect(filas(w)[1].find('.turno').text()).toBe('N')
    expect(filas(w)[0].find('.turno').text()).toBe('DN')
  })

  it('cuenta las actividades por día y los totales por estado', async () => {
    const w = await montar()

    const totales = w.findAll('thead tr.totales th.col-dia').map((th) => th.text())
    expect(totales).toEqual(['·', '2', '1', '1', '1', '·', '·'])
    expect(w.find('.chip-p').text()).toBe('P 3')
    expect(w.find('.chip-r').text()).toBe('R 1')
    expect(w.find('.chip-d').text()).toBe('D 1')
  })

  it('el tooltip de una celda trae la descripción completa y la orden', async () => {
    const ayuda = filas(await montar())[0].find('.orden').attributes('title')

    expect(ayuda).toContain('Instalar switch Sala de control Chancadora CHANCADORA_PRIM_C1_C2 172.24.7.77')
    expect(ayuda).toContain('Orden de trabajo #7001')
    expect(ayuda).toContain('Estado: P')
  })
})

describe('GanttCorrectivasModal: es de solo lectura', () => {
  it('no tiene campos ni botones de guardado', async () => {
    const w = await montar()

    expect(w.findAll('input')).toHaveLength(0)
    expect(w.findAll('select')).toHaveLength(0)
    expect(w.text()).not.toContain('Guardar')
  })

  it('no escribe en la API', async () => {
    await montar()

    expect(api.post).not.toHaveBeenCalled()
    expect(api.put).not.toHaveBeenCalled()
    expect(api.delete).not.toHaveBeenCalled()
  })

  it('el botón de cerrar emite close', async () => {
    const w = await montar()
    await w.find('.btn-close').trigger('click')

    expect(w.emitted('close')).toHaveLength(1)
  })

  it('avisa cuando no hay correctivas en el rango', async () => {
    api.get.mockImplementation((url) => Promise.resolve({
      data: { results: url.startsWith('taskcatalogs') ? CATALOGOS : [] },
    }))
    const w = await montar()

    expect(w.text()).toContain('No hay tareas correctivas programadas')
  })

  it('avisa si la API falla', async () => {
    api.get.mockRejectedValue(new Error('500'))
    const w = await montar()

    expect(w.find('.estado.error').exists()).toBe(true)
  })
})

describe('resumirTarea: resumen de descripciones largas', () => {
  it('deja intacta una descripción corta', () => {
    expect(resumirTarea('Llenar data OCL')).toEqual({ texto: 'Llenar data OCL', recortado: false, largo: 15 })
  })

  it('corta en el último separador que entre en el límite', () => {
    const larga = 'Automatización, control y comunicaciones, modificación del PLC de equipos auxiliares para inhabilitar las señales de confirmación de la HPU existente'
    expect(resumirTarea(larga).texto).toBe('Automatización, control y comunicaciones…')
  })

  it('ignora un primer separador que deja un trozo inútil', () => {
    // Sin esta regla, las diez tareas que empiezan igual se resumían todas como "Sección N° 05".
    const larga = 'Sección N° 05: Cambio de dos válvulas bola de 1" para la limpieza de la línea de muestreo. Las líneas de agua para la limpieza entre la válvula pinch'
    expect(resumirTarea(larga).texto)
      .toBe('Sección N° 05: Cambio de dos válvulas bola de 1" para la limpieza de la línea de muestreo…')
  })

  it('sin separadores corta en el último espacio, sin partir una palabra', () => {
    const sinPuntuacion = 'palabra '.repeat(20).trim()
    const r = resumirTarea(sinPuntuacion)
    expect(r.texto.endsWith('palabra…')).toBe(true)
    expect(r.recortado).toBe(true)
  })

  it('normaliza los espacios y tolera nulo', () => {
    expect(resumirTarea('  dos   espacios  ').texto).toBe('dos espacios')
    expect(resumirTarea(null).texto).toBe('')
  })
})

describe('turnoVisible: letras del turno de trabajo', () => {
  it('traduce las del calendario de cuadrillas', () => {
    expect(turnoVisible('A')).toBe('D')
    expect(turnoVisible('B')).toBe('N')
    expect(turnoVisible('AB')).toBe('DN')
  })

  it('deja como están las que ya son del turno de trabajo', () => {
    expect(turnoVisible('DN')).toBe('DN')
    expect(turnoVisible('D')).toBe('D')
    expect(turnoVisible('N')).toBe('N')
  })

  it('tolera minúsculas, espacios y vacío', () => {
    expect(turnoVisible(' b ')).toBe('N')
    expect(turnoVisible('')).toBe('')
    expect(turnoVisible(null)).toBe('')
  })
})

describe('GanttCorrectivasModal: detalle emergente de la tarea', () => {
  const clic = async (el) => { await el.trigger('click', { clientX: 300, clientY: 200 }) }

  it('no se muestra hasta que se pide', async () => {
    expect((await montar()).find('.detalle').exists()).toBe(false)
  })

  it('al hacer clic en el detalle recortado aparece la descripción completa', async () => {
    const w = await montar()
    await clic(filas(w)[0].find('td.col-det'))

    const popup = w.find('.detalle')
    expect(popup.exists()).toBe(true)
    expect(popup.find('.detalle-descripcion').text())
      .toBe('Instalar switch Sala de control Chancadora CHANCADORA_PRIM_C1_C2 172.24.7.77')
  })

  it('mantiene el formato del PDF: categoría arriba y ubicación', async () => {
    const w = await montar()
    await clic(filas(w)[0].find('td.col-det'))

    expect(w.find('.detalle-categoria').text()).toBe('Cambio/Instalación de Switch Industrial')
    expect(w.find('.detalle').text()).toContain('Concentradora 1 · Chancado Primario · Redes')
    expect(w.find('.detalle').text()).toContain('DN')
  })

  it('lista las órdenes de la tarea con la letra de su estado y su número', async () => {
    const w = await montar()
    await clic(filas(w)[0].find('td.col-det'))

    const dias = w.findAll('.detalle-dias li')
    expect(dias).toHaveLength(4)
    expect(dias.map((d) => d.find('.muestra').text())).toEqual(['P', 'R', 'D', 'P'])
    expect(dias[0].text()).toContain('#7001')
    expect(dias[1].text()).toContain('Miércoles 18/11/2026')
  })

  it('al hacer clic en un día se marca ese día en la lista', async () => {
    const w = await montar()
    await clic(filas(w)[0].findAll('td.celda .orden')[2]) // el 19, en D

    const actual = w.findAll('.detalle-dias li').filter((li) => li.classes('actual'))
    expect(actual).toHaveLength(1)
    expect(actual[0].text()).toContain('Jueves 19/11/2026')
  })

  it('muestra el reporte, el término y la causa raíz cuando la hay', async () => {
    const w = await montar()
    await clic(filas(w)[1].find('td.col-det'))

    const texto = w.find('.detalle').text()
    expect(texto).toContain('2026-11-17')   // reporte
    expect(texto).toContain('2026-11-18')   // término
  })

  it('una correctiva sin término se describe como abierta', async () => {
    const w = await montar()
    await clic(filas(w)[0].find('td.col-det'))

    expect(w.find('.detalle').text()).toContain('abierta')
  })

  it('resalta la fila de la tarea abierta', async () => {
    const w = await montar()
    await clic(filas(w)[0].find('td.col-det'))

    expect(filas(w)[0].classes()).toContain('resaltada')
    expect(filas(w)[1].classes()).not.toContain('resaltada')
  })

  it('se cierra con su botón y con un clic afuera, sin cerrar el gráfico', async () => {
    const w = await montar()
    await clic(filas(w)[0].find('td.col-det'))
    await w.find('.detalle .btn-close').trigger('click')
    expect(w.find('.detalle').exists()).toBe(false)

    await clic(filas(w)[0].find('td.col-det'))
    await w.find('.detalle-capa').trigger('click')

    expect(w.find('.detalle').exists()).toBe(false)
    expect(w.emitted('close')).toBeUndefined()
    expect(w.find('.gantt').exists()).toBe(true)
  })

  it('sigue siendo de solo lectura: el detalle no tiene campos', async () => {
    const w = await montar()
    await clic(filas(w)[0].find('td.col-det'))

    expect(w.find('.detalle').findAll('input')).toHaveLength(0)
    expect(w.find('.detalle').findAll('select')).toHaveLength(0)
  })
})

describe('GanttCorrectivasModal: lectura en vivo', () => {
  it('el botón Actualizar vuelve a pedir los datos sin cerrar el gráfico', async () => {
    const w = await montar()
    const antes = api.get.mock.calls.length

    await w.findAll('.btn-plano').find((b) => b.text().includes('Actualizar')).trigger('click')
    await flushPromises()

    expect(api.get.mock.calls.length).toBe(antes + 2) // taskp + taskcatalogs
    expect(w.emitted('close')).toBeUndefined()
  })

  it('muestra la hora de la última lectura', async () => {
    expect((await montar()).find('.actualizado').text()).toMatch(/\d{1,2}:\d{2}/)
  })
})
