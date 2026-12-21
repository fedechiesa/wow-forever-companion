# Captura real — operación y resultados del 07/11/2026

**Informe histórico del 07/11.** El 01/12 se comprobó latido obsoleto del 08/11,
sin watcher vivo ni tarea instalada. El estado actual y los comandos revisados
están en [el runbook Windows](WINDOWS_CAPTURE_RUNBOOK.md). Las afirmaciones de
actividad y resultados siguientes describen aquella sesión del 07/11.
El dashboard local está en `http://127.0.0.1:5179/#evidence`.
El recolector no necesita navegador, frontend, PostgreSQL ni conexión de red.

## Qué se encontró y recuperó

Repositorio inicialmente limpio, rama `main`, HEAD
`ffdbff2abd9a5d5f4a53c2e8bc42a3ddb66ebe4a`. Ya existían parser Lua/CBOR,
archivo inmutable con hashes, watcher con debounce/reintentos/deduplicación,
preflight, TrialDatabase y dashboard SQL v2. No había recolector activo,
autoarranque, latido persistente ni integración de su estado en el dashboard.
El runbook anterior requería iniciar manualmente una consola; los scans por sí
solos no iniciaban Companion.

Se localizó la instalación `_forever_` en el volumen D y su SavedVariables
de cuenta; los seis archivos por personaje sólo contienen configuración.
Las rutas completas de cuenta/origen están exclusivamente en el manifiesto privado.
Auctionator instalado declara 341; esto no prueba su versión en cada scan pasado.

| Evidencia recuperada | Bytes | Ítems | Hechos nativos | Resultado |
| --- | ---: | ---: | ---: | --- |
| SavedVariables actual | 133888 | 2719 | 11855 | Archivado íntegro, sin clasificación launch |
| `.bak` de cuenta | 133888 | 2719 | 11855 | Bytes distintos; mismo estado económico |
| `scan01` de estrés | 4701 | 7 | 21 | Archivo separado de estrés |
| `scan02` de estrés | 5725 | 27 | 84 | Archivo separado de estrés |
| Ensayo histórico | — | — | — | Cinco capturas simuladas, conservadas aparte |

Hashes de cuenta: actual `f10086c3d47be3f7244cad16f6044e7d2cdf88d1a0d7414cdf590ad083a31f1a`;
backup `03640bef8b8a40cddbf851440f10e8c686973eb08abcc2cc0811c89994618661`.
Ambos tienen hash económico
`f348546e87624e1d0d17e474653101197213925cc2aaf655ac7e00dc5a76f8e0`.

El archivo actual contiene índices **2485, 2500, 2501 y 2502**. Los 57 hechos
indexados de 2485 coinciden exactamente con `scan02` de estrés. No se mezcló
ese contenido con un dataset launch. Los otros índices tampoco se convirtieron
a fechas civiles: falta verificar la base temporal. Los `m` no tienen fecha.
Son agregados retenidos por Auctionator; no permiten reconstruir cada scan
intradiario ni estados anteriores sobrescritos. No se encontraron archivos
históricos auténticos de lanzamiento adicionales en las ubicaciones revisadas.
Tres directorios de ensayo originales no eran accesibles; se preservaron los
34 archivos legibles y el backup publicado del ensayo, sin cambiar permisos.

## Dónde quedó todo

