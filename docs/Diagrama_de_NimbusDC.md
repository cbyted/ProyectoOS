# Diagrama y arquitectura de NimbusDC

Este documento describe la arquitectura **implementada** de NimbusDC.

## 1. Arquitectura general por capas

El sistema se organiza en tres capas y mantiene el estado de la simulación en instancias globales de cada módulo. El kernel coordina el reloj y los subsistemas; la consola no implementa políticas, sino que traduce comandos a llamadas de la API pública.

```mermaid
flowchart TB

    USER["Operadores del sistema"]
    JSON["Escenarios JSON"]
    TESTS["tests"]

    subgraph API["Capa 1 — API pública"]
        direction LR
        CON["consola.py"]
        K["kernel.py"]
        PROC["procesos.py"]
        MEM["memoria.py"]
        DISK["disco.py"]
        FILES["archivos.py"]
        SYNC["sincronizacion.py"]
        ERR["errores.py"]
        MAIN["__main__.py"]
    end

    subgraph DOMAIN["Capa 2 — Entidades del dominio"]
        direction LR
        EP["Proceso"]
        EM["EspacioDirecciones · Pagina · Marco"]
        EF["NodoArchivo · UsuarioSistema"]
        ED["Solicitudes y caché de disco"]
        ES["Semáforos · mutex · esperas"]
        EK["Reloj · catálogo · llegadas"]
    end

    subgraph POLICY["Capa 3 — Políticas y algoritmos"]
        direction LR
        PC["politicas/mlfq.py<br/>MLFQ + envejecimiento"]
        PM["politicas/lru.py<br/>Reemplazo LRU"]
        PD["GestorDisco<br/>SCAN (LOOK) + caché LRU"]
        PF["politicas/asignacion_archivos.py<br/>Asignación indexada"]
        PS["sincronizacion.py<br/>Semáforos, mutex e interbloqueos"]
    end

    USER --> MAIN
    MAIN --> CON
    JSON --> K
    TESTS -->|"API pública"| K
    TESTS -->|"API pública"| CON

    CON --> K
    CON --> PROC
    CON --> MEM
    CON --> FILES

    K -->|"Llegadas y despacho"| PROC
    K -->|"Ticks de memoria"| MEM
    K -->|"Ticks de E/S"| DISK
    K -->|"Configuración y usuarios"| FILES
    PROC -->|"Instrucciones MEM"| MEM
    PROC -->|"Instrucciones ES"| DISK
    PROC -->|"WAIT / SIGNAL"| SYNC

    ERR -.-> K
    ERR -.-> PROC
    ERR -.-> MEM
    ERR -.-> DISK
    ERR -.-> FILES
    ERR -.-> SYNC
    ERR -.-> CON

    K --> EK
    PROC --> EP
    MEM --> EM
    FILES --> EF
    DISK --> ED
    SYNC --> ES

    PROC --> PC
    MEM --> PM
    DISK --> PD
    FILES --> PF
    SYNC --> PS

    classDef facade fill:#24436d,stroke:#76a5e8,color:#fff
    classDef domain fill:#24594e,stroke:#70bba4,color:#fff
    classDef policy fill:#674c28,stroke:#e0b66d,color:#fff
    classDef transversal fill:#49375b,stroke:#b59bd5,color:#fff
    classDef external fill:#353b48,stroke:#9299aa,color:#fff

    class CON,K,PROC,MEM,DISK,FILES,SYNC,MAIN facade
    class EP,EM,EF,ED,ES,EK domain
    class PC,PM,PD,PF,PS policy
    class ERR transversal
    class USER,JSON,TESTS external
```

`archivos.py` y `disco.py` reciben la misma configuración de bloques, pero mantienen estados independientes: la asignación indexada de archivos no genera solicitudes en el planificador de disco.

## 2. Responsabilidad de cada capa

### Capa 1: API pública

**Ubicación:** `minidc/*.py`

Es la única capa que conocen la consola y las pruebas. Valida parámetros, administra el estado global de su subsistema y delega en entidades y políticas. Las funciones de módulo son fachadas sobre instancias como `kernel._kernel`, `procesos._api`, `memoria._api`, `disco._gestor`, `archivos._sistema` y `consola._consola`.

### Capa 2: Entidades del dominio

**Ubicación:** `minidc/entidades/`

| Grupo | Archivos y entidades | Uso |
| --- | --- | --- |
| Procesos | `proceso.py`: `Proceso` | Estado, programa, métricas, hilos simulados y bloqueo. |
| Memoria | `espacio_direcciones.py`, `pagina.py`, `marco.py` | Tabla de páginas, bits de referencia/modificación y marcos físicos. |
| Archivos | `archivo.py`: `NodoArchivo`, `UsuarioSistema` | Árbol de archivos, permisos y usuarios. |
| Disco | Estructuras internas de `disco.py` | Solicitudes pendientes, servicio activo y caché. |
| Sincronización | Estructuras internas de `sincronizacion.py` | Semáforos, mutex y esperas por proceso. |
| Kernel | Estado de `kernel.py` | Reloj, configuración, catálogo, llegadas y suspendidos. |

### Capa 3: Políticas y algoritmos

