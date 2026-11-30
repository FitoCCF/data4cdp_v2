<template>
  <!-- MODAL ESPECIALIZADO PARA CIERRES Y REPROGRAMACIONES DE TASKP -->
  <!-- Extraído de STasksViews.vue sin cambiarle el estilo: mismas clases, mismas pestañas.
       Lo usan la vista de Tareas Programadas y el modal diario del calendario mensual. -->
  <div v-if="item" class="modal-backdrop" @click.self="cerrar">
    <div class="modal-dialog">
      <!-- Cabecera del modal -->
      <div class="modal-header">
        <h3>📋 Gestión de Orden de Trabajo #{{ form.id || 'N/A' }}</h3>
        <button class="btn-close" @click="cerrar">✕</button>
      </div>

      <!-- Selector de pestañas dentro del modal -->
      <div class="modal-tabs">
        <button
          type="button"
          class="tab-btn"
          :class="{ active: activeTab === 'close' }"
          @click="activeTab = 'close'"
        >
          ✅ Cierre / Finalización
        </button>
        <button
          type="button"
          class="tab-btn"
          :class="{ active: activeTab === 'reschedule' }"
          @click="activeTab = 'reschedule'"
        >
          🗓️ Reprogramación / Excepción
        </button>
      </div>

      <!-- Cuerpo del formulario modal -->
      <div class="modal-body">
        <form @submit.prevent="guardar">
          <!-- INFORMACIÓN RESUMIDA DE LA TAREA PROGRAMADA -->
          <div class="task-info-card">
            <div><strong>Descripción / Catálogo:</strong> {{ descripcion }}</div>
            <div><strong>Ubicación:</strong> {{ ubicacion }}</div>
            <div>
              <strong>Tipo:</strong> {{ esCorrectiva ? 'Correctiva' : 'Preventiva' }}
              <span v-if="turno"> · <strong>Turno:</strong> {{ turno }}</span>
            </div>
          </div>

          <!-- PESTAÑA 1: CIERRE Y FINALIZACIÓN DE ORDEN DE TRABAJO -->
          <div v-if="activeTab === 'close'" class="tab-content">
            <fieldset class="form-section">
              <legend>✅ Registro de Ejecución Real y Cierre</legend>

              <div class="form-row">
                <!-- Estado de Ejecución -->
                <div class="form-group required">
                  <label for="modal-estado">Estado de Ejecución (*):</label>
                  <select id="modal-estado" v-model="form.estado_id" class="form-control" required>
                    <option v-for="e in estados" :key="e.id" :value="e.id">
                      {{ e.estado_nombre || e.name }}
                    </option>
                  </select>
                </div>

                <!-- Fecha Real de Término / Completado -->
                <div class="form-group">
                  <label for="modal-completion-date">Fecha de Término Real:</label>
                  <input id="modal-completion-date" type="date" v-model="form.completion_date" class="form-control" />
                </div>
              </div>

              <div class="form-row">
                <!-- Fecha Planificada: antes solo se mostraba como texto y no se podía corregir. -->
                <div class="form-group required">
                  <label for="modal-date">Fecha Planificada (*):</label>
                  <input id="modal-date" type="date" v-model="form.date" class="form-control" required />
                </div>

                <!-- Prioridad -->
                <div class="form-group">
                  <label for="modal-priority">Prioridad:</label>
                  <select id="modal-priority" v-model="form.priority" class="form-control">
                    <option :value="1">1 - Alta</option>
                    <option :value="2">2 - Media</option>
                    <option :value="3">3 - Baja</option>
                  </select>
                </div>
              </div>

              <!-- Día y semana se recalculan solos: la base los guarda aparte de la fecha. -->
              <p class="campo-derivado">
                Día y semana de la fecha planificada: <strong>{{ derivados.day || '-' }}</strong>,
                semana <strong>{{ derivados.week || '-' }}</strong> del <strong>{{ derivados.year || '-' }}</strong>.
                Se recalculan al cambiar la fecha.
              </p>

              <!-- Comentarios u observaciones finales del operador -->
              <div class="form-group">
                <label for="modal-comments">Comentarios / Notas de Cierre:</label>
                <textarea id="modal-comments" v-model="form.comments" class="form-control" rows="4" placeholder="Ingrese hallazgos, repuestos utilizados u observaciones de cierre..."></textarea>
              </div>
            </fieldset>
          </div>

          <!-- PESTAÑA 2: REPROGRAMACIÓN Y MANEJO DE EXCEPCIONES -->
          <div v-if="activeTab === 'reschedule'" class="tab-content">
            <fieldset class="form-section">
              <legend>🗓️ Control de Reprogramación</legend>

              <div class="form-row">
                <!-- Marca de Reprogramado (Booleano) -->
                <div class="form-group checkbox-group">
                  <label class="checkbox-label">
                    <input type="checkbox" v-model="form.rescheduled" />
                    <strong>Marcar como Tarea Reprogramada / Atrasada</strong>
                  </label>
                </div>

                <!-- Marca de Reprogramación Permanente -->
                <div class="form-group checkbox-group">
                  <label class="checkbox-label">
                    <input type="checkbox" v-model="form.is_permanent_reschedule" />
                    <strong>Aplicar Reprogramación Permanente a Rutinas Futuras</strong>
                  </label>
                </div>
              </div>

              <div class="form-row">
                <!-- Nueva Fecha Reprogramada -->
                <div class="form-group" :class="{ required: form.rescheduled }">
                  <label for="modal-rescheduled-date">Nueva Fecha Reprogramada:</label>
                  <input id="modal-rescheduled-date" type="date" v-model="form.reschedule_date" class="form-control" :required="form.rescheduled" />
                </div>

                <!-- Grupo / Operador Asignado -->
                <div class="form-group">
                  <label for="modal-group">Grupo / Cuadrilla Asignada:</label>
                  <select id="modal-group" v-model="form.group_id" class="form-control">
                    <option :value="null">-- Sin Grupo Asignado --</option>
                    <option v-for="u in grupos" :key="u.id" :value="u.id">{{ u.name }}</option>
                  </select>
                </div>
              </div>

              <!-- Razón o Justificación de la Reprogramación -->
              <div class="form-group" :class="{ required: form.rescheduled }">
                <label for="modal-reschedule-reason">Razón / Justificación Técnica de la Reprogramación:</label>
                <textarea id="modal-reschedule-reason" v-model="form.reschedule_reason" class="form-control" rows="3" placeholder="Ej. Retraso en llegada de repuestos, falta de disponibilidad de equipo..." :required="form.rescheduled"></textarea>
              </div>

              <!-- Mover la fecha planificada a la nueva fecha, en un solo paso. -->
              <div class="form-group checkbox-group" v-if="form.reschedule_date">
                <label class="checkbox-label">
                  <input type="checkbox" v-model="moverFechaPlanificada" />
                  <strong>Mover también la fecha planificada al {{ form.reschedule_date }}</strong>
                </label>
              </div>
            </fieldset>
          </div>

          <p v-if="errorGuardado" class="modal-error">{{ errorGuardado }}</p>

          <!-- Botones de Acción del Modal -->
          <div class="modal-footer">
            <button type="button" class="btn btn-secondary" @click="cerrar">Cancelar</button>
            <button type="submit" class="btn btn-success" :disabled="guardando">
              {{ guardando ? 'Guardando...' : 'Guardar Cambios de la Orden' }}
            </button>
          </div>
        </form>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue';
