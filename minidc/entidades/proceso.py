class Proceso:
    def __init__(
        self,
        pid: int,
        nombre: str,
        usuario: str,
        estado: str,
        tiempo_llegada: int,
        rafaga_cpu: int,
        memoria_bytes: int,
        cuota_marcos: int,
        prioridad: int,
        programa: list | None = None,
    ):
        self.pid = pid
        self.nombre = nombre
        self.usuario = usuario
        self.servicio = None
        self.estado = estado
        self.tiempo_llegada = tiempo_llegada
        self.rafaga_cpu = rafaga_cpu
        self.memoria_bytes = memoria_bytes
        self.cuota_marcos = cuota_marcos
        self.prioridad = prioridad
        self.hilos: list[dict] = []

        self.programa = [tuple(instruccion) for instruccion in (programa or [])]
        self.indice_instruccion = 0
        self.restante_instr = None

        self.nivel = 0
        self.motivo_bloqueo = None
        self.bloqueado_hasta = None
        self.suspendido = False

        self.espera_consecutiva = 0
        self.tiempo_inanicion = 0
        self.tiempo_espera = 0
        self.tiempo_retorno = 0
        self.tiempo_finalizacion = 0
        self.cpu_usada = 0
        self.tiempo_primera_ejecucion = None

    def cambiar_estado(self, nuevo_estado):
        self.estado = nuevo_estado
