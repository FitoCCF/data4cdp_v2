// Pruebas del botón "Duplicar" de ExcelGrid: la copia va justo debajo del original, es un registro
// nuevo (sin el id de base) y no arrastra lo que identifica al original.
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

const headers = ['ID DB', 'CÓDIGO', 'MUESTRA', 'TURNO', '% SÓLIDOS']
// Columna 2 tipo select y columna 1 con código de serie, como en Ensayos y Muestreo.
const columnsConfig = {
  1: { seriesCheck: true },
  2: { type: 'select', options: [{ value: 50, label: 'Sección 3' }, { value: 51, label: 'Sección 4' }] },
}
const filas = () => [
  [10, '26501', 50, 'A', '32.57'],
  [11, '26502', 51, 'B', '30.10'],
]

const montar = async (props = {}) => {
  const wrapper = mount(ExcelGrid, {
    props: { headers, data: filas(), columnsConfig, ...props },
    attachTo: document.body,
  })
  await wrapper.findAll('button').find((b) => b.text() === 'Habilitar Edición').trigger('click')
  return wrapper
}
const boton = (w, texto) => w.findAll('button').find((b) => b.text().startsWith(texto))
// La celda '#' de la fila: es la que selecciona la fila completa.
const seleccionar = async (w, visualIndex, ctrl = false) => {
  await w.findAll('.excel-table tbody tr')[visualIndex].find('td.row-header').trigger('click', { ctrlKey: ctrl })
}
// Lo que la grilla manda al guardar.
const alGuardar = async (w) => {
  await boton(w, 'Guardar Cambios').trigger('click')
  await boton(w, 'Sí, Guardar').trigger('click')
  return w.emitted('save').at(-1)[0]
}

describe('ExcelGrid: duplicar filas', () => {
  it('el botón aparece en modo edición y cuenta las filas seleccionadas', async () => {
    const w = await montar()

    expect(boton(w, 'Duplicar').text()).toBe('Duplicar (0)')
    expect(boton(w, 'Duplicar').attributes('disabled')).toBeDefined()

    await seleccionar(w, 0)
    expect(boton(w, 'Duplicar').text()).toBe('Duplicar (1)')
    expect(boton(w, 'Duplicar').attributes('disabled')).toBeUndefined()
  })

  it('la copia queda justo debajo del original y con los mismos valores', async () => {
    const w = await montar()
    await seleccionar(w, 0)
    await boton(w, 'Duplicar').trigger('click')
    await nextTick()

    const enviado = await alGuardar(w)
    expect(enviado).toHaveLength(3)
    expect(enviado[1]).toEqual(['', '', 50, 'A', '32.57']) // la copia, en la posición 1
    expect(enviado[0]).toEqual([10, '26501', 50, 'A', '32.57']) // el original, intacto
    expect(enviado[2]).toEqual([11, '26502', 51, 'B', '30.10'])
  })

  it('la copia no lleva el id de base: al guardar es un alta y no pisa al original', async () => {
    const w = await montar()
    await seleccionar(w, 1)
    await boton(w, 'Duplicar').trigger('click')
    await nextTick()

    const copia = (await alGuardar(w))[2]
    // Las vistas deciden POST o PUT con row[0]; si la copia trajera el 11, el PUT sobreescribiría
    // el registro original en vez de crear uno nuevo.
    expect(copia[0]).toBe('')
  })

  it('una columna con código de serie sale en blanco, para no repetir el código', async () => {
    const w = await montar()
    await seleccionar(w, 0)
    await boton(w, 'Duplicar').trigger('click')
    await nextTick()

    expect((await alGuardar(w))[1][1]).toBe('')
  })

  it('con duplicable: true el código de serie sí se copia', async () => {
    const w = await montar({ columnsConfig: { ...columnsConfig, 1: { seriesCheck: true, duplicable: true } } })
    await seleccionar(w, 0)
    await boton(w, 'Duplicar').trigger('click')
    await nextTick()

    expect((await alGuardar(w))[1][1]).toBe('26501')
  })

  it('con duplicable: false la columna sale en blanco aunque no sea de serie', async () => {
    const w = await montar({ columnsConfig: { ...columnsConfig, 3: { duplicable: false } } })
    await seleccionar(w, 0)
    await boton(w, 'Duplicar').trigger('click')
    await nextTick()

    const copia = (await alGuardar(w))[1]
    expect(copia[3]).toBe('')   // TURNO, pedido en blanco
    expect(copia[2]).toBe(50)   // el resto se copia igual
  })

  it('duplica varias filas a la vez, cada copia debajo de su original', async () => {
    const w = await montar()
    await seleccionar(w, 0)
    await seleccionar(w, 1, true) // Ctrl+clic: suma a la selección
    await boton(w, 'Duplicar').trigger('click')
    await nextTick()

    const enviado = await alGuardar(w)
    expect(enviado.map((f) => f[0])).toEqual([10, '', 11, ''])
    expect(enviado.map((f) => f[3])).toEqual(['A', 'A', 'B', 'B'])
  })

  it('la selección se limpia después de duplicar, para no duplicar dos veces de un clic doble', async () => {
    const w = await montar()
    await seleccionar(w, 0)
    await boton(w, 'Duplicar').trigger('click')
    await nextTick()

    expect(boton(w, 'Duplicar').text()).toBe('Duplicar (0)')
  })

  it('las filas de resumen no se duplican: no son registros', async () => {
    const resumen = ['', 'TOTAL', '', '', '62.67']
    Object.defineProperty(resumen, 'isSummary', { value: true, enumerable: false, writable: true })
    const w = await montar({ data: [...filas(), resumen] })

    await seleccionar(w, 2)
    expect(boton(w, 'Duplicar').text()).toBe('Duplicar (0)')
    expect(boton(w, 'Duplicar').attributes('disabled')).toBeDefined()
  })

  it('la copia no arrastra _taskId, que identifica al registro original', async () => {
    const fila = [10, '26501', 50, 'A', '32.57']
    Object.defineProperty(fila, '_taskId', { value: 777, enumerable: false, writable: true })
    const w = await montar({ data: [fila] })

    await seleccionar(w, 0)
    await boton(w, 'Duplicar').trigger('click')
    await nextTick()

    const enviado = await alGuardar(w)
    expect(enviado[0]._taskId).toBe(777)
    expect(enviado[1]._taskId).toBeUndefined()
  })

  it('con allowDuplicate en false el botón no existe (calendario semanal y mensual)', async () => {
    const w = await montar({ allowDuplicate: false })
    await seleccionar(w, 0)

    expect(boton(w, 'Duplicar')).toBeUndefined()
    expect(boton(w, 'Eliminar')).toBeDefined() // los demás botones siguen
  })
})
