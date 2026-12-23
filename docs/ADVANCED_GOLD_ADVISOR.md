# Gold Advisor avanzado y fuentes híbridas

Implementación del 23/12/2026 sobre `feat/advanced-gold-advisor`. Amplía el MVP
manual sin cambiar los contratos de ingestión protegida de Auctionator.

## Mercado y uso

US / PvP / Horde / house **113**, ruleset de ruta **1**, namespace
`dynamic-forever-us`. La selección fue solicitada explícitamente por el usuario:
comparó cuatro materiales dentro del juego y reportó diferencias inferiores al
2%, con alta confianza operativa. Se conservan fecha, declaración y límites en
el perfil y un registro separado. No se aportaron los cuatro precios individuales
del juego. Los índices de la API incluyen casas bajo más de un ruleset: la ruta
por sí sola no demuestra la partición económica ni la identidad histórica de un Lua.

Abrir <http://127.0.0.1:5174/#advisor> después de `scripts\Advisor.ps1 Start`.
La instancia dedicada usa PostgreSQL `gold_advisor_local`, API 8765 y UI 5174.
Se aplican explícitamente las migraciones **009 y 010** después de las anteriores;
el lanzador verifica la última migración y no migra otras bases automáticamente.
El clúster, respaldos, DSNs y logs privados quedan en `.local/`, fuera de Git.

En **Profesiones**, cargar niveles y recetas conocidas, confirmar vigencia en el
juego y declarar materiales con ID completo de variante. El usuario eligió
aportar estos datos desde esa pantalla: no se presuponen niveles ni recetas.
Configurar beneficio mínimo, ROI, descuento de salida, capital máximo por
operación y prioridad del plan. Para servicios se configura cobro, materiales del
cliente y pedidos confirmados. No se asigna capital a servicios sin cliente.

La pantalla muestra un plan financiable separado del ranking de alternativas,
lista agregada de compras, cantidades, costes por tramo, límites de compra,
acciones a realizar, salidas alternativas, beneficio condicionado, fuentes y
abstenciones. Reservar sólo crea un registro interno; comprar, fabricar,
desencantar, encantar y vender siguen siendo acciones manuales en el juego.

## Fuentes y conciliación

| Fuente | Identidad y tiempo | Uso permitido | Retención |
| --- | --- | --- | --- |
| Blizzard Forever | Mercado seleccionado, ítem y todos los campos no vacíos de variante; `Last-Modified` de cada feed | Órdenes reales, cantidades, curva de adquisición y precio de publicación | Libros 14 días por defecto; cabeceras/digests y operaciones conservados; no purgar libros de operaciones abiertas |
| Auctionator existente | Export launch v2 sellado, recibo SHA-256, economía y variante vinculadas mediante revisión explícita, fecha efectiva por ítem | Contraste y fallback de precio; un mínimo no habilita profundidad ni ventas | Originales, archivo, exports y recibos conservan sus políticas actuales; la limpieza de Blizzard no los toca |
| Ventas propias | Mercado, ítem, fecha efectiva, unidades declaradas por el jugador | Estimación limitada de rotación | Contrato manual existente; no se transforma disponibilidad en ventas |

El watcher, parser y archivador existentes siguen preservando Lua auténticos y
recibos. El puente del Advisor sólo lee evidencia ya importada mediante el
procedimiento protegido; no lee ni importa archivos Lua al actualizar Blizzard.
La tabla de bindings contiene referencias revisadas, no una autorización de
importación. No tiene ruta pública de escritura. Seleccionar 113 no concede
autorización a una captura ni resuelve aliases de variante.

**Limitación actual:** el esquema 1 del archivador declara
`native_scan_timestamp=null`. `m` es un último mínimo sin fecha efectiva; `l/h`
son extremos diarios. Ni recepción, ni mtime, ni `/reload`, ni nuevo hash prueban
un scan reciente. Por ello esas capturas actuales no son fallback fresco. El
puente conserva el dato como no elegible si existe un binding, y exige evidencia
explícita de scan por ítem en metadatos revisados antes de admitir un precio
fechado. El código contempla esa evidencia versionada; el archivador actual no
la produce. No se han creado bindings ficticios ni importado capturas auténticas.

