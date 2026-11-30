<template>
  <!-- Contenedor principal de la vista de mantenimiento para la Programación de Tareas Preventivas (Modelo TaskP) -->
  <div class="scheduled-tasks-view">
    <!-- Encabezado de la vista con título e información de acciones rápidas -->
    <header class="view-header">
      <div class="title-group">
        <h1 class="view-title">Mantenimiento de Programación de Tareas (TaskP)</h1>
        <p class="view-subtitle">Gestión interactiva de órdenes de trabajo preventivas programadas en grilla estilo Excel</p>
      </div>
      
      <!-- Grupo de botones de acción rápida en el encabezado -->
      <div class="header-actions">
        <!-- Botón para abrir el modal especializado en Cierre y Reprogramaciones -->
        <button type="button" class="btn btn-primary" @click="openManagementModal">
          <span class="icon">📝</span> Cierre / Reprogramar Tarea
        </button>
        <!-- Botón para recargar todos los datos y catálogos de la vista -->
        <button
          type="button"
          class="btn btn-blue"
          @click="refreshAllData"
          :disabled="loading"
        >
          <span class="icon">🔄</span> {{ loading ? 'Cargando...' : 'Recargar Datos' }}
        </button>
      </div>
    </header>

    <!-- Banner visual para mostrar mensajes de error cuando ocurre algún fallo en las peticiones -->
    <p v-if="error" class="feedback error">⚠️ {{ error }}</p>

    <!-- Envoltorio principal para montar el componente de tabla editable ExcelGrid -->
    <!-- Se escucha el evento @rowDblClick para abrir el modal especializado directamente al hacer doble clic -->
    <div class="grid-wrapper">
      <ExcelGrid
        v-if="!loading"
        title="Cronograma y Ejecución de Tareas Programadas, preventivas y correctivas (Haz clic para seleccionar o doble clic para gestionar Cierre / Reprogramación)"
        :headers="gridHeaders"
        :data="gridData"
        :columnsConfig="gridConfig"
        :currentPage="currentPage"
        :totalPages="totalPages"
        :totalItems="totalItems"
        :pageSize="pageSize"
        :serverSideFiltering="true"
        :filterValuesLoader="filterValuesLoader"
        @save="handleSave"
        @delete="handleDelete"
        @pageChange="handlePageChange"
        @pageSizeChange="handlePageSizeChange"
        @filterChange="handleFilterChange"
        @sortChange="handleSortChange"
        @rowDblClick="handleRowDblClick"
        @rowSelect="handleRowSelect"
      />
      <!-- Mensaje secundario de carga si aún no se han recibido los datos iniciales -->
      <p v-else class="loading-text">Cargando programación y jerarquías...</p>
    </div>

    <!-- MODAL ESPECIALIZADO PARA CIERRES Y REPROGRAMACIONES DE TASKP -->
    <!-- El marcado y el estilo viven ahora en components/TaskPModal.vue, para que el calendario
         mensual abra el mismo modal con doble clic en la columna Tarea. -->
    <TaskPModal
      :item="ordenAbierta"
      :estados="estadosList"
      :grupos="usersPList"
      :descripcion="selectedTaskCatalogDesc"
      :ubicacion="selectedTaskLocation"
      @close="closeModal"
      @saved="ordenGuardada"
    />
  </div>
</template>

<script setup>
// --- IMPORTACIÓN DE MÓDULOS DE VUE 3 Y LIBRERÍAS DE SOPORTE ---
// Importamos primitivas reactivas del core de Vue
import { onMounted, ref, computed } from 'vue';
// Importamos la instancia configurada de Axios para realizar llamadas REST a la API de Django
import { api } from '../../api';
import { buildGridParams, createGridValuesLoader } from '../../utils/gridQuery';
// Importamos el componente reutilizable de grilla editable interactiva
import ExcelGrid from '../../components/ExcelGrid.vue';
// Modal de cierre / reprogramación de la orden de trabajo, compartido con el calendario mensual
import TaskPModal from '../../components/TaskPModal.vue';
// Importamos el composable para la resolución de la jerarquía de equipos (Planta -> Área -> Sistema -> Equipo)
import { useEquipmentHierarchies } from '../../composables/useEquipmentHierarchies';

