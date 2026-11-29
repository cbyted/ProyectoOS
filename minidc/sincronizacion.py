from collections import deque
from dataclasses import dataclass, field
import threading
import time

from .errores import ErrorNoExiste, ErrorSincronizacion, ErrorYaExiste


@dataclass
class _Semaforo:
    valor: int
    cola: deque[int] = field(default_factory=deque)
    propietarios: dict[int, int] = field(default_factory=dict)


@dataclass
class _Mutex:
    propietario: int | None = None
    cola: deque[int] = field(default_factory=deque)


_semaforos: dict[str, _Semaforo] = {}
_mutexes: dict[str, _Mutex] = {}
_esperas: dict[int, tuple[str, str]] = {}


def _reiniciar() -> None:
    """Descarta primitivas y esperas al iniciar una simulación nueva."""
    _semaforos.clear()
    _mutexes.clear()
    _esperas.clear()


def _validar_nombre(nombre: str) -> None:
    if not isinstance(nombre, str) or not nombre.strip():
        raise ValueError("El nombre del recurso debe ser una cadena no vacía.")


def _validar_pid(pid: int) -> None:
    if isinstance(pid, bool) or not isinstance(pid, int) or pid < 0:
        raise ValueError("El PID debe ser un entero no negativo.")


def _proceso(pid: int):
    from . import procesos

    _validar_pid(pid)
    estado = procesos.estado_proceso(pid)
    if estado == "TERMINADO":
        raise ErrorSincronizacion(f"El proceso {pid} ya terminó.")
    return procesos._api._buscar(pid)


def _bloquear(pid: int, motivo: str) -> None:
    from . import procesos

    proceso = procesos._api._buscar(pid)
    procesos._api.planificador.bloquear_externo(proceso, motivo)


def _desbloquear(pid: int) -> None:
    from . import procesos

    procesos.desbloquear(pid)


def crear_semaforo(nombre: str, valor_inicial: int) -> None:
    _validar_nombre(nombre)
    if (
        isinstance(valor_inicial, bool)
        or not isinstance(valor_inicial, int)
        or valor_inicial < 0
    ):
        raise ValueError("El valor inicial del semáforo debe ser un entero no negativo.")
    if nombre in _semaforos or nombre in _mutexes:
        raise ErrorYaExiste(f"El recurso '{nombre}' ya existe.")
    _semaforos[nombre] = _Semaforo(valor_inicial)


def semaforo_wait(nombre: str, pid: int) -> bool:
    """Adquiere un permiso o bloquea al proceso hasta recibir un signal."""
    _validar_nombre(nombre)
    semaforo = _semaforos.get(nombre)
    if semaforo is None:
        raise ErrorNoExiste(f"No existe el semáforo '{nombre}'.")
    proceso = _proceso(pid)
    espera = _esperas.get(pid)
    if espera is not None:
        if espera == ("semaforo", nombre):
            return False
        raise ErrorSincronizacion(f"El proceso {pid} ya está esperando un recurso.")

    if proceso.estado == "BLOQUEADO":
        raise ErrorSincronizacion(f"El proceso {pid} ya está bloqueado.")
    if semaforo.valor > 0:
        semaforo.valor -= 1
        semaforo.propietarios[pid] = semaforo.propietarios.get(pid, 0) + 1
        return True

    semaforo.cola.append(pid)
    _esperas[pid] = ("semaforo", nombre)
    _bloquear(pid, "SEMAFORO")
    return False


def _entregar_permiso(nombre: str, semaforo: _Semaforo) -> None:
    while semaforo.cola:
        pid = semaforo.cola.popleft()
        _esperas.pop(pid, None)
        try:
            proceso = _proceso(pid)
        except ErrorNoExiste:
            continue
        except ErrorSincronizacion:
            continue
        semaforo.propietarios[pid] = semaforo.propietarios.get(pid, 0) + 1
        _desbloquear(pid)
        return
    semaforo.valor += 1


def semaforo_signal(nombre: str, pid: int | None = None) -> None:
    """Libera un permiso y, si hay espera, lo entrega directamente al siguiente."""
    _validar_nombre(nombre)
    semaforo = _semaforos.get(nombre)
    if semaforo is None:
        raise ErrorNoExiste(f"No existe el semáforo '{nombre}'.")
    if pid is not None:
        _proceso(pid)
        retenidos = semaforo.propietarios.get(pid, 0)
        if retenidos:
            if retenidos == 1:
                del semaforo.propietarios[pid]
            else:
                semaforo.propietarios[pid] = retenidos - 1
    _entregar_permiso(nombre, semaforo)


def estado_semaforo(nombre: str) -> dict:
    _validar_nombre(nombre)
    semaforo = _semaforos.get(nombre)
    if semaforo is None:
        raise ErrorNoExiste(f"No existe el semáforo '{nombre}'.")
    cola = list(semaforo.cola)
    # "cola" se conserva por compatibilidad; "cola_espera" es el nombre de la especificación.
    return {"valor": semaforo.valor, "cola": cola, "cola_espera": cola.copy()}


def crear_mutex(nombre: str) -> None:
    _validar_nombre(nombre)
    if nombre in _mutexes or nombre in _semaforos:
        raise ErrorYaExiste(f"El recurso '{nombre}' ya existe.")
    _mutexes[nombre] = _Mutex()


