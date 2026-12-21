# Recopilación local en Windows — 01/12/2026

Este procedimiento sólo archiva SavedVariables guardados por WoW. No controla
el juego, no importa SQL, no consulta AHledger y funciona sin API, React o DB.
La tarea programada requiere autorización explícita después de revisar su plan.
Las rutas de cuenta, configuración, manifiestos y logs permanecen fuera de Git.

## Diagnóstico

Se revisaron Git, README, arquitectura, roadmap, Fase 6 y captura 5A. Ya existían
archivador, polling con estabilización/reintentos, runner con lock y un lanzador
Windows con opción de autoarranque pendiente. No se reemplazó el archivador.
El 01/12 no había proceso de captura ni tarea programada. El último latido era
del 08/11 a las 07:05 UTC; decía watching, pero estaba obsoleto. El último evento
registrado era del 07/11. No existe evidencia del motivo exacto de la salida
(cierre de sesión, reinicio o fallo); sí de que faltaba autoarranque/supervisión.
Los scans del addon por sí solos no iniciaban Companion.

También cambió el formato real: el addon instalado declara 357 y el mercado
observado se llama `PvP Horde`, con bloques CBOR y marcadores serialized/suffixes.
El perfil anterior no tenía mapping para esa clave ni soporte de bloques. Además,
los archivos superan los antiguos límites de cantidad de hechos del capturador.
Aun iniciando el runner anterior, esas capturas no habrían sido aceptadas.

## Archivos verificados y rescate

El origen seleccionado es el SavedVariables de cuenta de la instalación
`_forever_` en el volumen D, coincidente con la configuración privada previa,
fechas y tamaños indicados por el operador. La ruta absoluta se consulta con
Status y queda en el manifiesto privado. No se eligieron archivos por personaje,
instalaciones Classic/Anniversary ni la carpeta de backups como fuente del watcher.

| Archivo observado | Modificación, Buenos Aires | Bytes | Ítems/variantes | Hechos nativos | SHA-256 |
| --- | --- | ---: | ---: | ---: | --- |
| Auctionator.lua | 01/12/2026 01:50:08 | 5010501 | 55302 | 531394 | `50509819feff2d1744feff496a0c02d3412c2e9450bbc937f6c8abab70290387` |
| Auctionator.lua.bak | 30/11/2026 21:21:04 | 4471134 | 54044 | 461146 | `180ed4542d5819d461c46af95abf38c08569de83e7befefbdef47aac7aac0d1d` |

Las dos copias manuales de Desktop/luabackup coinciden exactamente con sus
originales por SHA-256. El manifiesto privado de rescate conserva origen, rol
current/bak, ruta de backup, modificación, hash y referencia a cada captura.
El rescate dejó **4 capturas y 3 estados económicos distintos**, incluidos los
2 originales del 07/11. Los dos estados recientes se archivaron completos y con
sus hashes verificados. Manifiesto privado:
`%LOCALAPPDATA%\WoWForeverCompanion\preservation\20261201-160223\manifest.json`.
Los originales y los backups manuales no se escriben, renombran ni eliminan.
Las capturas del 07/11 conservan sus bytes y metadatos originales.

Los índices retenidos son 2500/2501 y 2505–2525 en el actual; el .bak añade 2504.
Son buckets nativos sin conversión a fechas civiles. `m` sigue sin fecha. Los dos
archivos contienen dos hechos de precio mayores que 2147483647; máximo
42000000000 copper. Se conservan exactos: no se recorta ni filtra la captura.
La ingestión seguiría bloqueada por precios, contexto no verificado y por el
formato 357, que no se habilitó en el importador. La región, economía, alcance,
facción verificada y versión del addon/codec en cada scan siguen pendientes.

El mapping local explícito `PvP Horde=PvP` se basa en la clave guardada, la
declaración previa del operador «Horda PvP» y el constructor legacy instalado
(GetRealmName + UnitFactionGroup). Permite validar la estructura; no acredita
la identidad económica ni la región de todos los hechos. La versión seleccionada
en los metadatos permanece null. El perfil cbor-definite describe bytes que se
pudieron decodificar; no prueba quién los serializó en cada scan pasado.

## Cambios pequeños sobre lo existente

- El capturador local admite bloques consecutivos, CBOR anidado acotado y el
  marcador suffixes. Rechaza huecos, colisiones, markers inválidos y contenido
  parcial; preserva todas las claves/variantes y hechos l/h/a/m.
- Límite local: 16 MiB de bytes, 4 millones de nodos compartidos, un millón de
  hechos y de observaciones proyectadas; el límite estructural nativo sigue en
  200000. Precios hasta 2**63-1; cantidades/índices mantienen 32 bits. Los límites
  y contratos de ingestión no cambian. Un formato/límite no soportado se reporta
  como degraded y se reintenta; no se publica una captura incompleta.