// --- ESTADOS REACTIVOS PRINCIPALES ---
// Indica si la pantalla se encuentra realizando peticiones de red
const loading = ref(false);
// Mensaje de error para notificaciones al usuario
const error = ref('');
// Almacena las respuestas JSON originales de la API sin transformar
const rawTasksP = ref([]);

// --- ESTADOS DE PAGINACIÓN, FILTROS Y ORDENAMIENTO ---
const currentPage = ref(1);
const totalPages = ref(1);
const totalItems = ref(0);
const pageSize = ref(25);
const currentFilters = ref({});
const currentSort = ref({ colIndex: null, direction: null });
// Especificación de filtros de ExcelGrid para la API ({ in|not_in, empty } por columna).
const currentSpecs = ref({});

// --- LISTAS AUXILIARES PARA SELECTORES DESPLEGABLES ---
// Lista de plantillas de tareas preventivas (Task)
const tasksList = ref([]);
// Lista completa del catálogo de tareas (TaskCatalog) para mostrar la descripción
const taskCatalogList = ref([]);
// Lista de grupos / operadores asignables (UserP)
const usersPList = ref([]); 
// Lista de estados de ejecución (Estado)
const estadosList = ref([]);

// --- INICIALIZACIÓN DE COMPOSABLES ---
// Obtenemos funciones para resolver los nombres de la jerarquía de cada equipo
const { equipmentsList, loadDependencies, getEquipmentHierarchyRow } = useEquipmentHierarchies();

// --- MODAL ESPECIALIZADO (components/TaskPModal.vue) ---
// La orden de trabajo que el modal está mostrando; null = cerrado. El formulario, las pestañas y el
// guardado viven dentro del componente, que también los comparte con el calendario mensual.
const ordenAbierta = ref(null);

// Textos descriptivos para el encabezado informativo del modal
const selectedTaskCatalogDesc = ref('');
const selectedTaskLocation = ref('');

// --- CONFIGURACIÓN DE CABECERAS Y CAMPOS DE LA GRILLA ---
const gridHeaders = [
  'ID', 
  'Descripción del Catálogo', 
  'Planta', 
  'Área', 
  'Sistema', 
  'Equipo Asignado', 
  'Año', 
  'Semana', 
  'Día', 
  'Fecha Planificada', 
  'Grupo / Asignado', 
  'Estado de Ejecución', 
  'Prioridad', 
  'Fecha Completado', 
  'Comentarios / Notas', 
  'Reprogramado', 
  'Razón Reprogramación',
  'Nueva Fecha Reprog.',
  'Reprog. Permanente',
  // Dos columnas calculadas, al final para no mover los índices de gridConfig. No son campos de
  // TaskP: se arman en gridData y handleSave las ignora.
  'Tipo',
  'Tarea Correctiva'
];

// Mapeo exacto de las claves del modelo TaskP y relaciones de jerarquía
const colKeys = [
  'id', 
  'task_id', 
  'equipment__area__plant__name', 
  'equipment__area__name', 
  'equipment__system__name', 
  'equipment__name', 
  'year', 
  'week', 
  'day', 
  'date', 
  'group_id', 
  'estado_id', 
  'priority', 
  'completion_date', 
  'comments', 
  'rescheduled', 
  'reschedule_reason', 
  'reschedule_date',
  'is_permanent_reschedule',
  // Calculadas (no existen en el modelo). Si algún día esta grilla pasa a filterScope='all', estas
  // dos hay que excluirlas del filtrado y del orden del servidor: no son campos consultables.
  'tipo_tarea',
  'correctiva_desc'
];
// Campo de la API que corresponde a cada columna de la grilla (por índice).
const colToField = colKeys.map(key => ({
  // Las columnas de jerarquía de una tarea programada se consultan a través de su plantilla (task).
  equipment__area__plant__name: 'task__equipment__area__plant__name',
  equipment__area__name: 'task__equipment__area__name',
  equipment__system__name: 'task__equipment__system__name',
  equipment__name: 'task__equipment__name'
}[key] || key));
// Carga los valores del menú de filtros desde el servidor (solo la columna abierta).
const filterValuesLoader = createGridValuesLoader('taskp', colToField);

