import math

from rest_framework import serializers

from .models import (
    Area, Assay, AssaysPsi, Calendar, CorrectiveTask, Equipment, Estado, Plant,
    Sample, System, Task, TaskCatalog, TaskP, User, UserP,
)

# Serializer para cada modelo
class EstadoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Estado
        fields = '__all__'

class PlantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Plant
        fields = '__all__'

class AreaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Area
        fields = '__all__'

class SystemSerializer(serializers.ModelSerializer):
    class Meta:
        model = System
        fields = '__all__'

class EquipmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Equipment
        fields = '__all__'

class TaskCatalogSerializer(serializers.ModelSerializer):
    class Meta:
        model = TaskCatalog
        fields = '__all__'

class TaskSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source='task_catalog.name', read_only=True)
    task_catalog_description = serializers.CharField(source='task_catalog.description', read_only=True)

    class Meta:
        model = Task
        fields = '__all__'

class UserPSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserP
        fields = '__all__'

class CorrectiveTaskSerializer(serializers.ModelSerializer):
    # Campos adicionales para la adición de tareas correctivas en las vistas semanales y mensuales (read_only=True para no interferir en POST/PUT)
    planta = serializers.CharField(source='equipment.area.plant.name', read_only=True)
    area = serializers.CharField(source='equipment.area.name', read_only=True)
    sistema = serializers.CharField(source='equipment.system.name', read_only=True)
    equipo = serializers.CharField(source='equipment.name', read_only=True)
    equipo_desc = serializers.CharField(source='equipment.description', read_only=True)
    tarea_descripcion = serializers.CharField(source='description', read_only=True)
    task_catalog_name = serializers.CharField(source='task_catalog.name', read_only=True)

    class Meta:
        model = CorrectiveTask
        fields = '__all__'

    def validate(self, attrs):
        """La fecha de término no puede ser anterior a la de reporte, que es la de inicio.

        Se resuelve acá y no solo en el modal porque la API la escriben el modal de Tareas
        Correctivas, la grilla de esa misma vista y cualquier cliente externo. El mismo día está
        permitido: una correctiva puede empezar y terminar en la jornada.

        En un PATCH que trae solo una de las dos fechas, la otra se toma del registro guardado, así
        que mover la fecha de reporte más allá del término también se rechaza.
        """
        inicio = attrs.get('creation_date', getattr(self.instance, 'creation_date', None))
        termino = attrs.get('completion_date', getattr(self.instance, 'completion_date', None))
        if inicio and termino and termino < inicio:
            raise serializers.ValidationError({
                'completion_date': (
                    f'La fecha de término ({termino}) no puede ser anterior a la fecha de reporte ({inicio}).'
                )
            })
        return attrs

class TaskPSerializer(serializers.ModelSerializer):
    # En vista STasksViews.vue, el frontend espera que 'task' sea un objeto para ver su nombre (task.name)
    # y en otras partes lo maneja como ID.
    # El modelo TaskP tiene FK 'task'.
    # Si serializamos solo el ID, el frontend no puede mostrar 'Tarea X' (nombre).
    # Necesitamos anidar Task en GET o enviar un campo extra 'task_name'.
    
    # Solucion: TaskReadSerializer para GET y TaskWriteSerializer para POST/PUT
    # O usar to_representation.
    
    task = TaskSerializer(read_only=True)
    task_id = serializers.PrimaryKeyRelatedField(
        queryset=Task.objects.all(), source='task', write_only=True, allow_null=True, required=False
    )
    
    corrective_task = CorrectiveTaskSerializer(read_only=True)
    corrective_task_id = serializers.PrimaryKeyRelatedField(
        queryset=CorrectiveTask.objects.all(), source='corrective_task', write_only=True, allow_null=True, required=False
    )
    
    # Mapeo a 'group' en el modelo TaskP
    group = UserPSerializer(read_only=True)
    group_id = serializers.PrimaryKeyRelatedField(
        queryset=UserP.objects.all(), source='group', write_only=True, allow_null=True, required=False
    )
    
    estado = EstadoSerializer(read_only=True)
    estado_id = serializers.PrimaryKeyRelatedField(
        queryset=Estado.objects.all(), source='estado', write_only=True
    )

    class Meta:
        model = TaskP
        # 'fields' debe incluir los campos de escritura (_id) explícitamente si usamos '__all__'
        # pero como estamos redefiniendo 'task', 'group', 'estado' que coinciden con los nombres del modelo,
        # DRF los usa. Los campos '_id' son adicionales y write_only.
        fields = '__all__'

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = '__all__'

class CalendarSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)
    user_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), source='user', write_only=True
    )
    group = UserPSerializer(read_only=True)
    group_id = serializers.PrimaryKeyRelatedField(
        queryset=UserP.objects.all(), source='group', write_only=True
    )

    class Meta:
        model = Calendar
        fields = '__all__'


class SampleSerializer(serializers.ModelSerializer):
    class Meta:
        model = Sample
        fields = '__all__'

class AssaySerializer(serializers.ModelSerializer):
    # En AssayView el frontend espera que 'sample' sea un objeto a veces (para obtener sample.equipment),
    # o espera 'sample_id' si es solo ID.
    # AssaysView.vue linea 108: if (key === 'sample' && typeof assay[key] === 'object' && assay[key] !== null) ...
    # Esto indica que el frontend espera o maneja un objeto anidado en 'sample'.
    # Pero para escritura (POST/PUT) necesitamos enviar ID.
    
    # Solución híbrida estándar DRF:
    # Sobreescribir 'to_representation' para GET (devuelve objeto o ID enriquecido)
    # y dejar 'sample' como PrimaryKeyRelatedField por defecto para POST/PUT.

    # Opcion 2 (Mas simple): Dejar como está (ID) y que frontend cargue Samples aparte
    # y haga el match, PERO AssaysView.vue ya tiene lógica para filtrar por equipment usando sample__equipment
    # y renderizar sample.id si es objeto.
    
    # Vamos a exponer sample como objeto completo en GET para facilitar al frontend
    # ver el ID y otros datos, pero permitiendo escritura por ID.
    
    sample = SampleSerializer(read_only=True)
    sample_id = serializers.PrimaryKeyRelatedField(
        queryset=Sample.objects.all(), source='sample', write_only=True, allow_null=True
    )
    
    # Se agrega timestamp como campo de solo lectura para evitar que peticiones PUT/POST intenten escribir
    # un valor NULL y violen la restricción de base de datos de clave compuesta.
    timestamp = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Assay
        fields = '__all__'

    def validate_chemical_id(self, value):
        """
        Valida que el chemical_id no esté repetido en la base de datos (ni en el pasado ni en el futuro).
        Si el valor ya existe en otro ensayo, rechaza la operación con un error explícito.
        """
        if value is not None:
            qs = Assay.objects.filter(chemical_id=value)
            # Si estamos editando un ensayo existente (PUT/PATCH), excluimos la instancia actual
            if self.instance and self.instance.pk:
                qs = qs.exclude(id=self.instance.id)
            
            existing = qs.first()
            if existing:
                fecha_str = existing.date.strftime("%d/%m/%Y") if existing.date else "N/A"
                muestra_str = existing.sample.name if existing.sample else f"Muestra #{existing.sample_id}"
                raise serializers.ValidationError(
                    f"El código de laboratorio '{value}' ya existe en el sistema "
                    f"(registrado en el ensayo ID {existing.id} el {fecha_str} para '{muestra_str}'). "
                    f"No se pueden repetir códigos de laboratorio en el pasado ni en el futuro."
                )
        return value

    def to_representation(self, instance):
        # Convertir NaN a None para evitar errores de JSON
        data = super().to_representation(instance)
        for key, value in data.items():
            if isinstance(value, float) and math.isnan(value):
                data[key] = None
        return data


class AssaysPsiSerializer(serializers.ModelSerializer):
    """Ensayo granulométrico del PSI (formato CON-PSG-CPR-FM.003).

    Mismo criterio que AssaySerializer: en GET la muestra viaja anidada (la grilla necesita
    `sample.equipment` para filtrar por equipo) y en POST/PUT se escribe por id.

    `user_id` se declara explícitamente porque el payload de la vista lo manda así; sin esta
    declaración DRF solo aceptaría la clave `user` y descartaría el valor en silencio.
    """

    sample = SampleSerializer(read_only=True)
    sample_id = serializers.PrimaryKeyRelatedField(
        queryset=Sample.objects.all(), source='sample',
        write_only=True, allow_null=True, required=False,
    )

    user_id = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.all(), source='user',
        write_only=True, allow_null=True, required=False,
    )

    class Meta:
        model = AssaysPsi
        fields = '__all__'
        # `user` se escribe por user_id; dejarlo editable permitiría mandar el mismo dato por dos
        # claves distintas y que una pisara a la otra según el orden del diccionario.
        read_only_fields = ('user',)

    def to_representation(self, instance):
        # Un NaN en un FloatField rompe el JSON del cliente: viaja como None, igual que en Assay.
        data = super().to_representation(instance)
        for key, value in data.items():
            if isinstance(value, float) and math.isnan(value):
                data[key] = None
        return data