| Área | Implementación real | Ubicación |
| --- | --- | --- |
| Planificación de CPU | MLFQ de tres niveles: RR q=4, RR q=8 y FCFS, con envejecimiento y mecanismo de emergencia a los 120 ticks de espera consecutiva. | `politicas/mlfq.py` |
| Reemplazo de páginas | LRU por cuota de marcos, con posibilidad de reemplazo global cuando el proceso no alcanzó su cuota. | `politicas/lru.py` y `memoria.py` |
| Planificación de disco | SCAN (LOOK) bidireccional con prioridad para solicitudes que esperan 100 ticks o más. | `disco.py` |
| Asignación de bloques | Asignación indexada con lista de bloques libres; los bloques de un archivo no son necesariamente contiguos. | `politicas/asignacion_archivos.py` |
| Sincronización | Semáforos con cola FIFO, mutex con propietario, liberación de recursos y detección iterativa de ciclos en el grafo de espera por mutex. | `sincronizacion.py` |

## 3. Flujo de ejecución

`kernel.cargar_escenario(ruta)` lee y valida el JSON, llama a `kernel.iniciar_sistema(config)` y luego instala catálogo, usuarios, semáforos y llegadas. Cada llamada a `kernel.tick()` ejecuta, en orden:

1. Incremento del reloj.
2. Creación de procesos cuyas llegadas corresponden al tick actual.
3. Avance del disco y desbloqueo de procesos cuya E/S terminó.
4. Ejecución del planificador MLFQ en todas las CPU.
5. Detección de hiperpaginación, suspensión y reanudación de procesos.
6. Actualización de la lista de procesos activos.

| Operación | API pública | Entidades involucradas | Política |
| --- | --- | --- | --- |
| Crear proceso | `procesos.crear_proceso()` | `Proceso`, memoria registrada | MLFQ |
| Planificar CPU | `kernel.tick()` → `MLFQ.ejecutar_tick()` | Colas de listos, CPU | MLFQ |
| Acceder a memoria | `memoria.acceder_memoria()` | Tabla de páginas, marcos | LRU |
| Solicitar E/S | `disco.encolar_solicitud_disco()` | Solicitud, cabezal, caché | SCAN (LOOK) |
| Procesar E/S | `disco._avanzar_tick()` o `disco.procesar_disco()` | Solicitudes pendientes | SCAN (LOOK) |
| Crear o escribir archivo | `archivos.fs_escribir()` | Nodo, bloques, usuario | Asignación indexada |
| Adquirir recurso | `sincronizacion.semaforo_wait()` | Semáforo y cola | FIFO |
| Detectar bloqueos | `sincronizacion.detectar_interbloqueo()` | Mutex y esperas | Grafo de espera |

### Ejemplo: instrucción `MEM`

```mermaid
flowchart TB
    A["kernel.tick()"] --> B["Despacho mediante MLFQ"]
    B --> C["El proceso ejecuta: MEM direccion"]
    C --> D["memoria.acceder_memoria(pid, direccion)"]
    D --> E["Consultar tabla de páginas"]
    E --> F{"¿Página presente?"}
    F -->|Sí| G["Retornar marco físico"]
    F -->|No| H["Seleccionar página para reemplazo"]
    H --> I["Política LRU"]
    I --> J["Registrar fallo de página"]
    J --> K["Proceso BLOQUEADO durante 5 ticks"]
    K --> L["kernel.tick(): comprobar finalización"]
    L --> M["Proceso vuelve a LISTO"]
    G --> N["Continuar ejecución"]
    M --> N
```

Las instrucciones `ES` bloquean al proceso hasta que el disco completa la solicitud. Las instrucciones `WAIT` y `SIGNAL` usan semáforos; si el proceso no obtiene el permiso, queda bloqueado hasta que otro proceso lo libere. Al terminar un proceso se liberan sus marcos, solicitudes de disco y recursos de sincronización.

## 4. Relación con los prototipos

| Capa | Prototipo 1 | Prototipo 2 | Prototipo 3 |
| --- | --- | --- | --- |
| API pública | `kernel`, `procesos`, `consola`, `errores` | `memoria`, `disco`, `archivos` | `sincronizacion` e integración general |
| Entidades | Reloj, llegadas, procesos | Páginas, marcos, nodos de archivo | Semáforos, mutex y esperas |
| Políticas | MLFQ | LRU, SCAN (LOOK), asignación indexada | Semáforos, mutex y detección de interbloqueos |

## 5. Decisiones de diseño

1. **Las políticas no contienen la fachada pública.** MLFQ decide el despacho, pero `procesos.py` expone la API que usan el kernel y la consola.
2. **Las entidades no implementan algoritmos.** `Proceso`, `Pagina`, `Marco` y `NodoArchivo` conservan estado; las decisiones se toman en políticas o módulos gestores.
3. **El kernel coordina, no reemplaza a los subsistemas.** `kernel.tick()` ordena llegadas, disco, CPU, memoria y sincronización.
4. **Los requisitos medibles se validan con pruebas.** RP1–RP3, RM1–RM3, RD1, RF1, RS1 y RS2 se comprueban en auditorías y escenarios.
5. **El disco y el sistema de archivos son estados separados.** `df` consulta la asignación indexada de archivos, no las métricas del cabezal ni la caché de `GestorDisco`.

## 6. Estructura de directorios

```text
minidc/
├── __init__.py
├── __main__.py
├── kernel.py
├── procesos.py
├── memoria.py
├── disco.py
├── archivos.py
├── sincronizacion.py
├── consola.py
├── errores.py
├── entidades/
│   ├── archivo.py
│   ├── espacio_direcciones.py
│   ├── marco.py
│   ├── pagina.py
│   └── proceso.py
└── politicas/
    ├── asignacion_archivos.py
    ├── lru.py
    └── mlfq.py
```

Las pruebas se organizan en `tests/*_test.py` (suites originales por módulo), `tests/test_auditoria_*.py` (auditorías de caja negra) y `tests/scenarios/` (escenarios de módulos e integración).