- El SHA económico mantiene exactamente el contrato canónico v1 y ahora se
  calcula sin duplicar todos los hechos en diccionarios/JSON grandes. La caché
  en memoria de verificaciones completas se acota a 256 entradas: sólo se
  reutiliza tras comprobar nuevamente bytes originales, SHA y metadatos exactos.
  Status lee el último resumen verificado del runtime, sin reparsar el histórico.
  Durante starting ese resumen puede estar todavía pendiente de actualización.
- Latido separado durante validaciones grandes, último cambio observado
  persistente y diagnóstico privado con fuente, destino, lock y última captura.
- Logs rotativos: events.jsonl y hasta tres backups de 1 MiB. No contienen Lua,
  cuentas ni rutas de origen. La configuración y el runtime están bajo LOCALAPPDATA.

## Uso y consulta sin importar

Desde la raíz del repositorio:

```powershell
.\scripts\watcher_status.ps1
.\scripts\Capture.ps1 Status
.\scripts\Capture.ps1 Start
.\scripts\Capture.ps1 Stop
```

Status informa running (lock vivo), health, source, archive, heartbeat_at,
last_change_observed_at, last_capture_at, last_capture_id, capture_count,
economic_state_count, last_error, startup_task y startup_enabled. Los tiempos son de
observación/adquisición, nunca timestamps de scans; runtime usa UTC y PowerShell
puede mostrarlos con el huso local explícito. Un latido de más de 15 s es
stale. running=false con health=stale identifica salida sin parada limpia.
last_success_at informa la última validación, incluso si los bytes eran idénticos.
Stop es una solicitud limpia; esperar running=false antes de un backup. Durante
una captura grande puede tardar en terminar su validación. Un stop anterior no
frena otra ejecución porque está vinculado a su run_id.

Para listar metadatos sin leer/importar SQL:

```powershell
$state = .\scripts\Capture.ps1 Status | ConvertFrom-Json
Get-ChildItem -LiteralPath (Join-Path $state.archive 'captures') -Filter metadata.json -Recurse |
  ForEach-Object { Get-Content -LiteralPath $_.FullName -Raw | ConvertFrom-Json } |
  Select-Object capture_id,captured_at,item_count,native_fact_count,market_sha256
```

El dashboard local existente es opcional; los CLI de importación y migraciones
no forman parte de este procedimiento. Logs: `$state.archive\runtime\events.jsonl`.
Ante error, revisar last_error y los logs privados; corregir configuración/ruta
antes de reiniciar. Los errores repetidos por candidato se acotan y reintentan.

## Revisar e instalar autoarranque

```powershell
.\scripts\Capture.ps1 PlanStartup
# Solicitar aprobación explícita al operador después de mostrar ese plan.
.\scripts\Capture.ps1 EnableStartup -Approved
.\scripts\watcher_status.ps1
```

Se instala una única tarea **WoW Forever Companion Capture** al iniciar sesión
del usuario actual, LogonType Interactive, RunLevel Limited, sin contraseña,
sin elevación y sin servicio de sistema. Ejecuta pythonw del venv con run_capture.py
y la configuración privada indicada. No abre consolas ni depende de otros servicios.
No cambia las políticas globales de ejecución de PowerShell.

La tarea permite baterías, no tiene límite de ejecución, usa StartWhenAvailable,
IgnoreNew y tres reintentos separados por un minuto ante salida de fallo. El lock
vivo del runner también impide duplicar procesos iniciados desde Start. Instalar
conserva el watcher que ya está activo y prueba el disparo de la tarea. Si su lock
ya está ocupado, la ejecución nueva finaliza correctamente sin crear otro watcher.
La tarea queda Ready/Lista y habilitada; el recolector actual continúa sin relevo.
En el próximo inicio de sesión la tarea iniciará y supervisará su propio watcher.
Los reintentos por fallo se aplican a procesos lanzados por la tarea, no adoptan
un proceso manual que ya estaba abierto.
Start usa la tarea existente habilitada; sin tarea, inicia un proceso oculto.
No se sobrescribe una tarea preexistente con el mismo nombre.

Stop termina normalmente y no dispara reintentos. Un fallo fatal devuelve código
no cero y permite los reintentos de la tarea; tras agotarlos, revisar Status y
reiniciar manualmente con Start. Si el archivo o su directorio aún no existen,
el watcher espera y se recupera al aparecer. No apagar o reiniciar Windows sólo
para esta validación: comprobar el próximo inicio de sesión cuando corresponda.

La preparación inicial se probó con registro de tarea interceptado. Después de
la autorización explícita del 01/12 se instaló y probó el disparo real de Windows:
resultado 0, sin detener ni duplicar la instancia existente. La lectura efectiva
del Programador confirma RunLevel Limited y LogonType Interactive; el XML queda
conservado en privado. El primer disparo tras inicio de sesión, el reinicio físico
y el scan+/reload siguen pendientes de ocurrir realmente.

