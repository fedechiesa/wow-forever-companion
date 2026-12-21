# Fase 7 — Integración real de mercado

01/12/2026, America/Buenos_Aires. **Veredicto: PARTIALLY READY.** El circuito
357 → PostgreSQL → API → React se validó con fixtures representativos, incluidos
600000 hechos. La primera importación auténtica sigue bloqueada por contexto
incompleto y requiere autorización específica posterior por captura y destino.
No se activó ingestión automática, no se crearon tareas Windows ni se modificaron
bases existentes. No se hizo staging, commit ni push.

## Estado inicial y camino reutilizado

Rama main, HEAD `ffdbff2`. Había cambios locales de captura, parser de bloques,
scripts Windows, diagnóstico y dashboard local; se preservaron y se guardó una
referencia privada de los archivos antes de editar. Se revisaron README,
arquitectura, roadmap, Fase 6, runbooks, archivado, parser, importador, migraciones
001–006 y lectores v2. El watcher y la tarea existente se consultaron sin pararlos,
reiniciarlos o modificarlos.

El camino existente ya conservaba originales con SHA-256, hashes económicos,
contexto por captura, TrialDatabase, exports v2 sellados, hechos inmutables,
recepciones independientes y lectores READ ONLY. No se creó otro almacén de precios.
Los bloqueos eran: ingestión restringida a 341, modelos/SQL de 32 bits, límite de
200000 hechos, JSON monetario numérico y descarga completa del estado en React.

## Auditoría auténtica, exclusivamente de lectura

Se encontraron **6 originales, 4 estados económicos**, frente a los 5 indicados
al comenzar. La captura adicional es económicamente equivalente a otra reciente,
con distinto hash de bytes. No se eliminó ni fusionó ninguna copia.
Todos los SHA de originales y metadatos se comprobaron y los seis archivos se
parsearon y contrastaron contra sus metadatos completos, sin SQL ni red.

| Capturas por adquisición | Copias | Bytes por copia | Ítems/variantes | Hechos | Máximo copper |
| --- | ---: | ---: | ---: | ---: | ---: |
| 07/11 | 2 | 133888 | 2719 | 11855 | 99999990200 |
| Rescate .bak del 01/12 | 1 | 4471134 | 54044 | 461146 | 42000000000 |
| Rescate actual del 01/12 | 1 | 5010501 | 55302 | 531394 | 42000000000 |
| Adquisiciones recientes del 01/12 | 2 | 5441731 | 55693 | 589151 | 42000000000 |

Los pares del 07/11 y de las adquisiciones recientes comparten respectivamente
su hash económico, conservando SHA de archivo distintos. No hubo errores de
parsing. El perfil observado es cbor_definite en las dos antiguas y mixed
(Lua + bloques CBOR) en las cuatro recientes; DB nativa 8, realm version 2.
La selección histórica de versión del addon permanece null; no se reescribió.
Las antiguas tienen tres precios superiores a INTEGER; las recientes, dos.
Disponibilidad máxima observada: 246214, dentro de int32. Los precios son enteros
exactos y positivos; no se recortó ni omitió un hecho.

Los dos originales antiguos contienen el bucket de estrés 2485 ya identificado.
Las cuatro copias recientes no lo contienen, pero esa ausencia no certifica que
todo su contenido sea launch. Los índices retenidos y m sin fecha no reconstruyen
cada scan. captured_at representa adquisición, no hora de escaneo ni día de mercado.
IDs, SHA completos, horas UTC, listas de buckets y resultados de cada original
quedan en el informe privado externo; no se copiaron Lua ni rutas de cuenta aquí.

## Contexto: confirmado, inferido y desconocido