Fuera de Git, bajo `%LOCALAPPDATA%\WoWForeverCompanion\`:

- `preservation\20261107-123046\`: copias iniciales verificadas, manifiesto con
  diez pares origen/copia y SHA-256; historial de ensayo y manifiesto adicional.
- `local-capture\captures\<SHA>\`: originales actuales y futuros en cuarentena.
- `stress-test-recovered\`: dos capturas antiguas separadas.
- `capture-config.json`: ruta real observada, destino y perfil CBOR explícito.
- `local-capture\runtime\status.json`: latido, salud, conteos y última validación.
- `local-capture\runtime\events.jsonl`: registro persistente de eventos/errores.
- `import-pending.json`: bloqueos y declaración del operador «Horda PvP».
- `authentic-validation.json`: resultado del ensayo con copias auténticas y
  ubicación privada de sus artefactos temporales.

No se modificaron SavedVariables, configuración del cliente ni addon.
Los hashes de los diez originales y sus diez copias volvieron a coincidir al
terminar el ensayo auténtico. El backup inicial reside en el mismo disco del
archivo local: conviene copiarlo luego a otro volumen para proteger ante fallos
físicos. No se borró ningún archivo histórico.

## Uso diario

Desde la raíz del repositorio, en PowerShell:

```powershell
.\scripts\Capture.ps1 Status
.\scripts\Capture.ps1 Start
.\scripts\Capture.ps1 Stop
.\scripts\Dashboard.ps1
```

`Start` abre un proceso oculto del usuario actual; `Stop` solicita parada limpia
mediante un token de ejecución y conserva todo el archivo. Un lock de Windows
impide dos recolectores simultáneos. Reiniciar con la misma configuración vuelve
a verificar el archivo publicado y deduplica. Un latido de más de 15 segundos
se muestra como `stale`; errores de origen/validación/archivo aparecen como
`degraded`. No confundir `last_capture_at` con la última comprobación del archivo:
un contenido idéntico no crea otra captura ni otro scan.

El watcher sondea cada 2 s y exige 4 s de estabilidad. Después de un scan,
WoW debe escribir a disco mediante `/reload` o salida normal. Esperar hasta
que aparezca una nueva captura o comprobación válida. El collector no puede
archivar un scan aún en memoria ni garantizar cambios intermedios sobrescritos.

El dashboard consulta salud cada 5 s. Permite elegir una captura por hash,
buscar IDs, paginar precios exactos, abrir hechos por índice y comparar dos
copias del mismo origen. El cambio compara el `m` sin fecha de esos archivos,
no una rentabilidad, tendencia temporal o precio vivo. Copias económicamente
iguales se señalan expresamente. Ausencias permanecen sin dato; cero permanece
cero. Los precios se transmiten como strings y se presentan sin pérdida de
precisión. Variantes con sufijos arbitrarios/pets quedan fuera de esta proyección
local pública; se conservan íntegramente en el archivo.

La API independiente `app.capture_main:app`, loopback puerto 8001, no importa
settings de SQL ni expone rutas de importación. El launcher no modifica `.env`.
El frontend de inspección usa 5179. Los lectores SQL existentes siguen requiriendo
un backend y contexto propios; no forman parte de esta sesión local de cuarentena.

## Autoarranque preparado, todavía no instalado

Acción concreta pendiente de autorización expresa del usuario:

```powershell
.\scripts\Capture.ps1 PlanStartup
# Sólo después de autorización explícita:
.\scripts\Capture.ps1 EnableStartup -Approved
```

Crearía **WoW Forever Companion Capture** en el Programador de tareas: inicio
de sesión del usuario actual, sin elevación ni contraseña guardada, ejecución
oculta, exclusión de instancias, tres reintentos a un minuto ante fallo y sin
límite de duración. No toca WoW, no abre el frontend, no importa SQL.
No se ejecutó Register-ScheduledTask durante esta entrega. Se verificó sintaxis
del script, pero la instalación/disparo real de la tarea no se probó.

Para retirar posteriormente esa tarea, con autorización:
`.\scripts\Capture.ps1 DisableStartup`. La captura actual continúa hasta Stop.
Sin tarea instalada, después de reiniciar Windows hay que ejecutar Start.
Tras una caída sin supervisor, Status/Dashboard mostrará stale y Start recupera
la captura sin duplicar. No se ensayó un reinicio físico de Windows.

## SQL sigue pendiente por causas comprobadas

No se abrió ni modificó ninguna base de desarrollo o producción. Tampoco se
importó el archivo auténtico a un laboratorio: el usuario autorizó un destino
aislado, pero todavía faltan los requisitos anteriores al destino.

1. Región y economía técnica, alcance shared/faction y contexto de origen por
   captura requieren evidencia. «Horda PvP» es información del operador;
   `portal=US` es configuración actual, no acreditación histórica suficiente.
2. Hay datos de estrés heredados. Se necesita una estrategia de separación de
   fases que preserve el original y su linaje; no basta renombrar el dataset.
3. Tres hechos de precio exceden `2147483647`; máximo `99999990200` copper.
   El guard existente bloquea toda la captura. No se truncó ni filtró contenido,
   ni se amplió el esquema o relajaron contratos para forzar una importación.

Cuando se resuelvan estos bloqueos, usar el preflight existente por SHA y un
contexto `verified-local-capture-v1`, después un laboratorio nuevo verificado
con TrialDatabase y migraciones 005/006. La ingestión automática a SQL no está
activada. Los archivos ya preservados permiten retomar sin perder evidencia.

## Validación realizada

- Regresión backend sin SQL: **966 passed, 1 skipped**. Tras agregar el modo
  independiente y comparación, **42 pruebas de runner/API** aprobadas.
- Compilación TypeScript/Vite y **152 pruebas frontend** aprobadas.
- Proceso real de CLI: caída abrupta controlada, liberación del lock, reinicio,
  deduplicación, modificación controlada, captura nueva y parada limpia.
- Contención Windows: la sustitución atómica del latido reintenta cuando un
  lector impide brevemente reemplazarlo; consulta de estado no mata al runner.
- Copias auténticas: dos archivos, un estado, 2719 ítems/11855 hechos, reinicio
  sin duplicados y consulta HTTP del ítem 2589 (`m=24`), sin cargar psycopg.
- Revisión visual con datos reales: salud activa, hashes, búsqueda, precios,
  advertencias y ocho hechos del ítem 2589; sin fechas inventadas.
- Hashes iniciales/finales de originales y backups; Git sin datos privados,
  sin staging, commit ni push. Docker estaba detenido; pruebas SQL e importación
  auténtica quedaron pendientes, sin levantar ni reutilizar bases existentes.