// --- CONFIGURACIÓN DINÁMICA DE CELDAS Y DESPLEGABLES (columnsConfig) ---
const gridConfig = computed(() => {
  const taskOptions = tasksList.value.map(t => {
    const catalogId = typeof t.task_catalog === 'object' ? t.task_catalog?.id : t.task_catalog;
    const catObj = taskCatalogList.value.find(c => c.id === catalogId) || {};
    const labelDesc = catObj.description || t.task_catalog_description || t.description || t.name || `Tarea #${t.id}`;
    
    return { 
      value: String(t.id), 
      label: labelDesc 
    };
  }).sort((a, b) => a.label.localeCompare(b.label));

  const groupOptions = usersPList.value.map(u => ({ 
    value: String(u.id), 
    label: u.name || `Grupo #${u.id}` 
  })).sort((a, b) => a.label.localeCompare(b.label));

  const estadoOptions = estadosList.value.map(e => ({ 
    value: String(e.id), 
    label: e.estado_nombre || `Estado #${e.id}` 
  })).sort((a, b) => a.label.localeCompare(b.label));

  const boolOptions = [
    { value: 'true', label: 'Sí' }, 
    { value: 'false', label: 'No' }
  ];

  const priorityOptions = [
    { value: '1', label: '1 - Alta' },
    { value: '2', label: '2 - Media' },
    { value: '3', label: '3 - Baja' }
  ];

  return {
    0: { readOnly: true },
    1: { type: 'select', options: taskOptions },
    2: { readOnly: true },
    3: { readOnly: true },
    4: { readOnly: true },
    5: { readOnly: true },
    10: { type: 'select', options: groupOptions },
    11: { type: 'select', options: estadoOptions },
    12: { type: 'select', options: priorityOptions },
    15: { type: 'select', options: boolOptions },
    18: { type: 'select', options: boolOptions },
    // Calculadas: se muestran pero no se editan ni se guardan.
    19: { readOnly: true },
    20: { readOnly: true }
  };
});

// --- HELPER PARA RESOLVER EL ID DEL EQUIPO DESDE TASKP ---
// Una instancia de TaskP cuelga de una plantilla preventiva (task) O de una correctiva
// (corrective_task), y el equipo vive en la que corresponda. Antes solo se miraba `task` y, si no
// había, se buscaba `item.equipment`: ese campo NO existe en el modelo TaskP (es un resto del script
// suelto backend/taskp.py), así que toda fila de correctiva quedaba sin equipo y con las cuatro
// columnas de jerarquía (planta, área, sistema, equipo) vacías.
const getEquipmentIdFromTaskP = (item) => {
  const equipoDe = (relacion) => {
    if (!relacion || typeof relacion !== 'object') return null;
    return typeof relacion.equipment === 'object' ? relacion.equipment?.id : relacion.equipment;
  };
  return equipoDe(item.task) ?? equipoDe(item.corrective_task) ?? null;
};

// --- HELPERS PARA LAS FILAS DE CORRECTIVAS ---

// true si la instancia viene de una tarea correctiva y no de una plantilla preventiva.
const esCorrectiva = (item) => Boolean(item.corrective_task);

// Descripción de una correctiva. Se prefiere el nombre del catálogo, igual que hace la vista semanal
// (Coalesce de task__task_catalog__name, corrective_task__task_catalog__name, corrective_task__name).
const descripcionCorrectiva = (item) => {
  const correctiva = item.corrective_task;
  if (!correctiva) return '';
  const catalogoId = typeof correctiva.task_catalog === 'object' ? correctiva.task_catalog?.id : correctiva.task_catalog;
  const catalogo = taskCatalogList.value.find(c => c.id === catalogoId) || {};
  return catalogo.description || catalogo.name || correctiva.name || `Correctiva #${correctiva.id}`;
};