Para detener y retirar el autoarranque, conservando todas las capturas:

```powershell
.\scripts\Capture.ps1 Stop
# Esperar running=false en Status.
.\scripts\Capture.ps1 DisableStartup
.\scripts\watcher_status.ps1
```

## Verificación con WoW real

1. Ejecutar Status: running=true, health=watching y source apuntando a `_forever_`.
   Anotar capture_count, last_capture_id, last_success_at y last_change_observed_at.
2. Abrir WoW Forever manualmente, entrar con el personaje correspondiente, abrir
   la AH y completar el scan de Auctionator. Esperar su finalización.
3. Escribir `/reload` manualmente y esperar que vuelva la interfaz.
4. Esperar al menos la ventana de estabilidad (4 s, polling cada 2 s) y el tiempo
   de parseo/validación. En estos archivos grandes puede superar un minuto.
   Consultar Status hasta que avance last_success_at y last_error sea null.
5. Si cambiaron bytes, debe aparecer otra captura con su SHA completo. Si son
   idénticos, no aumenta capture_count; el evento identical y la validación
   reciente son el resultado correcto. Un estado económico equivalente puede
   conservar otros bytes como evidencia independiente sin duplicar su estado.
6. Después del siguiente inicio de sesión autorizado, consultar Status y comprobar
   tarea Running, lock vivo y latido reciente. No confundir esta prueba con un
   reinicio de proceso realizado sobre fixtures.

Este procedimiento no se simula como un `/reload` validado. El watcher sólo lee
lo que WoW ya publicó en disco; no puede observar scans todavía en memoria.

## Apagado, sobrescrituras y backups

Con la PC apagada, sin sesión iniciada o con el watcher detenido no hay lectura.
Al iniciar vuelve a comprobar el archivo existente, incluso si cambió estando
apagado. Puede rescatar ese estado conservado, pero no los intermedios perdidos.
El .bak del juego sólo conserva otra versión y también puede sobrescribirse.
Si WoW reemplaza varios estados antes de la lectura estable, el watcher puede
perderlos. La estabilidad no prueba que un scan terminó: sólo evita copiar una
escritura cambiante. Los agregados de Auctionator no reconstruyen cada scan ni
sus horas; tampoco constituyen ventas, volumen o subastas individuales.

Para respaldar: Stop, esperar running=false y copiar completa la carpeta
`%LOCALAPPDATA%\WoWForeverCompanion` a una carpeta nueva privada, idealmente en otro
volumen. Incluye captures, pending, preservation, configuración, sidecars y runtime.
No reutilizar/mezclar un destino de backup; comparar rutas relativas, tamaños y
SHA-256 de cada archivo. Conservar readonly de los originales archivados y no
editar metadata.json. Reiniciar con Start. No copiar datos privados al repositorio.
Una copia en el mismo disco no protege contra su fallo físico.

## Estado comprobado de esta entrega

El 01/12 a las 13:09 de Buenos Aires el watcher oculto estaba running=true,
health=watching, last_error=null, con latido reciente. Releyó el Lua actual al
iniciar y emitió identical: conservó las 4 capturas/3 estados, sin duplicar.
Después de autorización explícita, a las 13:45 se instaló y habilitó la tarea
**WoW Forever Companion Capture** sin elevación. Su disparo de prueba finalizó
con código 0 y quedó Ready/Lista, conservando el watcher PID 5556, el mismo run_id
y la hora de arranque previa. No hay otro watcher: los dos procesos pythonw del
venv corresponden al launcher y su worker original, ambos iniciados antes de
instalar la tarea. Se verificaron nuevamente hashes, tamaños, modificaciones y
atributos de los ocho archivos de las cuatro capturas; el Lua auténtico y su .bak
también permanecen intactos. Los informes y el XML de la tarea están en el
directorio privado preservation/20261201-160223 (startup-before.json,
startup-after.json, startup-task-verification.json y startup-task.xml).
La prueba manual scan+/reload y el próximo inicio de sesión/reinicio siguen
pendientes; no se simuló su aprobación.

## Validación de esta revisión

442 pruebas backend sin SQL aprobadas, una prueba auténtica opt-in omitida y
advertencias existentes de dependencias/validadores. Cubren parsers anteriores,
fallos parciales, deduplicación económica y por bytes, compatibilidad local de
bloques, presupuesto compartido, conservación del hash canónico, proceso CLI
real con caída/reinicio/lock/parada, latido y rotación de logs. El lanzador oculto
se probó con rutas temporales con espacios y una sola instancia; PlanStartup y
el guard de autorización se probaron sin registrar ninguna tarea real.
No se tocaron migraciones 001–006, cálculos 3A/3B ni datos PostgreSQL.