| Campo | Evidencia y estado |
| --- | --- |
| Origen local | Ruta de cuenta de la instalación Forever previamente seleccionada, hashes del archivo/backup/archivo histórico y watcher: confirmado como origen leído. Las referencias completas son privadas. |
| Formato | DB8/v2 y perfil de bytes cbor-definite/bloques validados. Es un perfil de lectura, no identificación del productor de cada scan. |
| Addon instalado | TOC actual declara 357. No demuestra la versión de cada precio pasado. |
| Cliente instalado | Wow.exe declara 1.60.1.71139. No se trasladó ese build a capturas antiguas. |
| Región | Configuración actual portal=US. Inferencia insuficiente para fijar el namespace técnico de una economía o su historia. |
| Reino/facción | Etiqueta nativa y declaración previa del operador «Horda PvP». El constructor legacy concatena reino y facción; no acredita por sí solo toda la identidad económica. |
| Ámbito AH | Shared/faction y posible conjunto de reinos conectados necesitan evidencia específica. |
| Dataset/fase | Launch es el objetivo. Debe revisarse el contenido retenido por SHA; los archivos con estrés heredado no se reclasifican por su hora de copia. |
| Captura/codec | Build/addon al capturar y productor efectivo pueden permanecer desconocidos cuando no haya evidencia suficiente; no se inventan timestamps. |

Se requiere un contexto revisado para cada SHA: alias del observador y referencia
de origen, región técnica y referencia, dataset/fase de todo el contenido,
identificador estable de economía, claim de reino o null explícito, ámbito AH y
referencia, facción verificada cuando sea faction. Una selección de perfil 357
no afirma por sí sola una versión histórica del addon.

`backend/scripts/capture_context.py` crea borradores **incompletos** sólo bajo el
directorio privado de contextos de LOCALAPPDATA, sin sobrescribirlos ni copiar Lua.
Su acción check valida estructura y refs; no autentica independientemente sus
claims. Se generó un borrador para el SHA reciente y el preflight real devolvió
`invalid_verified_context`, antes de cargar settings/SQL. No se creó un contexto
synthetic/stress_test para una captura launch.

## Contratos y modelo numérico

- 340/341, normalización HTTP, snapshots completos y acumulados 003 conservan
  sus límites originales. No cambiaron los motores 3A/3B.
- `Auctionator357Batch` y `Auctionator357Adapter` reutilizan el lector local,
  validadores nativos y linaje v2. Aceptan hasta un millón de hechos/observaciones,
  4 millones de nodos compartidos y 16 MiB; conservan variantes completas.
- Precios 357: enteros estrictos 0..9223372036854775807. Disponibilidad e índices
  siguen en int32. Se rechazan bool, fracciones, negativos y valores superiores,
  antes de conectar; no hay redondeo, truncamiento o importación parcial.
- El servicio reconstruye los modelos desde diccionarios, contrasta proyección y
  evidencia, verifica binding/procedencia y exige TrialDatabase y esquema 007.
- Para 357 no simulado hay además autorización explícita de **un SHA completo**,
  tanto en CLI como en servicio. El default sigue bloqueado. El flag no sustituye
  autorización humana ni un contexto válido; no se utilizó con originales.