import { api } from '../api';
import { camposDeFecha } from '../utils/fechaTaskp';

const props = defineProps({
  // Registro de TaskP tal como lo devuelve la API (con task, corrective_task, estado y group
  // anidados). null = modal cerrado.
  item: { type: Object, default: null },
  estados: { type: Array, default: () => [] },
  grupos: { type: Array, default: () => [] },
  // Texto ya resuelto por la vista, que es la que tiene las jerarquías cargadas.
  descripcion: { type: String, default: '' },
  ubicacion: { type: String, default: '' },
});

const emit = defineEmits(['close', 'saved']);

const activeTab = ref('close');
const guardando = ref(false);
const errorGuardado = ref('');
const moverFechaPlanificada = ref(false);

const soloFecha = (valor) => (valor ? String(valor).split('T')[0] : '');
const idDe = (valor) => (valor && typeof valor === 'object' ? valor.id : valor);

const form = ref({});

const esCorrectiva = computed(() => Boolean(props.item?.corrective_task));
const turno = computed(() => props.item?.corrective_task?.turno || props.item?.task?.turn || '');
// Día, semana y año que le corresponden a la fecha planificada elegida.
const derivados = computed(() => camposDeFecha(form.value.date) || {});

watch(() => props.item, (item) => {
  errorGuardado.value = '';
  moverFechaPlanificada.value = false;
  activeTab.value = 'close';
  if (!item) { form.value = {}; return; }
  form.value = {
    id: item.id,
    task_id: idDe(item.task),
    date: soloFecha(item.date),
    estado_id: idDe(item.estado),
    completion_date: soloFecha(item.completion_date),
    comments: item.comments || '',
    rescheduled: Boolean(item.rescheduled),
    reschedule_date: soloFecha(item.reschedule_date),
    reschedule_reason: item.reschedule_reason || '',
    is_permanent_reschedule: Boolean(item.is_permanent_reschedule),
    group_id: idDe(item.group),
    priority: item.priority || 2,
  };
}, { immediate: true });

const cerrar = () => emit('close');

