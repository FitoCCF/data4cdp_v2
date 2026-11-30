// Pruebas de F2 en ExcelGrid: entrar a editar la celda activa dejando el cursor al final de lo que
// ya tiene, como en Excel. Antes, al navegar con las flechas el navegador deja el cursor al principio
// de la celda y lo que se escribía quedaba delante del valor viejo.
import { beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ExcelGrid from '../src/components/ExcelGrid.vue'

beforeAll(() => {
  HTMLCanvasElement.prototype.getContext = () => ({ font: '', measureText: (t) => ({ width: String(t).length * 7 }) })
  if (!('innerText' in HTMLElement.prototype)) {
    Object.defineProperty(HTMLElement.prototype, 'innerText', {
      get() { return this.textContent }, set(v) { this.textContent = v }, configurable: true,
    })
  }
})

const headers = ['ID DB', 'CÓDIGO', 'SECCIÓN', 'TARA', 'PESO TOTAL', '% SÓLIDOS']
const columnsConfig = {
  2: { type: 'select', options: [{ value: 50, label: 'Sección 3' }, { value: 51, label: 'Sección 4' }] },
  // Columna calculada que solo escribe la fórmula: F2 no debe entrar a editarla.
  5: { formula: { inputs: [3, 4], editable: false, compute: () => 0 } },
}
const filas = () => [
  [10, '26501', 50, '114.5', '1035.5', '32.57'],
  [11, '26502', 51, '110.0', '1000.0', '31.00'],
]

const montar = async ({ edicion = true, data = filas(), config = columnsConfig } = {}) => {
  const wrapper = mount(ExcelGrid, {
    props: { headers, data, columnsConfig: config },
    attachTo: document.body,
  })
  if (edicion) await wrapper.findAll('button').find((b) => b.text() === 'Habilitar Edición').trigger('click')
  return wrapper
}
const celda = (w, r, c) => w.findAll('.excel-table tbody tr')[r].findAll('td')[c + 1]
// F2 sobre una celda, como lo recibe el navegador cuando esa celda tiene el foco.
const f2 = async (w, r, c) => {
  await celda(w, r, c).trigger('keydown', { key: 'F2' })
  await flushPromises()
}
// Dónde quedó el cursor. `texto` viene sin los espacios que Vue deja alrededor de la interpolación,
// y `alFinal` dice si el cursor quedó después del último carácter de ese nodo.
const cursor = () => {
  const sel = window.getSelection()
  if (!sel || sel.rangeCount === 0) return null
  const range = sel.getRangeAt(0)
  const data = range.startContainer.data ?? ''
  return { texto: data.trim(), alFinal: range.startOffset === data.length, colapsado: range.collapsed }
}

beforeEach(() => {
  const sel = window.getSelection()
  if (sel) sel.removeAllRanges()
})

describe('ExcelGrid: F2 para editar la celda', () => {
  it('deja el cursor al final del texto de la celda', async () => {
    const w = await montar()
    await f2(w, 0, 1)

    // El cursor queda al final del valor de la celda, sin seleccionar nada.
    expect(cursor()).toEqual({ texto: '26501', alFinal: true, colapsado: true })
  })

  it('enfoca la celda', async () => {
    const w = await montar()
    await f2(w, 0, 4)

    expect(document.activeElement).toBe(celda(w, 0, 4).element)
  })

  it('oculta el cuadrito de autollenado mientras se edita', async () => {
    const w = await montar()
    // Al hacer clic la celda queda activa y muestra el cuadrito de arrastre.
    await celda(w, 0, 3).trigger('mousedown')
    expect(celda(w, 0, 3).find('.excel-fill-handle').exists()).toBe(true)

    await f2(w, 0, 3)
    expect(celda(w, 0, 3).find('.excel-fill-handle').exists()).toBe(false)
  })

  it('en una columna con desplegable enfoca el select', async () => {
    const w = await montar()
    await f2(w, 0, 2)

    expect(document.activeElement.tagName).toBe('SELECT')
    expect(document.activeElement.value).toBe('50')
  })

  it('no entra a editar la columna del id', async () => {
    const w = await montar()
    await f2(w, 0, 0)

    expect(cursor()).toBeNull()
  })

  it('no entra a editar una columna calculada bloqueada', async () => {
    const w = await montar()
    await f2(w, 0, 5)

    expect(cursor()).toBeNull()
  })

  it('no hace nada en modo solo lectura', async () => {
    const w = await montar({ edicion: false })
    await f2(w, 0, 1)

    expect(cursor()).toBeNull()
  })

  it('no entra a editar una fila de resumen', async () => {
    const resumen = ['', 'TOTAL', '', '224.5', '2035.5', '63.57']
    Object.defineProperty(resumen, 'isSummary', { value: true, enumerable: false, writable: true })
    const w = await montar({ data: [...filas(), resumen] })

    await f2(w, 2, 4)
    expect(cursor()).toBeNull()
  })

  it('con el foco fuera de la celda, F2 edita igual la celda activa', async () => {
    const w = await montar()
    // Clic en el número de fila: selecciona la fila y el foco no queda en ninguna celda.
    await celda(w, 1, 1).trigger('mousedown') // deja la celda activa
    document.body.focus()
    await w.find('.excel-table tbody tr:nth-child(2) td.row-header').trigger('click')

    // El F2 lo atiende el contenedor, no la celda.
    await w.find('.excel-container').trigger('keydown', { key: 'F2' })
    await flushPromises()

    expect(cursor()).toEqual({ texto: '26502', alFinal: true, colapsado: true })
  })

  it('el F2 de una celda no se procesa dos veces (celda y contenedor)', async () => {
    const w = await montar()
    // Si el contenedor lo volviera a atender, movería el cursor a la celda activa otra vez; el
    // resultado observable es el mismo, así que se comprueba que el evento quede marcado.
    const evento = new KeyboardEvent('keydown', { key: 'F2', bubbles: true, cancelable: true })
    celda(w, 0, 1).element.dispatchEvent(evento)
    await flushPromises()

    expect(evento.defaultPrevented).toBe(true)
  })
})
