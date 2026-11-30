<template>
  <!-- Gantt de tareas correctivas, de SOLO LECTURA. Es el mismo gráfico que el PDF A3:
       una fila por correctiva, una celda por día, agrupadas por planta · área · sistema. -->
  <div v-if="desde && hasta" class="modal-backdrop" @click.self="cerrar">
    <div class="modal-dialog">
      <div class="modal-header">
        <div>
          <h3>📊 Gantt de tareas correctivas</h3>
          <p class="rango">
            {{ formatoLargo(desde) }} al {{ formatoLargo(hasta) }}
            <span v-if="!cargando && !error"> · {{ resumen.tareas }} tareas · {{ resumen.ordenes }} órdenes de trabajo</span>
          </p>
        </div>
        <div class="acciones">
          <span class="chip chip-p" v-if="resumen.P">P {{ resumen.P }}</span>
          <span class="chip chip-r" v-if="resumen.R">R {{ resumen.R }}</span>
          <span class="chip chip-d" v-if="resumen.D">D {{ resumen.D }}</span>
          <!-- El estado se mira acá, en vivo: esto lo vuelve a pedir sin cerrar el gráfico. -->
          <span class="actualizado" v-if="actualizado">actualizado {{ actualizado }}</span>
          <button class="btn-plano" @click="cargar" :disabled="cargando" title="Volver a leer el estado de las tareas">
            ⟳ Actualizar
          </button>
          <button class="btn-plano" @click="imprimir" :disabled="cargando || !!error || filas.length === 0"
                  title="Imprimir u obtener el PDF A3 con el mismo formato">
            🖨 A3
          </button>
          <button class="btn-close" @click="cerrar">✕</button>
        </div>
      </div>

      <div class="modal-body">
        <p v-if="cargando" class="estado">Cargando las tareas correctivas…</p>
        <p v-else-if="error" class="estado error">{{ error }}</p>
        <p v-else-if="filas.length === 0" class="estado">
          No hay tareas correctivas programadas en este rango.
        </p>

        <table v-else class="gantt">
          <thead>
            <tr>
              <th class="col-cat">Categoría de la tarea</th>
              <th class="col-det">Detalle</th>
              <th class="col-eq">Equipo · turno</th>
              <th v-for="dia in dias" :key="dia.iso" class="col-dia" :class="{ finde: dia.finde }">
                <span class="dia-nombre">{{ dia.nombre }}</span>
                <strong>{{ dia.corto }}</strong>
              </th>
            </tr>
            <tr class="totales">
              <th colspan="3">Actividades por día</th>
              <th v-for="dia in dias" :key="'t-' + dia.iso" class="col-dia" :class="{ finde: dia.finde }">
                {{ porDia[dia.iso] || '·' }}
              </th>
            </tr>
          </thead>
          <tbody>
            <template v-for="grupo in grupos" :key="grupo.nombre">
              <tr class="grupo">
                <td :colspan="3 + dias.length">
                  {{ grupo.nombre }} <span class="cuenta">({{ grupo.filas.length }} tarea(s))</span>
                </td>
              </tr>
              <tr v-for="fila in grupo.filas" :key="fila.id"
                  :class="{ resaltada: detalle && detalle.fila.id === fila.id }">
                <td class="col-cat categoria" :title="fila.categoria">{{ fila.categoria }}</td>
                <!-- La descripción va recortada; el texto completo se ve en el detalle emergente. -->
                <td class="col-det pulsable" :title="fila.descripcion"
                    @click="abrirDetalle(fila, null, $event)">
                  {{ resumirTarea(fila.descripcion, 70).texto }}
                  <span v-if="resumirTarea(fila.descripcion, 70).recortado" class="ver-mas">ver</span>
                </td>
                <td class="col-eq">
                  <span class="equipo">{{ fila.equipo || '(sin equipo)' }}</span>
                  <strong v-if="fila.turno" class="turno">{{ fila.turno }}</strong>
                </td>
                <td v-for="dia in dias" :key="fila.id + dia.iso" class="col-dia celda" :class="{ finde: dia.finde }">
                  <span
                    v-if="fila.porDia[dia.iso]"
                    class="orden pulsable"
                    :class="['e-' + claseEstado(fila.porDia[dia.iso].estado),
                             { activa: detalle && detalle.fila.id === fila.id && detalle.dia === dia.iso }]"
                    :title="ayuda(fila, dia)"
                    @click="abrirDetalle(fila, dia.iso, $event)"
                  >{{ fila.porDia[dia.iso].estado }}</span>
                </td>
              </tr>
            </template>
          </tbody>
        </table>
      </div>

      <div class="modal-footer">
        <span class="leyenda">
          Cada celda es una orden de trabajo de un día. La letra indica el estado:
          <i class="muestra e-P">P</i> Pendiente
          <i class="muestra e-R">R</i> Realizada
          <i class="muestra e-D">D</i> Deshabilitada
          · Turno: D = día · N = noche · DN = día y noche
          · <strong>Clic en una tarea o en un día para ver el detalle completo.</strong>
        </span>
      </div>

      <!-- DETALLE DE LA TAREA -->
      <!-- La descripción no entra en la fila, así que el texto completo se lee acá, sin salir del
           gráfico. Mismo formato que el PDF: categoría arriba, detalle, ubicación y los días con la
           letra de su estado. Es de solo lectura. -->
      <div v-if="detalle" class="detalle-capa" @click="detalle = null">
        <div class="detalle" :style="{ left: detalle.x + 'px', top: detalle.y + 'px' }" @click.stop>
          <div class="detalle-cabecera">
            <span class="detalle-categoria">{{ detalle.fila.categoria }}</span>
            <button class="btn-close" @click="detalle = null">✕</button>
          </div>

          <p class="detalle-descripcion">{{ detalle.fila.descripcion || '(sin descripción)' }}</p>

          <dl class="detalle-datos">
            <dt>Ubicación</dt><dd>{{ detalle.fila.grupo }}</dd>
            <dt>Equipo</dt><dd>{{ detalle.fila.equipo || '(sin equipo)' }}</dd>
            <dt>Turno</dt><dd>{{ detalle.fila.turno || '—' }}</dd>
            <dt>Prioridad</dt><dd>{{ etiquetaPrioridad(detalle.fila.prioridad) }}</dd>
            <dt>Reporte</dt><dd>{{ detalle.fila.inicio || '—' }}</dd>
            <dt>Término</dt><dd>{{ detalle.fila.termino || 'abierta' }}</dd>
            <template v-if="detalle.fila.causaRaiz">
              <dt>Causa raíz</dt><dd>{{ detalle.fila.causaRaiz }}</dd>
            </template>
          </dl>

          <p class="detalle-titulo-dias">Órdenes de trabajo programadas</p>
          <ul class="detalle-dias">
            <li v-for="orden in ordenesDe(detalle.fila)" :key="orden.id"
                :class="{ actual: orden.iso === detalle.dia }">
              <i class="muestra" :class="'e-' + claseEstado(orden.estado)">{{ orden.estado }}</i>
              <span class="dia">{{ formatoLargo(orden.iso) }}</span>
              <span class="numero">#{{ orden.id }}</span>
            </li>
          </ul>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { api } from '../api';