// --- TRANSFORMACIÓN DE DATOS A MATRIZ 2D PARA EXCELGRID ---
const gridData = computed(() => {
  return rawTasksP.value.map(item => {
    const eqId = getEquipmentIdFromTaskP(item);
    const { plantName, areaName, systemName, equipmentName } = getEquipmentHierarchyRow(eqId);

    return colKeys.map(key => {
      if (key === 'equipment__area__plant__name') return plantName;
      if (key === 'equipment__area__name') return areaName;
      if (key === 'equipment__system__name') return systemName;
      if (key === 'equipment__name') return equipmentName;

      // Columnas calculadas: distinguen de un vistazo el origen de la fila y muestran la descripción
      // de la correctiva, que no cabe en la columna 1 (es un desplegable de plantillas preventivas).
      if (key === 'tipo_tarea') {
        if (esCorrectiva(item)) return 'Correctiva';
        // Sin plantilla y sin correctiva: en la base hay 8 así (semana 3308, junio). Hoy no llegan
        // acá, porque TaskPViewSet.get_queryset las excluye igual que la vista semanal; es una
        // red por si alguna vez entran, para que no se hagan pasar por preventivas.
        return item.task ? 'Preventiva' : 'Sin origen';
      }
      if (key === 'correctiva_desc') return descripcionCorrectiva(item);

      if (key === 'task_id') {
        const val = item.task;
        return val && typeof val === 'object' ? String(val.id) : (val !== null && val !== undefined ? String(val) : '');
      }
      if (key === 'group_id') {
        const val = item.group;
        return val && typeof val === 'object' ? String(val.id) : (val !== null && val !== undefined ? String(val) : '');
      }
      if (key === 'estado_id') {
        const val = item.estado;
        return val && typeof val === 'object' ? String(val.id) : (val !== null && val !== undefined ? String(val) : '');
      }

      let val = item[key];
      if (typeof val === 'boolean') val = val ? 'true' : 'false';
      if (typeof val === 'string' && val.includes('T')) val = val.split('T')[0];
      return val === null || val === undefined ? '' : String(val);
    });
  });
});

// --- MÉTODOS AUXILIARES Y PETICIONES A LA API ---

const extractData = (response) => {
  if (response.data && response.data.results) return response.data.results;
  if (Array.isArray(response.data)) return response.data;
  return [];
};

const loadSelectionLists = async () => {
  try {
    const params = { page_size: 10000 };
    const [tasksRes, catalogRes, usersPRes, estadosRes] = await Promise.all([
      api.get('tasks/', { params }),
      api.get('taskcatalogs/', { params }),
      api.get('userp/', { params }),
      api.get('estados/', { params })
    ]);
    tasksList.value = extractData(tasksRes);
    taskCatalogList.value = extractData(catalogRes);
    usersPList.value = extractData(usersPRes);
    estadosList.value = extractData(estadosRes);
  } catch (err) {
    console.error("Error al cargar listas auxiliares de programación:", err);
  }
};

const loadData = async (page = 1) => {
  loading.value = true;
  error.value = '';

  try {
    let params = {
      page: page,
      page_size: pageSize.value
    };

    // Filtros y orden de ExcelGrid (grid_filters + ordering, ver utils/gridQuery.js). La API resuelve
    // directamente las columnas de jerarquía (planta, área, sistema), también para ordenar.
    Object.assign(params, buildGridParams({ specs: currentSpecs.value, sort: currentSort.value, colToField }));

    const response = await api.get('taskp/', { params });

    if (response.data && response.data.results) {
      rawTasksP.value = response.data.results;
      totalItems.value = response.data.count;
      totalPages.value = Math.ceil(response.data.count / pageSize.value);
      currentPage.value = page;
    } else {
      const data = extractData(response);
      rawTasksP.value = data;
      totalItems.value = data.length;
      totalPages.value = 1;
      currentPage.value = 1;
    }
  } catch (err) {
    error.value = "Error al conectar con la API de Programación de Tareas (TaskP).";
  } finally {
    loading.value = false;
  }
};