Se eligió BIGINT para copper entero exacto: su rango firmado cubre los valores
observados y el límite probado. [Documentación oficial de PostgreSQL 16](https://www.postgresql.org/docs/16/datatype-numeric.html).

## Migración 007 y seguridad transaccional

`007_auctionator_357_bigint.sql` es nueva; 001–006 conservan sus bytes.
Se verificaron primero físicamente los tipos/restricciones originales en el lab.
Sólo `partial_export_facts.value` pasa a BIGINT. Disponibilidad sigue limitada a
int32 y el trigger conserva ese límite también para todos los hechos 340/341.
El header permite hasta un millón de hechos sólo para 357. Se extienden checks
de versión/lifecycle y se exige canonical v2 para 357; no se añaden acumulados.

La inserción 357 usa COPY en bloques de 10000 dentro de una transacción, con
triggers, sellado, recibos y retries existentes. El primer ensayo de escala
expuso lectura repetida del manifiesto completo y agotó el timeout: rollback
correcto. La solución agrega una caché pequeña `market_identity_cache`, derivada
por trigger, comprobada contra el manifiesto y protegida al sellar. Los headers
históricos permanecen con null, sin reescribir evidencia; su validación conserva
el fallback al manifiesto original. No se levantó el timeout de TrialDatabase ni
se desactivó ningún trigger.

Se probó 007 desde bases vacías y sobre 006 poblada con evidencia sellada: todos
los valores previos y secuencias se conservaron. Un fallo controlado revirtió el
DDL y dejó INTEGER; después la aplicación completa de 007 fue correcta. No se
aplicó esta migración a desarrollo ni a otra base preexistente del usuario.

## API y dashboard

El contrato público pasa a `5c1-v2`: l/h/m y minimum_copper se serializan como
strings decimales; cantidades/buckets siguen numéricos acotados. OpenAPI genera
tipos y validadores frontend. El cliente verifica también el rango int64 y
MoneyValue usa BigInt. No se convierte un precio a Number.

El dashboard existente conserva selección explícita de dataset/economía/estado,
procedencia, IDs/variantes, nombres de catálogo vigente cuando existen y placeholders
sin permisos de imágenes. No se hicieron solicitudes a AHledger.
Para estados grandes usa el nuevo GET `/evidence/v2/markets/{market}/states/{state}/items`:
25 items por página, con sus buckets completos y búsqueda por ID/variante. Evita
volver a agrupar el estado completo en miles de solicitudes. La página tiene
un límite explícito de 10000 registros; si un item excepcional lo supera, falla
sin mostrar una página truncada y queda disponible el lector de hechos paginado.
Los estados pequeños mantienen el flujo anterior. El endpoint /facts sigue
consultable. No se asignan ventas, oferta viva ni fechas civiles a mínimos/buckets.
Backend y frontend deben reiniciarse/actualizarse juntos para el nuevo contrato.

## Laboratorio y resultados

Docker estaba apagado. Se usaron binarios portátiles PostgreSQL 16.16 obtenidos
por el enlace de [Windows/PostgreSQL](https://www.postgresql.org/download/windows/)
a [EDB](https://www.enterprisedb.com/download-postgresql-binaries?lang=en), con
SHA-256 cotejado con su archivo oficial. Se inicializó un clúster temporal nuevo,
loopback, puerto propio, contraseña aleatoria privada y bases `_test` separadas
para fixtures, regresión y referencia vacía. No se instalaron servicios Windows.
No se arrancó Docker ni ningún servidor PostgreSQL existente. Al finalizar se
detuvieron sólo la API y el clúster creados para este laboratorio; sus archivos
privados y resultados se conservaron para revisión. No quedó autoarranque del lab.

Un guard externo de ensayo rechazó conexiones psycopg fuera del puerto de este
clúster, sin importar psycopg en procesos offline que no lo usaban. DATABASE_URL
apuntó a la referencia nueva, no a desarrollo. Los tests de error de credenciales,
identidad y sesión siguieron usando TrialDatabase. La referencia terminó sin
tablas/secuencias y no hay recibos de ninguno de los seis SHA auténticos en el lab.

Resultados finales:

- Backend completo: **1197 passed, 3 skipped**. Warnings existentes de dependencias
  y vectores deliberadamente inválidos. Las omisiones son opt-in; la prueba de
  escala omitida en ese conjunto se ejecutó aparte y pasó.
- Escala aparte: **60000 items, 600000 hechos**, todos persistidos, página de 25
  items con sus 250 hechos íntegros. Precio máximo int64 exacto probado en otro
  fixture, junto con 2**31, 2**53+1, cero y rechazos fuera del rango.
- Frontend: **155 passed**, incluyendo App React montado haciendo HTTP real a la
  API conectada al lab con el fixture de 600000 hechos. Sin datos auténticos ni
  llamadas a proveedores. Build de TypeScript/Vite y comprobación OpenAPI --check aprobados al cierre.
- Repeticiones y serializaciones equivalentes reutilizan estados, mantienen
  recibos independientes y no multiplican hechos. Estados distintos del mismo
  bucket siguen separados, sin convertirse en días nuevos.
- Fallos después de COPY/sellado y después del recibo revierten hechos, headers,
  vínculos y recibos; el intento failed puede permanecer auditado. Retry recupera
  de forma idempotente. Secuencias PostgreSQL pueden consumir IDs al abortar.

No se modificó la tarea Windows, la configuración activa del watcher o archivos
del juego. La consulta del latido reintenta ahora la carrera normal entre lstat
y sustitución atómica, manteniendo estricta la lectura de evidencia inmutable.

## Primera importación auténtica: procedimiento pendiente

Todos los comandos parten de la raíz. Los valores siguientes son variables
privadas revisadas por el operador, no defaults ni ejemplos de identidad real.

```powershell
.\scripts\watcher_status.ps1
$archive = (Get-Content "$env:LOCALAPPDATA\WoWForeverCompanion\capture-config.json" -Raw | ConvertFrom-Json).archive
# Elegir $sha completo desde metadata.json; no tomar automáticamente el más reciente.
.\backend\.venv\Scripts\python.exe -B backend/scripts/capture_context.py draft `
  --archive $archive --capture-id $sha --source-version 357
# Completar el borrador privado con claims y referencias efectivas.
.\backend\.venv\Scripts\python.exe -B backend/scripts/capture_context.py check --context-file $contextFile
.\backend\.venv\Scripts\python.exe -B backend/scripts/ingest_local_capture.py preflight `
  --archive $archive --capture-id $sha --context-file $contextFile
```

Después: revisar informe, dataset/fase de todo el original, hash y contexto;
preparar **otro laboratorio nuevo** con 001–007, referencia explícita diferente,
identidad física verificada y backup. Solicitar autorización específica para ese
SHA, contexto y destino. Sólo después de recibirla, el comando preparado es:

```powershell
# No ejecutar antes de autorización específica posterior.
.\backend\.venv\Scripts\python.exe -B backend/scripts/import_auctionator.py --trial --check-target `
  --database-url-env AUTHENTIC_TRIAL_DSN --expected-database $trialName
.\backend\.venv\Scripts\python.exe -B backend/scripts/ingest_local_capture.py ingest `
  --archive $archive --capture-id $sha --context-file $contextFile `
  --database-url-env AUTHENTIC_TRIAL_DSN --expected-database $trialName --authorize-capture $sha
```

DATABASE_URL debe identificar la referencia protegida acordada; no reemplazarla
por desarrollo para ensayar. Comparar estado SQL/recibos/sha/precios exactos tras
importar y seleccionar explícitamente el dataset/economía/estado en v2. La hora de
recepción SQL no fecha scans. No se ejecutó este bloque con originales.

## Repetir pruebas con otro laboratorio nuevo

Preparar un clúster temporal explícito y configurar sólo en la consola de ensayo
DATABASE_URL (referencia nueva), TEST_DATABASE_URL (regresión nueva),
TRIAL_INTEGRATION_DATABASE_URL/TRIAL_INTEGRATION_DATABASE_NAME y
PHASE7_DATABASE_URL/PHASE7_REFERENCE_URL. Aplicar 001–007 únicamente a los destinos
nuevos comprobados vacíos; nunca ejecutar migrate.py con el default del proyecto.
El guard privado empleado en esta revisión queda con sus artefactos del lab.

```powershell
Push-Location backend
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
$env:PHASE7_LARGE_FIXTURE = '1'
.\.venv\Scripts\python.exe -B -m pytest tests/test_phase7_357.py::test_full_scale_357_fixture_parser_and_sql -q -p no:cacheprovider
Pop-Location
Push-Location frontend
npm test
npm run build
..\backend\.venv\Scripts\python.exe -B scripts/generate-api-contracts.py --check
Pop-Location
git diff --check
```

El ensayo HTTP React opt-in usa PHASE7_API_BASE apuntando exclusivamente a una
API loopback del laboratorio. No modificar `.env` para apuntar el dashboard
habitual a un destino distinto sin revisión. Los secretos/logs/borradores y datos
están fuera de Git; no conservar DSNs en comandos compartidos.

## Flujo habitual futuro, no activado

El watcher seguirá archivando sin SQL. Un futuro proceso separado descubrirá
SHA publicados y mantendrá un journal privado por SHA/contexto/identidad del target:
pending → blocked/approved → importing → completed/failed. Sólo una aprobación
explícita de ese conjunto permitirá importar. Preflight revisará el original y
su contexto otra vez; TrialDatabase revalidará las conexiones antes de escribir.

Los estados se deduplicarán por el hash canónico v2 existente; cada intento y
su recepción quedarán trazables. Ante deadlock, usar los retries transaccionales
existentes; ante resultado de commit incierto, reconsultar recibos y reintentar
sin multiplicar hechos. Un fallo no borra originales ni inventa un éxito. Deben
acordarse antes alcance de aprobación, credenciales/destino, límites y retención
del journal. No se implementó ni habilitó un worker desatendido o tarea adicional.

## Rollback y recuperación

Conservar backup de datos y versión de aplicación antes de autorizar una migración
sobre un destino persistente. El DDL es transaccional y su rollback se comprobó.
Para revertir la aplicación, restaurar backend/frontend como par; 007 mantiene
compatibilidad con los modelos anteriores de 32 bits. No hacer downcast a INTEGER
cuando haya valores grandes: restaurar el backup 006 en otro destino verificado,
con autorización, preservando el laboratorio 007 y su evidencia para recuperar.
Nunca editar/borrar exports sellados, recibos ni archivos históricos para deshacer
un ensayo. Copiar completos captures/pending/contextos/manifiestos a otro volumen
para respaldar el archivo local; parar sólo durante ese backup acordado, no como
parte de la ingestión. La tarea de captura existente queda independiente.

## Bloqueos y siguiente decisión

**PARTIALLY READY**: los bloqueos de formato, rango numérico y escala tienen un
ensayo técnico satisfactorio. Faltan las attestaciones económicas/de fase y una
autorización posterior específica. El siguiente paso es completar y revisar el
borrador privado del SHA elegido, ejecutar preflight hasta que pase y presentar
ese resultado junto con el laboratorio propuesto antes de pedir su importación.

## Archivos de esta revisión

Cambios comparados contra la referencia privada inicial, incluidos los nuevos;
los cambios de captura que ya existían no se atribuyen nuevamente a Fase 7.

- `backend/app/ingestion/auctionator357.py`
- `backend/app/local_capture/operations.py`
- `backend/migrations/007_auctionator_357_bigint.sql`
- `backend/scripts/capture_context.py`
- `backend/tests/test_capture_operations.py`
- `backend/tests/test_phase7_357.py`
- `docs/PHASE_7_REAL_MARKET_INTEGRATION.md`
- `README.md`
- `backend/app/api/evidence.py`
- `backend/app/ingestion/adapters/auctionator.py`
- `backend/app/ingestion/capture_provenance.py`
- `backend/app/ingestion/local_lineage.py`
- `backend/app/ingestion/local_readers.py`
- `backend/app/ingestion/native_exports.py`
- `backend/app/ingestion/partial_service.py`
- `backend/app/local_capture/decoder.py`
- `backend/app/local_capture/preflight.py`
- `backend/scripts/ingest_local_capture.py`
- `backend/tests/test_evidence_api.py`
- `backend/tests/test_evidence_api_integration.py`
- `backend/tests/test_trial_database_integration.py`
- `docs/ARCHITECTURE.md`
- `docs/ROADMAP.md`
- `frontend/scripts/generate-api-contracts.py`
- `frontend/src/api/contracts.ts`
- `frontend/src/api/evidence.ts`
- `frontend/src/api/generated.ts`
- `frontend/src/api/response-schemas.json`
- `frontend/src/features/evidence/EvidenceDashboard.tsx`
- `frontend/src/features/evidence/EvidenceItemsTable.tsx`
- `frontend/src/features/evidence/items.ts`
- `frontend/tests/evidence.test.mjs`

Comprobación final: seis originales y sus metadatos intactos; watcher con el
mismo PID y run_id, activo y sin errores; 001–006 y motores intactos por hash;
`git diff --check` aprobado, index sin staging y HEAD sin cambios.
