// Celdas con texto largo en ExcelGrid: las descripciones de los incidentes no entran en una línea.
// Antes se recortaban sin aviso (las celdas tienen `overflow: hidden; white-space: nowrap` y el
// ancho automático tope es 400px), así que el operador no podía leer la tarea.
import { beforeAll, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import ExcelGrid from '../src/components/ExcelGrid.vue'

beforeAll(() => {
  HTMLCanvasElement.prototype.getContext = () => ({ font: '', measureText: (t) => ({ width: String(t).length * 7 }) })
})

const headers = ['Planta', 'Área', 'Sistema', 'Equipo', 'Tarea', 'Turno', 'Estado']
const DESCRIPCION = '[C] Apagar clientes de control por trabajos de contratistas en la sala eléctrica'
const data = [
  ['Concentradora 1', 'Relaves C1', 'DCS', 'Cliente de control', DESCRIPCION, 'DN', '2'],
]

const montar = async (columnsConfig = {}) => {
  const wrapper = mount(ExcelGrid, { props: { headers, data, columnsConfig }, attachTo: document.body })
  await nextTick() // initGrid corre en onMounted: sin esto la tabla todavía no tiene filas
  return wrapper
}
const celda = (w, c) => w.findAll('.excel-table tbody tr')[0].findAll('td')[c]
// El ancho de columna se escribe como estilo en línea en el <th>, no en las celdas.
const encabezado = (w, c) => w.findAll('.excel-table thead th')[c]

describe('ExcelGrid: texto largo en una celda', () => {
  it('el contenido se ofrece como tooltip, aunque la celda lo recorte', async () => {
    const w = await montar()

    expect(celda(w, 4).attributes('title')).toBe(DESCRIPCION)
  })

  it('el tooltip no tapa la ayuda de una columna calculada', async () => {
    const w = await montar({ 4: { formula: { inputs: [5], editable: true, compute: () => 1, description: 'Se calcula solo' } } })

    expect(celda(w, 4).attributes('title')).toBe('Se calcula solo')
  })

  it('una celda vacía no deja un tooltip vacío colgando', async () => {
    const w = mount(ExcelGrid, { props: { headers, data: [['', '', '', '', '', '', '2']], columnsConfig: {} } })
    await nextTick()

    expect(w.findAll('.excel-table tbody tr')[0].findAll('td')[4].attributes('title')).toBeFalsy()
  })

  it('con wrap: true la celda reparte el texto en varias líneas', async () => {
    const w = await montar({ 4: { wrap: true } })

    expect(celda(w, 4).classes()).toContain('cell-wrap')
    // Las demás columnas siguen en una sola línea.
    expect(celda(w, 3).classes()).not.toContain('cell-wrap')
  })

  it('width fija el ancho de la columna en lugar de calcularlo por el texto', async () => {
    const w = await montar({ 4: { wrap: true, width: 420 } })

    expect(encabezado(w, 4).attributes('style')).toContain('420px')
  })

  it('sin width, el ancho se sigue calculando y topea en 400px', async () => {
    const w = await montar({ 4: { wrap: true } })

    // measureText del mock da 7px por carácter: la descripción pasa de 400px y se topea ahí.
    expect(encabezado(w, 4).attributes('style')).toContain('400px')
  })
})
