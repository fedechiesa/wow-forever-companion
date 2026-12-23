# Validación del Advisor avanzado — 23/12/2026

Rama `feat/advanced-gold-advisor`, base `1624702`. Base principal sin fusionar.
Implementación y límites: [motor y fuentes híbridas](ADVANCED_GOLD_ADVISOR.md).

## Instancia real

Se conservó un respaldo privado previo a 009. Se aplicaron 009 y 010 únicamente
a la base dedicada `gold_advisor_local`. No se importaron capturas auténticas,
no se modificó el watcher ni su autoarranque y no se insertaron fixtures en esta
base. `.env` y `.local/` siguen ignorados y sin seguimiento en Git.

El perfil quedó en revisión 2, US/PvP/Horde/113 seleccionado con evidencia y
limitaciones. Niveles y recetas siguen sin completar por decisión del usuario,
que los cargará desde Profesiones. Oro e inventario no se inventaron ni se
modificaron al añadir el mercado.

Reinicio verificado con `Advisor.ps1 Status`: API y frontend disponibles. Worker
oficial habilitado cada 1800 segundos; primera actualización válida a las
**19:18:41 UTC**. Snapshot recibido a las 19:18:39 UTC, fecha efectiva de ambos
feeds **19:15:58 UTC**, 41.983 objetos/variantes y 240.172 publicaciones.
La recepción no se usó para fechar las publicaciones.

Mooncloth, consulta real de 50 unidades: 180 disponibles, gasto 21.048.287 copper
(2104g 82s 87c), media exacta 21.048.287/50 copper por unidad, último tramo
422.097 copper (42g 20s 97c). Es una consulta de profundidad; supera el capital
del personaje y no constituye una recomendación. Los precios son evidencia de
ese snapshot, no precios vigentes garantizados.

Comprobación visual en navegador: mercado seleccionado, snapshot y worker
cargados, 5 contrastes de materiales, consulta por tramos y monedas exactas.
Los estados de abstención se muestran sin fabricar oportunidades. La instancia
tiene cero exports launch auténticos importados y cero bindings revisados: no
se presenta un contraste real de Auctionator ni un fallback activo inexistente.

## Pruebas

Frontend: **164 passed, 1 skipped**, incluyendo 10 pruebas del Advisor con React
montado. Prueban mercado seleccionado, estado híbrido, abstención, compras del
plan y payload exacto de reserva. TypeScript y Vite: build aprobado, 62 módulos.
Contratos OpenAPI regenerados y `--check` aprobado.

Backend local: regresión de **1.241 passed, 3 skipped**; otras 13 pruebas se
bloquearon inicialmente porque la base aislada de ensayos seguía en esquema
008. Tras aplicar 009/010 únicamente a esa base, **13 passed**. Comprobación final
del motor avanzado, integración y fuentes: **29 passed**, incluidos dos casos
adicionales de variantes y cambios de valoración. CI verifica el conjunto en un
servicio PostgreSQL limpio, sin reutilizar ese entorno. Los casos
nuevos cubren cálculo exacto, límites de compra, presupuesto/inventario/profundidad
compartidos, idempotencia y concurrencia PostgreSQL, liquidación única,
distribuciones conjuntas sintéticas, errores OAuth filtrados, pausa HTTP 429,
fuentes discordantes/obsoletas/no autorizadas, mtime sin scan, fallback sólo de
precio, anomalías históricas y retención de libros oficiales separada.

## Límites comprobados

- El perfil aún no contiene recetas/niveles: no hay ranking personal ejecutable.
- No hay distribuciones completas revisadas de desencantamiento de Forever
  instaladas: shuffle y verdes se abstienen en producción.
- Los mínimos nativos actuales carecen de fecha efectiva verificable; las
  pruebas de fallback usan fixtures identificados y no alteran esa limitación.
- El historial oficial recién empieza: no alcanza para señales estadísticas
  robustas. Disponibilidad y anuncios no demuestran rotación ni ventas.
- No se realizan compras ni acciones automáticas dentro del juego.
