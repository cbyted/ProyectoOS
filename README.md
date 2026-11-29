# NimbusDC — Simulador de Sistema Operativo (`minidc`)

Implementación en Python de un núcleo de sistema operativo simulado para **NimbusDC**, un mini centro de datos multiusuario que ejecuta cargas heterogéneas mediante simulación de tiempo discreto. Todo el estado (procesos, memoria, disco, archivos y sincronización) vive en memoria; no se crean archivos ni procesos reales del sistema anfitrión.

**Asignatura:** Sistemas Operativos 1 (IS734) — Universidad Tecnológica de Pereira  
**Realizado por:** Sebastián Peñuela, Víctor Rojas & Juan José Posada

## Arquitectura

El paquete `minidc` separa la fachada pública, las entidades del dominio y las políticas:

1. **Módulos del sistema (`minidc/*.py`):** exponen las funciones usadas por el kernel, la consola y las pruebas.
2. **Entidades (`minidc/entidades/`):** procesos, marcos, páginas, espacios de direcciones, nodos de archivo y usuarios.
3. **Políticas (`minidc/politicas/`):** planificación MLFQ, reemplazo LRU y asignación indexada de bloques.
4. **Pruebas (`tests/`):** suites por módulo, auditorías de caja negra y escenarios de integración.
5. **Ejemplos (`examples/`):** escenarios JSON listos para cargar desde la consola.

Los módulos mantienen instancias globales que el kernel reinicia de forma coordinada. `kernel.cargar_escenario(ruta)` valida el JSON, llama a `kernel.iniciar_sistema(config)` y después instala catálogo, usuarios, semáforos y llegadas. No se debe llamar a `iniciar_sistema()` después de cargar un escenario porque se perdería su contenido.

### Políticas implementadas

| Área | Implementación |
| --- | --- |
| Planificación de CPU | MLFQ de tres niveles: RR con quantum 4, RR con quantum 8 y FCFS, con envejecimiento y antiinanición. |
| Memoria | Paginación con LRU por cuota de marcos y detección de hiperpaginación. |
| Disco | SCAN (LOOK) bidireccional con tope de espera y caché LRU de bloques. |
| Archivos | Árbol en memoria con permisos Unix y asignación indexada de bloques. |
| Sincronización | Semáforos, mutex, liberación de recursos y detección iterativa de interbloqueos por grafo de espera. |

## Requisitos

- Python 3.10 o superior (Recomendamos Python 3.14).
- `pytest` para ejecutar las pruebas.

```bash
python -m pip install pytest
```

## Iniciar la consola

Desde la raíz del repositorio:

```bash
python -m minidc
```

Sin argumentos se carga `examples/escenario_demo.json`. Este escenario crea los usuarios `cliente_a` y `cliente_b` y deja disponibles los programas `web`, `analitica` y `respaldo` para el comando `run`.

También se puede seleccionar otro escenario y el usuario inicial:

```bash
python -m minidc --escenario ruta/al/escenario.json
python -m minidc --escenario examples/escenario_auditoria_carga_web.json --usuario webuser
```

El comando interactivo `help` muestra la ayuda y `exit` o `quit` cierran la sesión. `Ctrl+C` y el final de la entrada también cierran la consola mostrando el resumen final.

## Comandos de consola

| Grupo | Comandos |
| --- | --- |
| Archivos | `pwd`, `cd [RUTA]`, `ls [-l] [RUTA]`, `mkdir RUTA`, `touch ARCHIVO`, `cat ARCHIVO`, `echo TEXTO [> ARCHIVO \| >> ARCHIVO]`, `rm [-r] RUTA`, `chmod MODO_OCTAL RUTA`, `ln -s DESTINO ENLACE`, `tree [RUTA]` |
| Procesos y kernel | `ps`, `run NOMBRE`, `kill PID`, `tick N`, `top` |
| Recursos | `free`, `df`, `whoami` |
| Sesión | `help`, `exit`, `quit` |

`tick N` exige `N >= 1` en la consola. Los errores controlados se muestran con el prefijo `Error:`. No existen alias de Windows (`dir`, `cls`, `copy`, etc.) porque esos comandos no están implementados en `consola.py`.