const refreshAllData = async () => {
  await loadDependencies();
  await loadSelectionLists();
  await loadData(currentPage.value);
};

// --- MANEJADORES DE EVENTOS DE EXCELGRID ---
const handlePageChange = (newPage) => loadData(newPage);
const handlePageSizeChange = (newSize) => { pageSize.value = newSize; loadData(1); };
const handleFilterChange = (filters, specs = {}) => { currentFilters.value = filters; currentSpecs.value = specs; loadData(1); };
const handleSortChange = (sortConfig) => { currentSort.value = sortConfig; loadData(1); };

// Variable reactiva para almacenar el registro de TaskP seleccionado activamente en ExcelGrid
const selectedTaskPItem = ref(null);

// Manejador de selección de fila al hacer clic en cualquier celda o fila de ExcelGrid
const handleRowSelect = ({ row }) => {
  if (!row || row.length === 0) return;
  const taskPId = Number(row[0]);
  if (isNaN(taskPId) || !taskPId) return;

  const item = rawTasksP.value.find(t => t.id === taskPId);
  if (item) {
    selectedTaskPItem.value = item;
  }
};

// MANEJADOR DE DOBLE CLIC EN FILAS PARA ABRIR EL MODAL DE GESTIÓN DE TASKP DE LA FILA SELECCIONADA
const handleRowDblClick = ({ row }) => {
  if (!row || row.length === 0) return;
  const taskPId = Number(row[0]);
  if (isNaN(taskPId) || !taskPId) return;

  abrirOrden(rawTasksP.value.find(t => t.id === taskPId));
};

// --- GESTIÓN DEL MODAL DE TASKP ---
// Arma los dos textos informativos de la cabecera del modal (el resto lo resuelve el componente).
const prepararTextosDelModal = (item) => {
  if (!item) return;

  const taskId = typeof item.task === 'object' ? item.task?.id : item.task;
  const taskObj = tasksList.value.find(t => t.id === taskId) || {};
  const catalogId = typeof taskObj.task_catalog === 'object' ? taskObj.task_catalog?.id : taskObj.task_catalog;
  const catObj = taskCatalogList.value.find(c => c.id === catalogId) || {};
  // En una fila de correctiva no hay plantilla: sin esto la cabecera del modal decía "Tarea #-".
  selectedTaskCatalogDesc.value = esCorrectiva(item)
    ? `Correctiva: ${descripcionCorrectiva(item)}`
    : (catObj.description || taskObj.name || `Tarea #${taskId || '-'}`);

  const eqId = getEquipmentIdFromTaskP(item);
  const { plantName, areaName, systemName, equipmentName } = getEquipmentHierarchyRow(eqId);
  selectedTaskLocation.value = `${plantName} / ${areaName} / ${systemName} / ${equipmentName}`;
};

const abrirOrden = (item) => {
  if (!item) return;
  selectedTaskPItem.value = item;
  prepararTextosDelModal(item);
  ordenAbierta.value = item;
};

// Abre el modal especializado jalando la tarea actualmente seleccionada en ExcelGrid
const openManagementModal = () => {
  if (selectedTaskPItem.value) {
    abrirOrden(selectedTaskPItem.value);
    return;
  }

  // Fallback: Si el usuario aún no ha hecho clic en ninguna fila, se usa el primer registro cargado
  if (rawTasksP.value.length > 0) {
    abrirOrden(rawTasksP.value[0]);
  } else {
    alert('No hay órdenes de trabajo disponibles en la grilla.');
  }
};

const closeModal = () => {
  ordenAbierta.value = null;
};

// El componente ya guardó: se cierra y se recarga la página de la grilla.
const ordenGuardada = async () => {
  const id = ordenAbierta.value?.id;
  ordenAbierta.value = null;
  alert(`Orden de trabajo #${id} actualizada con éxito.`);
  await loadData(currentPage.value);
};

