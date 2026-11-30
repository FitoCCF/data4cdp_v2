// columnsConfig[c].readOnly en ExcelGrid. Varias vistas ya lo pasaban (la jerarquía de equipo en
// Tareas Programadas, los textos del calendario) pero la grilla no lo miraba: al habilitar edición
// se podía escribir encima de datos que el guardado no manda, y el cambio se perdía al recargar.
// También se comprueba cellDblClick, que agrega la columna al doble clic.
import { beforeAll, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import ExcelGrid from '../src/components/ExcelGrid.vue'

beforeAll(() => {
  HTMLCanvasElement.prototype.getContext = () => ({ font: '', measureText: (t) => ({ width: String(t).length * 7 }) })
  if (!('innerText' in HTMLElement.prototype)) {
    Object.defineProperty(HTMLElement.prototype, 'innerText', {
      get() { return this.textContent }, set(v) { this.textContent = v }, configurable: true,
    })
  }
})

const headers = ['ID', 'Planta', 'Tarea', 'Turno', 'Estado']
const ESTADOS = [{ label: 'R', value: '1' }, { label: 'P', value: '2' }, { label: 'X', value: '3' }]
// Como el calendario: todo de solo lectura menos el Estado.
const columnsConfig = {
  1: { readOnly: true },
  2: { readOnly: true },
  3: { readOnly: true },
  4: { type: 'select', options: ESTADOS },
}
const data = [['7492', 'Concentradora 1', '[C] Cambio de sensor', 'DN', '2']]

const montar = async (config = columnsConfig, editar = true) => {
  const wrapper = mount(ExcelGrid, { props: { headers, data, columnsConfig: config }, attachTo: document.body })
  await nextTick()
  if (editar) await wrapper.findAll('button').find((b) => b.text() === 'Habilitar Edición').trigger('click')
  return wrapper
}
const celda = (w, c) => w.findAll('.excel-table tbody tr')[0].findAll('td')[c + 1] // +1 por la columna '#'

describe('ExcelGrid: columnas de solo lectura', () => {
  it('en modo edición las columnas readOnly no son editables', async () => {
    const w = await montar()

    expect(celda(w, 1).attributes('contenteditable')).toBe('false')
    expect(celda(w, 2).attributes('contenteditable')).toBe('false')
    expect(celda(w, 3).attributes('contenteditable')).toBe('false')
    expect(celda(w, 1).classes()).toContain('read-only')
  })

  it('una columna sin readOnly sigue siendo editable', async () => {
    const w = await montar({ 4: { type: 'select', options: ESTADOS } })

    expect(celda(w, 2).attributes('contenteditable')).toBe('true')
  })

  it('la columna de estado sigue teniendo su desplegable', async () => {
    const w = await montar()

    expect(celda(w, 4).find('select').exists()).toBe(true)
    expect(celda(w, 4).findAll('option').map((o) => o.text())).toContain('P')
  })

  it('un desplegable marcado readOnly muestra la etiqueta en vez del select', async () => {
    const w = await montar({ 4: { type: 'select', options: ESTADOS, readOnly: true } })

    expect(celda(w, 4).find('select').exists()).toBe(false)
    expect(celda(w, 4).text()).toBe('P') // la etiqueta del valor '2'
  })

  it('al pegar no se escribe en una columna de solo lectura', async () => {
    const w = await montar()
    const td = celda(w, 1)
    td.element.focus()
    const evento = new Event('paste', { bubbles: true, cancelable: true })
    evento.clipboardData = { getData: () => 'PEGADO\tTAMBIEN PEGADO' }
    td.element.dispatchEvent(evento)
    await nextTick()

    const fila = w.findComponent(ExcelGrid).vm // la propia grilla
    expect(fila).toBeTruthy()
    expect(celda(w, 1).text()).toBe('Concentradora 1')
    expect(celda(w, 2).text()).toBe('[C] Cambio de sensor')
  })

  it('F2 no entra a editar una columna de solo lectura', async () => {
    const w = await montar()
    const sel = window.getSelection()
    if (sel) sel.removeAllRanges()

    await celda(w, 2).trigger('keydown', { key: 'F2' })
    await nextTick()

    expect(window.getSelection().rangeCount).toBe(0)
  })
})

describe('ExcelGrid: doble clic con la columna', () => {
  it('cellDblClick informa la columna y la fila', async () => {
    const w = await montar()
    await celda(w, 2).trigger('dblclick')

    const evento = w.emitted('cellDblClick')
    expect(evento).toHaveLength(1)
    expect(evento[0][0].colIndex).toBe(2)
    expect(evento[0][0].index).toBe(0)
    expect(evento[0][0].row[2]).toBe('[C] Cambio de sensor')
  })

  it('rowDblClick se sigue emitiendo: no se corta la propagación', async () => {
    const w = await montar()
    await celda(w, 2).trigger('dblclick')

    expect(w.emitted('rowDblClick')).toHaveLength(1)
  })
})