La conciliación exige mercado e ítem/variante exactos, precio positivo,
procedencia y autorización válidas, semántica de mínimo unitario de scan/snapshot
y tiempo efectivo con zona. TTL: Blizzard **2 horas**; Auctionator **30 minutos**.
No se usa la hora de adquisición para renovar la edad. Entre observaciones
elegibles se elige la más reciente; Blizzard gana un empate. Si ambas difieren
más de **2500 bps (25%)** respecto del menor precio, se bloquea la valoración
automática. Con al menos siete snapshots históricos independientes, una variación
mayor a **4×** respecto de su mediana también bloquea la valoración y conserva
la evidencia para revisión. Estos umbrales son reglas conservadoras, no una
prueba estadística de manipulación.

Cada contraste conserva precio, fuente, fecha efectiva, recepción, edad,
elegibilidad y referencia de cada observación, además de diferencia y motivos de
exclusión. Cada recomendación declara fuentes de compra y valoración. Si sólo
hay Auctionator válido se pueden evaluar operaciones con inventario propio o
materiales del cliente: **ninguna compra por cantidad** se financia con una
profundidad inventada. Si Blizzard falla se conserva su último snapshot con su
fecha original; al vencer deja de habilitar compras. Sin otra fuente elegible el
motor se abstiene.

## Actualizaciones oficiales

OAuth Client Credentials, token sólo en memoria y credenciales `SecretStr` desde
`backend/.env` ignorado por Git. Se consultan exclusivamente los feeds de lectura
de house 113 (subastas y commodities) por HTTPS. No se registran cuerpos OAuth,
headers de autorización ni errores de transporte sin filtrar. Respuestas
incompletas, duplicados entre feeds, identidad incorrecta, fecha futura, feeds
separados más de cinco minutos y formato inválido fallan de manera atómica.
Un HTTP 429 impone una pausa; el caché de proceso limita descargas manuales.

El lanzador dedicado habilita `BLIZZARD_PERIODIC_ENABLED=true`: descarga al
iniciar la API y cada `BLIZZARD_REFRESH_SECONDS=1800` (mínimo 300). Una pantalla
también permite actualización manual. No se instala otra tarea Windows ni se
altera el autoarranque del watcher. CI y pruebas mantienen el worker desactivado.
`BLIZZARD_BOOK_RETENTION_DAYS=14` admite 7–30 días. La limpieza se ejecuta tras
una actualización válida y borra sólo libros oficiales vencidos; conserva las
cabeceras y los libros ligados a operaciones abiertas.

## Cálculos y asignación

Todo dinero se calcula como enteros o fracciones exactas de cobre. Las fracciones
se conservan en API y tooltip; la presentación aproximada indica `≈`. Las
commodities admiten unidades parciales; las subastas ordinarias exigen pagar
el stack completo. Los excedentes pagados no se acreditan como ingreso.

- Compra: recorrer niveles por precio unitario creciente hasta cubrir la cantidad;
  coste = suma de unidades adquiridas × precio real del nivel. Media = coste /
  unidades realmente compradas. Falta de profundidad impide calcular esa compra.
- Coste económico `C = compras + reposición de materiales propios + costes fijos`.
  Capital reservado = compras + costes fijos; los materiales propios también se
  consumen del inventario compartido. El depósito presupuestado es conservador;
  se registra después su coste real, sin contar dos veces las comisiones.
- Salida AH: `floor(floor(precio × cantidad × (1 − descuento)) × (1 − comisión))`.
  Es una cotización de publicación condicionada, no una orden compradora.
- Beneficio `P = ingreso neto de salida − C`; ROI en bps `floor(P × 10000 / C)`.
  Se compara venta de materiales, producto, vendedor configurado, servicio y EV
  de desencantamiento elegible. La mejora contra vender materiales resta también
  los costes fijos de transformación.
- Coste máximo de materiales =
  `min(ingreso − beneficio_mínimo, floor(ingreso × 10000 / (10000 + ROI_mínimo))) − costes_fijos`.
  El techo por material mantiene los otros costes constantes: **no** son
  presupuestos independientes que puedan gastarse simultáneamente. Un cambio de
  precios exige recalcular. La reserva exige el gasto del plan vigente.