import { resumirTarea, turnoVisible } from '../utils/resumenTarea';

const props = defineProps({
  // Rango a mostrar, en 'YYYY-MM-DD'. null = modal cerrado.
  desde: { type: String, default: null },
  hasta: { type: String, default: null },
});
const emit = defineEmits(['close']);

const DIAS_ES = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo'];

const cargando = ref(false);
const error = ref('');
const filas = ref([]);
const actualizado = ref('');

const aFecha = (texto) => {
  const [a, m, d] = String(texto).split('-').map(Number);
  return new Date(a, m - 1, d);
};
const aTexto = (f) => `${f.getFullYear()}-${String(f.getMonth() + 1).padStart(2, '0')}-${String(f.getDate()).padStart(2, '0')}`;
const formatoLargo = (iso) => {
  const f = aFecha(iso);
  return `${DIAS_ES[(f.getDay() + 6) % 7]} ${f.getDate()}/${f.getMonth() + 1}/${f.getFullYear()}`;
};

const dias = computed(() => {
  if (!props.desde || !props.hasta) return [];
  const salida = [];
  for (let f = aFecha(props.desde); aTexto(f) <= props.hasta; f.setDate(f.getDate() + 1)) {
    const n = (f.getDay() + 6) % 7;
    salida.push({
      iso: aTexto(f),
      nombre: DIAS_ES[n].slice(0, 3),
      corto: `${String(f.getDate()).padStart(2, '0')}/${String(f.getMonth() + 1).padStart(2, '0')}`,
      finde: n >= 5,
    });
  }
  return salida;
});