const guardar = async () => {
  if (!form.value.id) { errorGuardado.value = 'No hay ninguna orden de trabajo seleccionada.'; return; }

  // La fecha planificada se puede mover a la nueva fecha de reprogramación en un solo paso.
  const fechaPlanificada = (moverFechaPlanificada.value && form.value.reschedule_date)
    ? form.value.reschedule_date
    : form.value.date;
  const fecha = camposDeFecha(fechaPlanificada);
  if (!fecha) { errorGuardado.value = 'La fecha planificada no es válida.'; return; }

  guardando.value = true;
  errorGuardado.value = '';
  try {
    // `date`, `day`, `week` y `year` van SIEMPRE: son obligatorios en el modelo y el PUT sin ellos
    // devolvía 400 ("This field is required"), así que este modal no guardaba nada.
    // `corrective_task_id` no se manda a propósito: el serializer lo deja como está y así una
    // instancia de correctiva no pierde su vínculo al guardarse desde acá.
    const payload = {
      ...fecha,
      task_id: form.value.task_id ?? null,
      estado_id: form.value.estado_id,
      completion_date: form.value.completion_date || null,
      comments: form.value.comments ? form.value.comments.trim() : null,
      rescheduled: Boolean(form.value.rescheduled),
      reschedule_date: form.value.reschedule_date || null,
      reschedule_reason: form.value.reschedule_reason ? form.value.reschedule_reason.trim() : null,
      is_permanent_reschedule: Boolean(form.value.is_permanent_reschedule),
      group_id: form.value.group_id || null,
      priority: Number(form.value.priority),
    };

    const { data } = await api.put(`taskp/${form.value.id}/`, payload);
    emit('saved', data || payload);
  } catch (e) {
    const detalle = e?.response?.data;
    errorGuardado.value = detalle
      ? `No se pudo guardar: ${JSON.stringify(detalle)}`
      : 'No se pudo guardar la orden de trabajo en el servidor.';
  } finally {
    guardando.value = false;
  }
};
</script>

<style scoped>
/* Mismo estilo que tenía el modal dentro de STasksViews.vue: no se cambió ninguna regla. */
.btn {
  padding: 8px 14px;
  border: none;
  border-radius: 6px;
  font-size: 0.85rem;
  font-weight: 600;
  cursor: pointer;
}

.btn-secondary {
  background-color: #e2e8f0;
  color: #334155;
}

.btn-success {
  background-color: #16a34a;
  color: #ffffff;
}

.btn-close {
  background: transparent;
  border: none;
  font-size: 1.2rem;
  cursor: pointer;
  color: #64748b;
}

/* MODALES Y CAPAS DIÁLOGO DE TASKP */
.modal-backdrop {
  position: fixed;
  top: 0;
  left: 0;
  width: 100vw;
  height: 100vh;
  background: rgba(15, 23, 42, 0.5);
  display: flex;
  justify-content: center;
  align-items: center;
  z-index: 1000;
  padding: 20px;
}

.modal-dialog {
  background: #ffffff;
  border-radius: 12px;
  width: 100%;
  max-width: 700px;
  max-height: 90vh;
  display: flex;
  flex-direction: column;
  box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.1);
  overflow: hidden;
}

.modal-header {
  padding: 16px 24px;
  background-color: #f8fafc;
  border-bottom: 1px solid #e2e8f0;
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.modal-header h3 {
  margin: 0;
  font-size: 1.15rem;
  color: #0f172a;
}

/* PESTAÑAS DEL MODAL */
.modal-tabs {
  display: flex;
  background-color: #f1f5f9;
  border-bottom: 1px solid #e2e8f0;
}

.tab-btn {
  flex: 1;
  padding: 12px 16px;
  border: none;
  background: transparent;
  font-weight: 600;
  font-size: 0.9rem;
  color: #64748b;
  cursor: pointer;
  border-bottom: 3px solid transparent;
  transition: all 0.2s;
}

.tab-btn.active {
  color: #2563eb;
  border-bottom-color: #2563eb;
  background-color: #ffffff;
}

.modal-body {
  padding: 20px 24px;
  overflow-y: auto;
}

.task-info-card {
  background-color: #eff6ff;
  border: 1px solid #bfdbfe;
  border-radius: 6px;
  padding: 12px 16px;
  margin-bottom: 16px;
  font-size: 0.88rem;
  color: #1e3a8a;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.form-section {
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  padding: 16px;
  margin-bottom: 16px;
  background-color: #fafafa;
}

.form-section legend {
  font-weight: 700;
  font-size: 0.9rem;
  color: #334155;
  padding: 0 8px;
}

.form-row {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 16px;
  margin-bottom: 12px;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-bottom: 12px;
}

.form-group label {
  font-size: 0.85rem;
  font-weight: 600;
  color: #475569;
}

.form-group.required label::after {
  content: " *";
  color: #dc2626;
}

.checkbox-group {
  justify-content: center;
}

.checkbox-label {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 0.88rem;
  cursor: pointer;
}

.form-control {
  padding: 8px 12px;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  font-size: 0.9rem;
  background-color: #ffffff;
}

textarea.form-control {
  resize: vertical;
}

.modal-footer {
  padding: 16px 24px;
  background-color: #f8fafc;
  border-top: 1px solid #e2e8f0;
  display: flex;
  justify-content: flex-end;
  gap: 12px;
}

/* Agregados: el aviso de los campos derivados de la fecha y el error de guardado. */
.campo-derivado {
  margin: 0 0 12px;
  font-size: 0.8rem;
  color: #64748b;
}

.modal-error {
  margin: 0 0 12px;
  padding: 10px 12px;
  border-radius: 6px;
  background-color: #fee2e2;
  color: #991b1b;
  font-size: 0.85rem;
}
</style>
