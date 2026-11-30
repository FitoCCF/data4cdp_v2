// columnsConfig[c].hideEmptySelect: en el calendario semanal cada fila tiene siete columnas de
// Estado, una por día, y los días en que la tarea no está programada llegan vacíos. La grilla
// mostraba igual el selector R/P/X en esas celdas, invitando a marcar un estado que no se guarda
// (el guardado va por los ids de `_taskIds`, y ahí no hay ninguno para ese día).
import { beforeAll, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import ExcelGrid from '../src/components/ExcelGrid.vue'

beforeAll(() => {
  HTMLCanvasElement.prototype.getContext = () => ({ font: '', measureText: (t) => ({ width: String(t).length * 7 }) })
})

const headers = ['Tarea', 'Turno L', 'Estado L', 'Turno M', 'Estado M']
const ESTADOS = [{ label: 'R', value: '1' }, { label: 'P', value: '2' }, { label: 'X', value: '3' }]
// Programada el lunes (estado P), sin programar el martes.
const data = [['Cambio de sensor', 'D', '2', '', '']]

const montar = async ({ config, editar = true } = {}) => {
  const wrapper = mount(ExcelGrid, {
    props: { headers, data, columnsConfig: config },
    attachTo: document.body,
  })
  await nextTick()
  if (editar) await wrapper.findAll('button').find((b) => b.text() === 'Habilitar Edición').trigger('click')
  return wrapper
}
const celda = (w, c, conIndice = true) => w.findAll('.excel-table tbody tr')[0].findAll('td')[c + (conIndice ? 1 : 0)]

const CON_BANDERA = {
  2: { type: 'select', hideEmptySelect: true, options: ESTADOS },
  4: { type: 'select', hideEmptySelect: true, options: ESTADOS },
}
const SIN_BANDERA = {
  2: { type: 'select', options: ESTADOS },
  4: { type: 'select', options: ESTADOS },
}

describe('ExcelGrid: celdas de un día sin tarea programada', () => {
  it('la celda vacía no muestra el selector de estado', async () => {
    const w = await montar({ config: CON_BANDERA })

    expect(celda(w, 4).find('select').exists()).toBe(false)
    expect(celda(w, 4).text()).toBe('')
  })

  it('la celda del día programado sí lo muestra, con su valor', async () => {
    const w = await montar({ config: CON_BANDERA })

    const select = celda(w, 2).find('select')
    expect(select.exists()).toBe(true)
    expect(select.element.value).toBe('2')
  })

  it('sin la bandera el comportamiento no cambia: la celda vacía ofrece el selector', async () => {
    const w = await montar({ config: SIN_BANDERA })

    expect(celda(w, 4).find('select').exists()).toBe(true)
  })

  it('en modo lectura la celda sin programar también queda vacía', async () => {
    const w = await montar({ config: CON_BANDERA, editar: false })

    // Sin modo edición no hay columna de índice, así que la celda es una menos.
    expect(celda(w, 4, false).text()).toBe('')
    expect(celda(w, 2, false).text()).toBe('P') // la etiqueta del valor '2'
  })

  it('la celda sin programar se explica con un tooltip', async () => {
    const w = await montar({ config: CON_BANDERA })

    expect(celda(w, 4).attributes('title')).toBe('Sin tarea programada')
  })

  const pegar = async (w, c, texto) => {
    const td = celda(w, c)
    td.element.focus()
    const evento = new Event('paste', { bubbles: true, cancelable: true })
    evento.clipboardData = { getData: () => texto }
    td.element.dispatchEvent(evento)
    await nextTick()
  }

  it('al pegar en una celda sin programar no se le mete un estado', async () => {
    const w = await montar({ config: CON_BANDERA })
    await pegar(w, 4, 'R')

    expect(celda(w, 4).find('select').exists()).toBe(false)
    expect(celda(w, 4).text()).toBe('')
  })

  it('pegar en el día que sí está programado sigue funcionando', async () => {
    const w = await montar({ config: CON_BANDERA })
    await pegar(w, 2, 'R')

    expect(celda(w, 2).find('select').element.value).toBe('1') // 'R' -> valor '1'
  })
})