const grupos = computed(() => {
  const mapa = new Map();
  for (const fila of filas.value) {
    if (!mapa.has(fila.grupo)) mapa.set(fila.grupo, []);
    mapa.get(fila.grupo).push(fila);
  }
  // Dentro de cada grupo, por categoría: así quedan juntas las tareas del mismo tipo.
  for (const lista of mapa.values()) {
    lista.sort((a, b) => (a.categoria.localeCompare(b.categoria) || a.descripcion.localeCompare(b.descripcion)));
  }
  return [...mapa.entries()].sort((a, b) => a[0].localeCompare(b[0]))
    .map(([nombre, lista]) => ({ nombre, filas: lista }));
});

const porDia = computed(() => {
  const cuenta = {};
  for (const fila of filas.value) {
    for (const iso of Object.keys(fila.porDia)) cuenta[iso] = (cuenta[iso] || 0) + 1;
  }
  return cuenta;
});

const resumen = computed(() => {
  const r = { tareas: filas.value.length, ordenes: 0, P: 0, R: 0, D: 0 };
  for (const fila of filas.value) {
    for (const orden of Object.values(fila.porDia)) {
      r.ordenes++;
      if (orden.estado in r) r[orden.estado]++;
    }
  }
  return r;
});

const claseEstado = (estado) => (['P', 'R', 'D'].includes(estado) ? estado : 'otro');

const ayuda = (fila, dia) => {
  const orden = fila.porDia[dia.iso];
  return [
    fila.descripcion,
    `Categoría: ${fila.categoria}`,
    `Orden de trabajo #${orden.id}`,
    `Día: ${dia.iso}`,
    `Estado: ${orden.estado}`,
    fila.turno ? `Turno: ${fila.turno}` : '',
    fila.rango,
  ].filter(Boolean).join('\n');
};

const cerrar = () => emit('close');
const imprimir = () => window.print();

// --- DETALLE DE UNA TAREA ---
// { fila, dia (iso o null), x, y }. La posición se calcula del clic y se recorta para que el
// cuadro no se salga de la ventana.
const detalle = ref(null);
const ANCHO_DETALLE = 420;
const ALTO_DETALLE = 340;

const abrirDetalle = (fila, dia, evento) => {
  const x = Math.max(8, Math.min(evento.clientX + 12, window.innerWidth - ANCHO_DETALLE - 8));
  const y = Math.max(8, Math.min(evento.clientY + 12, window.innerHeight - ALTO_DETALLE - 8));
  detalle.value = { fila, dia, x, y };
};

// Los días de una tarea, ordenados, para listarlos en el detalle.
const ordenesDe = (fila) => Object.entries(fila.porDia)
  .map(([iso, orden]) => ({ iso, ...orden }))
  .sort((a, b) => a.iso.localeCompare(b.iso));

const PRIORIDADES = { 1: '1 · Alta', 2: '2 · Media', 3: '3 · Baja' };
const etiquetaPrioridad = (p) => PRIORIDADES[p] || (p ? String(p) : '—');

// Escape cierra primero el detalle y después el gráfico.
const alPresionarTecla = (e) => {
  if (e.key !== 'Escape' || !props.desde) return;
  if (detalle.value) detalle.value = null;
  else cerrar();
};
onMounted(() => window.addEventListener('keydown', alPresionarTecla));
onBeforeUnmount(() => window.removeEventListener('keydown', alPresionarTecla));