- Liquidez: tres días distintos de ventas propias en catorce días permiten una
  estimación conservadora de unidades para dos días. Sin esa evidencia, máximo
  un lote por producto entre plan y operaciones abiertas. Poca disponibilidad
  publicada se señala por separado; nunca se interpreta como demanda.
- Infravaloración: al menos siete fechas efectivas independientes, intervalo de
  tres días, precio ≤85% de mediana y desviación >2.5 MAD, excluyendo cambios
  mayores a 4×. Sin rotación propia queda como vigilancia, sin compra asignada.

El plan usa una **heurística marginal**, no promete óptimo global. Tras cada
lote recalcula caja disponible, inventario, profundidad compartida, cooldown,
pedidos y capacidad de salida. Respeta reserva de oro y operaciones abiertas;
no reinvierte beneficios previstos. Prioridad configurable: beneficio, ROI o
capital inicial. Las alternativas del ranking se evalúan por separado y no se
presentan como cartera simultánea.

## Desencantamiento y evidencia insuficiente

El motor admite distribuciones conjuntas exactas, completas y revisadas por
ítem/build/contexto (incluidos buffs como Salvager), fecha y fuente. Una variante
debe estar cubierta explícitamente por la revisión; no hereda la distribución
del ítem base. No supone
uniformidad dentro de un rango ni traslada automáticamente tablas de Classic.
Las probabilidades deben sumar uno, con resultados y nivel de Enchanting
requerido. EV = suma de probabilidad × valor neto de cada resultado conjunto.

El registro productivo está vacío deliberadamente: no se encontró una tabla
completa suficientemente verificada de Forever para habilitar compras de verdes
o shuffle real. [ForeverDB](https://foreverdb.net/disenchanting) distingue datos
observados y datos de Classic; su [repositorio de datos](https://github.com/foreverfraddons/forever-db)
documenta fuentes combinadas. Esa información no prueba una distribución de
Forever para el build y buffs del personaje. El motor y las pruebas están listos;
la aplicación se abstiene hasta incorporar una tabla revisada. Declarar un build
en el perfil no convierte una tabla en verificada.

## Registro de operaciones

Reserva serializada con bloqueo del perfil, revisión y snapshot vigente,
identificadores idempotentes y eventos anexados. Sólo se reservan acciones de la
selección financiable recalculada. Una segunda reserva concurrente no puede
reutilizar el mismo capital, inventario o profundidad.

Estados: reservada → ejecutada/liquidada/cancelada; ejecutada → liquidada.
Una compra ejecutada no se cancela para liberar capital: se liquida con el
resultado real, aunque sea pérdida. El coste real ejecutado permanece
comprometido hasta liquidar. Se bloquean cambios manuales de oro e inventario
mientras haya operaciones abiertas.

Liquidación: flujo de caja = ingresos brutos − comisiones/gastos adicionales −
dinero desembolsado. Beneficio económico = flujo de caja − coste contable real
de los materiales propios (obligatorio si se consumió stock). El saldo cambia
por flujo de caja y el stock propio se descuenta una sola vez; se conserva la
diferencia entre beneficio estimado y realizado. Los resultados de
desencantamiento pueden registrarse como evidencia, sin inventar stock ni ventas.

## API y comprobación

Rutas nuevas bajo `/advisor`: `market/select`, `market/refresh`, `advanced-plan`,
`depth`, `hybrid-status`, `operations`, `operations/reserve` y
`operations/{id}/result`. Los contratos TypeScript y JSON Schema se generan
desde OpenAPI. Las migraciones añaden tablas de selección, snapshots/libros,
operaciones/eventos y bindings de lectura; no alteran los contratos de captura.

Las pruebas cubren normalización de variantes, profundidad y stacks, umbrales
de ROI, capital compartido, liquidación concurrente/idempotente, coste propio,
probabilidades conjuntas, fuentes discordantes/obsoletas/no autorizadas,
mtime sin scan, fallback sin compras, anomalías, retención independiente y
pantallas React con contratos reales. Los datos de esas pruebas son sintéticos
y nunca se cargan en la instancia de uso.