def mutex_lock(nombre: str, pid: int) -> bool:
    """Adquiere el mutex o deja al proceso esperando por su propietario."""
    _validar_nombre(nombre)
    mutex = _mutexes.get(nombre)
    if mutex is None:
        raise ErrorNoExiste(f"No existe el mutex '{nombre}'.")
    proceso = _proceso(pid)
    espera = _esperas.get(pid)
    if espera is not None:
        if espera == ("mutex", nombre):
            return False
        raise ErrorSincronizacion(f"El proceso {pid} ya está esperando un recurso.")
    if proceso.estado == "BLOQUEADO":
        raise ErrorSincronizacion(f"El proceso {pid} ya está bloqueado.")
    if mutex.propietario is None:
        mutex.propietario = pid
        return True

    mutex.cola.append(pid)
    _esperas[pid] = ("mutex", nombre)
    _bloquear(pid, "MUTEX")
    return False


def _entregar_mutex(mutex: _Mutex) -> None:
    while mutex.cola:
        pid = mutex.cola.popleft()
        _esperas.pop(pid, None)
        try:
            _proceso(pid)
        except (ErrorNoExiste, ErrorSincronizacion):
            continue
        mutex.propietario = pid
        _desbloquear(pid)
        return
    mutex.propietario = None


def mutex_unlock(nombre: str, pid: int) -> None:
    _validar_nombre(nombre)
    mutex = _mutexes.get(nombre)
    if mutex is None:
        raise ErrorNoExiste(f"No existe el mutex '{nombre}'.")
    _proceso(pid)
    if mutex.propietario != pid:
        raise ErrorSincronizacion(
            f"El proceso {pid} no es propietario del mutex '{nombre}'."
        )
    _entregar_mutex(mutex)


def _ciclos_interbloqueo() -> list[list[int]]:
    """Encuentra ciclos en el grafo proceso-esperando-por-propietario."""
    grafo: dict[int, int] = {}
    for pid, (tipo, nombre) in _esperas.items():
        if tipo != "mutex":
            continue
        mutex = _mutexes.get(nombre)
        if mutex is not None and mutex.propietario is not None:
            grafo[pid] = mutex.propietario

    visitados: set[int] = set()
    ciclos: list[list[int]] = []
    ciclos_vistos: set[tuple[int, ...]] = set()
    for inicio in grafo:
        camino: list[int] = []
        posiciones: dict[int, int] = {}
        actual = inicio
        while actual in grafo and actual not in visitados:
            if actual in posiciones:
                ciclo = camino[posiciones[actual] :]
                minimo = min(range(len(ciclo)), key=ciclo.__getitem__)
                normalizado = tuple(ciclo[minimo:] + ciclo[:minimo])
                if normalizado not in ciclos_vistos:
                    ciclos.append(list(normalizado))
                    ciclos_vistos.add(normalizado)
                break
            posiciones[actual] = len(camino)
            camino.append(actual)
            actual = grafo[actual]
        visitados.update(camino)
    return ciclos


def detectar_interbloqueo() -> list[int]:
    """Devuelve los PID implicados en ciclos de espera por mutex."""
    implicados = []
    for ciclo in _ciclos_interbloqueo():
        for pid in ciclo:
            if pid not in implicados:
                implicados.append(pid)
    return implicados


def resolver_interbloqueo() -> list[int]:
    """Termina un proceso víctima por ciclo y libera los recursos retenidos."""
    ciclos_iniciales = _ciclos_interbloqueo()
    afectados = []
    for ciclo in ciclos_iniciales:
        for pid in ciclo:
            if pid not in afectados:
                afectados.append(pid)

    from . import procesos

    while (ciclos := _ciclos_interbloqueo()):
        victima = max(ciclos[0])
        procesos.terminar_proceso(victima)
    return afectados


def liberar_recursos(pid: int) -> None:
    """Retira las esperas y libera todos los permisos y mutex del proceso."""
    espera = _esperas.pop(pid, None)
    if espera is not None:
        tipo, nombre = espera
        recurso = _semaforos.get(nombre) if tipo == "semaforo" else _mutexes.get(nombre)
        if recurso is not None:
            recurso.cola = deque(p for p in recurso.cola if p != pid)

    for nombre, semaforo in _semaforos.items():
        retenidos = semaforo.propietarios.pop(pid, 0)
        for _ in range(retenidos):
            _entregar_permiso(nombre, semaforo)

    for mutex in _mutexes.values():
        if mutex.propietario == pid:
            _entregar_mutex(mutex)


def demo_condicion_carrera(
    usar_sincronizacion: bool,
    num_hilos: int,
    iteraciones: int,
) -> int:
    """Demuestra actualizaciones perdidas y cómo evitarlas con un lock real."""
    if not isinstance(usar_sincronizacion, bool):
        raise ValueError("'usar_sincronizacion' debe ser booleano.")
    if any(
        isinstance(valor, bool) or not isinstance(valor, int) or valor < 0
        for valor in (num_hilos, iteraciones)
    ):
        raise ValueError("'num_hilos' e 'iteraciones' deben ser enteros no negativos.")

    contador = 0
    lock = threading.Lock()

    def incrementar() -> None:
        nonlocal contador
        for _ in range(iteraciones):
            if usar_sincronizacion:
                with lock:
                    actual = contador
                    time.sleep(0)
                    contador = actual + 1
            else:
                actual = contador
                time.sleep(0)
                contador = actual + 1

    hilos = [
        threading.Thread(target=incrementar)
        for _ in range(num_hilos)
    ]
    for hilo in hilos:
        hilo.start()
    for hilo in hilos:
        hilo.join()
    return contador