async function cargar() {
  if (!props.desde || !props.hasta) return;
  cargando.value = true;
  error.value = '';
  filas.value = [];
  try {
    // Se piden las instancias del rango y el catálogo: la categoría es la DESCRIPCIÓN del catálogo
    // ("Cambio/Instalación de Switch Industrial"); su nombre es un código ("Cambio 036").
    const [instRes, catRes] = await Promise.all([
      api.get('taskp/', { params: { date__gte: props.desde, date__lte: props.hasta, page_size: 2000, ordering: 'date' } }),
      api.get('taskcatalogs/', { params: { page_size: 10000 } }),
    ]);
    const instancias = instRes.data.results || instRes.data || [];
    const catalogos = Object.fromEntries((catRes.data.results || catRes.data || []).map((c) => [c.id, c]));

    const mapa = new Map();
    for (const inst of instancias) {
      const c = inst.corrective_task;
      if (!c) continue; // solo correctivas, igual que el PDF
      if (!mapa.has(c.id)) {
        const cat = catalogos[c.task_catalog] || {};
        mapa.set(c.id, {
          id: c.id,
          categoria: cat.description || cat.name || c.task_catalog_name || '(sin categoría)',
          descripcion: c.description || '',
          equipo: [c.equipo, c.equipo_desc].filter(Boolean).join(' '),
          turno: turnoVisible(c.turno),
          grupo: [c.planta, c.area, c.sistema].map((x) => x || '(sin dato)').join(' · '),
          rango: c.creation_date ? `Correctiva: ${c.creation_date} → ${c.completion_date || 'abierta'}` : '',
          inicio: c.creation_date || '',
          termino: c.completion_date || '',
          prioridad: c.priority,
          causaRaiz: c.root_cause || '',
          porDia: {},
        });
      }
      mapa.get(c.id).porDia[inst.date] = {
        id: inst.id,
        estado: (inst.estado && inst.estado.estado_nombre) || '?',
      };
    }
    filas.value = [...mapa.values()];
    actualizado.value = new Date().toLocaleTimeString('es-PE', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  } catch (e) {
    console.error(e);
    error.value = 'No se pudieron cargar las tareas correctivas del rango.';
  } finally {
    cargando.value = false;
  }
}

watch(() => [props.desde, props.hasta], () => { detalle.value = null; cargar(); }, { immediate: true });
</script>

<style scoped>
.modal-backdrop {
  position: fixed; top: 0; left: 0; width: 100vw; height: 100vh;
  background: rgba(15, 23, 42, 0.5); display: flex; justify-content: center; align-items: center;
  z-index: 1200; padding: 12px;
}
.modal-dialog {
  background: #fff; border-radius: 12px; width: 99%; height: 95vh;
  display: flex; flex-direction: column; box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.2);
  overflow: hidden;
}
.modal-header {
  padding: 12px 18px; background: #f8fafc; border-bottom: 1px solid #e2e8f0;
  display: flex; justify-content: space-between; align-items: center; gap: 16px;
}
.modal-header h3 { margin: 0; font-size: 1.1rem; color: #0f172a; }
.rango { margin: 2px 0 0; font-size: 0.8rem; color: #64748b; }
.acciones { display: flex; align-items: center; gap: 8px; }
.chip { font-size: 0.75rem; font-weight: 600; padding: 3px 10px; border-radius: 999px; background: #e9ecef; color: #495057; }
.chip-p { background: #fff3cd; color: #856404; }
.chip-r { background: #d4edda; color: #155724; }
.chip-d { background: #e2e3e5; color: #41464b; }
.btn-close { background: transparent; border: none; font-size: 1.2rem; cursor: pointer; color: #64748b; }

.modal-body { flex: 1; overflow: auto; padding: 0; background: #fff; }
.estado { padding: 32px; text-align: center; color: #64748b; }
.estado.error { color: #991b1b; }

.gantt { border-collapse: collapse; width: 100%; font-size: 0.72rem; }
.gantt th, .gantt td { border-bottom: 1px solid #eef0f2; padding: 2px 6px; }
.gantt thead th {
  position: sticky; top: 0; z-index: 2; background: #f8f9fa; text-align: left;
  font-size: 0.68rem; text-transform: uppercase; letter-spacing: 0.03em; color: #6b7280;
  border-bottom: 1px solid #d1d5db;
}
.gantt thead tr.totales th { top: 34px; background: #fff; font-size: 0.7rem; text-transform: none; }
.col-cat { min-width: 190px; max-width: 230px; }
.col-det { min-width: 240px; }
.col-eq { min-width: 140px; white-space: nowrap; }
.col-dia { width: 54px; text-align: center; }
.col-dia.finde { background: #fafafa; }
.dia-nombre { display: block; font-weight: 400; }
.categoria { font-weight: 700; color: #1f2937; }
.col-det { color: #374151; }
.equipo { color: #6b7280; }
.turno { margin-left: 6px; color: #374151; }
tr.grupo td { background: #eceff2; font-weight: 700; color: #1f2937; }
tr.grupo .cuenta { color: #6b7280; font-weight: 600; }
tbody tr:hover td { background: #fcfdff; }

/* Una orden de trabajo. El color NO alcanza: los tres rellenos de estado son pastel y el validador
   de paletas los marca como indistinguibles (peor par ΔE 3.8 con visión normal, y en blanco y negro
   son el mismo tono). Por eso cada celda lleva la letra y un borde propio. */
.orden {
  display: block; border: 1px solid; border-radius: 3px; font-weight: 700;
  font-size: 0.68rem; line-height: 1.5; color: #1f2937;
}
.e-P { background: #fff3cd; border-color: #b8860b; }
.e-R { background: #d4edda; border-color: #1e7e34; }
.e-D { background: #e2e3e5; border-color: #6c757d; }
.e-otro { background: #e7f1ff; border-color: #2c5f9e; }

/* --- Detalle de la tarea --- */
.pulsable { cursor: pointer; }
.col-det.pulsable:hover { text-decoration: underline; }
.ver-mas {
  font-size: 0.62rem; font-weight: 700; color: #0d6efd; border: 1px solid #bfdbfe;
  border-radius: 3px; padding: 0 4px; margin-left: 4px; vertical-align: 1px;
}
tbody tr.resaltada td { background: #f1f6ff; }
.orden.activa { outline: 2px solid #0d6efd; outline-offset: 1px; }

.detalle-capa { position: fixed; inset: 0; z-index: 1300; }
.detalle {
  position: fixed; width: 420px; max-height: 70vh; overflow: auto;
  background: #fff; border: 1px solid #cbd5e1; border-radius: 8px;
  box-shadow: 0 12px 24px rgba(15, 23, 42, 0.18); padding: 12px 14px;
  font-size: 0.78rem; color: #1f2937;
}
.detalle-cabecera { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
.detalle-categoria { font-weight: 700; font-size: 0.85rem; }
.detalle-descripcion {
  margin: 8px 0 10px; padding: 8px 10px; background: #f8fafc; border-left: 3px solid #0d6efd;
  border-radius: 4px; line-height: 1.35; white-space: pre-line;
}
.detalle-datos {
  display: grid; grid-template-columns: 90px 1fr; gap: 2px 10px; margin: 0 0 10px;
}
.detalle-datos dt { color: #6b7280; font-weight: 600; }
.detalle-datos dd { margin: 0; }
.detalle-titulo-dias { margin: 0 0 4px; color: #6b7280; font-weight: 600; font-size: 0.72rem; }
.detalle-dias { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 3px; }
.detalle-dias li { display: flex; align-items: center; gap: 8px; padding: 2px 4px; border-radius: 4px; }
.detalle-dias li.actual { background: #f1f6ff; font-weight: 600; }
.detalle-dias .dia { flex: 1; }
.detalle-dias .numero { color: #6b7280; font-size: 0.72rem; }

.actualizado { font-size: 0.72rem; color: #94a3b8; }
.btn-plano {
  padding: 6px 10px; border: 1px solid #cbd5e1; border-radius: 6px; background: #fff;
  font-size: 0.78rem; font-weight: 600; color: #334155; cursor: pointer;
}
.btn-plano:disabled { opacity: 0.5; cursor: default; }

.modal-footer {
  padding: 8px 18px; background: #f8fafc; border-top: 1px solid #e2e8f0;
  font-size: 0.74rem; color: #64748b;
}
.muestra {
  display: inline-block; min-width: 18px; text-align: center; border: 1px solid; border-radius: 3px;
  font-style: normal; font-weight: 700; font-size: 0.68rem; color: #1f2937; margin: 0 2px 0 8px;
}

/* Impresión: A3 horizontal, como el PDF. Se imprime solo el gráfico. */
@media print {
  .modal-backdrop { position: static; background: none; padding: 0; display: block; }
  .modal-dialog { width: 100%; height: auto; box-shadow: none; border-radius: 0; }
  .acciones, .btn-close, .detalle-capa { display: none; }
  .modal-body { overflow: visible; }
  .gantt thead th { position: static; }
  @page { size: A3 landscape; margin: 8mm; }
}
</style>