## Escenarios JSON

Un escenario contiene una configuración obligatoria y secciones opcionales:

```json
{
  "config": {
    "num_cpus": 2,
    "marcos_fisicos": 16,
    "tam_pagina": 256,
    "bloques_disco": 200,
    "tam_bloque": 512,
    "cache_bloques": 8
  },
  "usuarios": ["cliente_a"],
  "semaforos": {"recurso": 1},
  "catalogo": {
    "web": {
      "memoria_bytes": 1024,
      "cuota_marcos": 3,
      "prioridad": 1,
      "programa": [["CPU", 2], ["MEM", 0], ["ES", 5], ["CPU", 1]]
    }
  },
  "llegadas": [
    {"tick": 10, "programa": "web", "usuario": "cliente_a"}
  ]
}
```

Las instrucciones admitidas por los programas son `CPU`, `MEM`, `ES`, `WAIT` y `SIGNAL`. Las llegadas de tick `0` se crean al cargar el escenario; las futuras se crean al alcanzar su tick. La simulación avanza únicamente con `tick N` o mediante `kernel.ejecutar_ticks()`.

## Pruebas

Ejecutar toda la suite:

```bash
python -m pytest
```

La suite actual contiene **215 casos** y no requiere configuración adicional de pytest. También se pueden ejecutar por grupos:

```bash
# Auditorías
python -m pytest tests -k auditoria -v

# Escenarios de módulos e integración
python -m pytest tests/scenarios -v

# Suites originales por módulo
python -m pytest tests/archivos_test.py tests/consola_test.py tests/disco_test.py \
  tests/kernel_test.py tests/memoria_test.py tests/procesos_test.py -v
```

`tests/sincronizacion_test.py` existe pero está vacío; la sincronización se cubre en las auditorías y en `tests/scenarios/test_synchronization.py`.

## Estructura del repositorio

```text
proyectoOS/
├── docs/
│   ├── Diagrama_de_NimbusDC.md
│   ├── Informe.pdf
│   └── arquitectura_y_pruebas.md
├── examples/
│   ├── escenario_auditoria_carga_web.json
│   ├── escenario_auditoria_web_integracion.json
│   └── escenario_demo.json
├── minidc/
│   ├── entidades/
│   │   ├── archivo.py
│   │   ├── espacio_direcciones.py
│   │   ├── marco.py
│   │   ├── pagina.py
│   │   └── proceso.py
│   ├── politicas/
│   │   ├── asignacion_archivos.py
│   │   ├── lru.py
│   │   └── mlfq.py
│   ├── __init__.py
│   ├── __main__.py
│   ├── archivos.py
│   ├── consola.py
│   ├── disco.py
│   ├── errores.py
│   ├── kernel.py
│   ├── memoria.py
│   ├── procesos.py
│   └── sincronizacion.py
├── tests/
│   ├── scenarios/
│   │   ├── conftest.py
│   │   ├── test_console.py
│   │   ├── test_disk.py
│   │   ├── test_filesystem.py
│   │   ├── test_integration.py
│   │   ├── test_kernel_processes.py
│   │   ├── test_memory.py
│   │   └── test_synchronization.py
│   ├── archivos_test.py
│   ├── conftest.py
│   ├── consola_test.py
│   ├── disco_test.py
│   ├── kernel_test.py
│   ├── memoria_test.py
│   ├── procesos_test.py
│   ├── sincronizacion_test.py
│   ├── test_auditoria_console.py
│   ├── test_auditoria_disk.py
│   ├── test_auditoria_filesystem.py
│   ├── test_auditoria_integration.py
│   ├── test_auditoria_kernel_processes.py
│   ├── test_auditoria_memory.py
│   └── test_auditoria_synchronization.py
├── .gitignore
└── README.md
```

## Documentación adicional

- [`docs/Diagrama_de_NimbusDC.md`](docs/Diagrama_de_NimbusDC.md): capas, módulos y flujo de ejecución.
- [`docs/Informe.pdf`](docs/Informe.pdf): informe de la implementación interna de cada módulo y cobertura de las pruebas.