const handleSave = async (gridRows) => {
  loading.value = true;
  error.value = '';

  try {
    const promises = gridRows.map(row => {
      const payload = {};

      colKeys.forEach((key, idx) => {
        if (key.includes('__')) return;
        // Columnas calculadas: no son campos de TaskP, no se mandan a la API.
        if (key === 'tipo_tarea' || key === 'correctiva_desc') return;

        let val = row[idx];
        if (typeof val === 'string') val = val.trim();

        if (val === '' || val === null || val === undefined) {
          payload[key] = null;
          return;
        }

        if (key === 'rescheduled' || key === 'is_permanent_reschedule') {
          payload[key] = val === 'true';
          return;
        }

        if (['year', 'week', 'priority', 'task_id', 'group_id', 'estado_id'].includes(key)) {
          payload[key] = isNaN(Number(val)) ? null : Number(val);
          return;
        }

        payload[key] = val;
      });

      const id = payload.id;
      const isExisting = id && String(id).trim() !== '' && String(id).toLowerCase() !== 'nuevo' && !isNaN(Number(id));

      if (isExisting) {
        return api.put(`taskp/${id}/`, payload);
      } else {
        delete payload.id;
        return api.post('taskp/', payload);
      }
    });

    await Promise.all(promises);
    alert('Programación de tareas actualizada correctamente.');
    await loadData(currentPage.value);
  } catch (err) {
    error.value = "Error al guardar cambios. Verifique que las fechas (YYYY-MM-DD) y números sean válidos.";
  } finally {
    loading.value = false;
  }
};

const handleDelete = async (idsToDelete) => {
  if (!idsToDelete || idsToDelete.length === 0) return;
  if (!confirm(`¿Está seguro de eliminar ${idsToDelete.length} registro(s) de programación permanentemente?`)) return;

  loading.value = true;
  try {
    await Promise.all(idsToDelete.map(id => api.delete(`taskp/${id}/`)));
    alert('Registro(s) de programación eliminado(s) correctamente.');
    await loadData(currentPage.value);
  } catch (err) {
    error.value = "Error al intentar eliminar los registros seleccionados.";
  } finally {
    loading.value = false;
  }
};

// --- CICLO DE VIDA DE VUE ---
onMounted(async () => {
  await loadDependencies();
  await loadSelectionLists();
  await loadData();
});
</script>

<style scoped>
/* Estilos generales del contenedor de la vista */
.scheduled-tasks-view {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding: 1.25rem;
  height: 100%;
  position: relative;
}

/* Encabezado con título e instrucciones */
.view-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  background-color: #ffffff;
  padding: 14px 20px;
  border-radius: 8px;
  box-shadow: 0 2px 4px rgba(0, 0, 0, 0.05);
}

.title-group {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.view-title {
  margin: 0;
  font-size: 1.25rem;
  color: #1e293b;
  font-weight: 700;
}

.view-subtitle {
  margin: 0;
  font-size: 0.85rem;
  color: #64748b;
}

.header-actions {
  display: flex;
  gap: 10px;
}

/* Envoltorio principal para la grilla ExcelGrid */
.grid-wrapper {
  flex-grow: 1;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  border: 1px solid #cbd5e1;
  border-radius: 8px;
  background: #ffffff;
}

/* Notificación de errores */
.feedback.error {
  color: #991b1b;
  background: #fef2f2;
  padding: 10px 16px;
  border-radius: 6px;
  border: 1px solid #fecaca;
  font-weight: 600;
  margin: 0;
}

/* Estilos de botones estándar */
.btn {
  padding: 8px 16px;
  border-radius: 6px;
  border: none;
  cursor: pointer;
  font-weight: 600;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  transition: background-color 0.2s;
}

.btn-primary {
  background-color: #2563eb;
  color: #ffffff;
}

.btn-primary:hover {
  background-color: #1d4ed8;
}

.btn-blue {
  background-color: #0284c7;
  color: #ffffff;
}

.btn-blue:hover {
  background-color: #0369a1;
}

.btn-secondary {
  background-color: #64748b;
  color: #ffffff;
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

.loading-text {
  padding: 20px;
  text-align: center;
  color: #64748b;
  font-weight: bold;
}
</style>
