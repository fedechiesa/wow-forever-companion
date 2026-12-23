# Gold Advisor — validación del 23/12/2026

MVP de entrada manual funcional, con limitaciones explícitas de acceso automático.
Rama `feat/gold-advisor`; base `d8e9db1`. No se fusionó a main.

## Evidencia local

| Verificación | Resultado |
| --- | --- |
| Suite backend completa | 1225 passed, 3 skipped, 280,75 s. |
| Revisión posterior del Advisor/contratos con PostgreSQL | 29 passed, incluyendo separación de ruta/parche, claves nativas completas y textos UTF-8 finales. |
| Advisor + integración + presupuestos del parser | 40 passed en ejecución enfocada posterior. |
| Frontend completo | 162 passed, 1 skipped; incluye 8 pruebas del Advisor con React montado. |
| TypeScript y Vite | Build de producción aprobado, 60 módulos. |
| OpenAPI | Generación y `--check` aprobados. |
| Git | `git diff --check` aprobado. |
| Navegador real | Pantalla principal, navegación a Mi personaje, guardado y recarga con persistencia en PostgreSQL. |

La suite completa se ejecutó antes de añadir el caso específico de mezcla de
rutas/parches; el subconjunto posterior incluye el motor y contratos finales.
Las omisiones conservan los ensayos opt-in de escala/prelaunch y HTTP histórico.
No se ejecutó de nuevo la escala de 600000 hechos: el cambio no modifica SQL ni
el motor de ingestión 357. Sí se ejecutaron las regresiones normales de 357.

Se cubren comisión conservadora, ROI, límites int64 y totales exactos,
materiales propios con coste de oportunidad, profundidad, capital/reserva,
profesión/receta/cooldown, datos antiguos y anomalías, mercados separados,
ventas propias frente a cantidad publicada, lotes de consumibles y tarifa,
sesiones realizadas frente a loot sin vender, UUID idempotente/conflictos,
fechas futuras, revisión optimista concurrente y contratos HTTP.

## Aislamiento

PostgreSQL 16.16 portátil de EDB, descargado por el enlace oficial de PostgreSQL;
SHA-256 contrastado con el checksum de EDB. Clúster nuevo, sólo 127.0.0.1,
puerto propio, sin servicio ni autoarranque. Cuatro bases separadas para
referencia, regresiones, trial y Fase 7; cada test del fixture habitual usa su
propio esquema. Una quinta base `gold_advisor_local` sirve a la aplicación.

La primera corrida detectó PGPORT incompatible con TrialDatabase y zona horaria
local distinta de UTC. Se eliminó el routing de libpq del proceso de ensayo y
se fijó UTC únicamente en las bases nuevas. La corrida completa posterior pasó.
No se relajó TrialDatabase ni se apuntó a bases preexistentes.

Comprobación directa de la base de uso local después de la prueba de navegador:

| Dato | Resultado |
| --- | ---: |
| Perfil | revisión 1 |
| Mercado confirmado | false |
| Observaciones de precios | 0 |
| Sesiones de farming | 0 |
| Exports de Auctionator | 0 |
| Recibos de capturas | 0 |
| Tablas públicas en la referencia protegida nueva | 0 |

No hay fixtures de recomendaciones en la aplicación personal. La pantalla se
abstiene hasta que el jugador confirme su mercado y registre evidencia propia.
Las pruebas monetarias usan fixtures explícitos sólo en tests y sus laboratorios.

## Captura auténtica y operación

Diagnóstico inicial de lectura: watcher activo pero degraded/invalid_content,
25 capturas y 16 estados económicos, última válida del 05/12. La validación
offline completa del archivo actual contó 7.078.281 bytes, 803.339 hechos y
1.163.675 observaciones derivadas. No se importó a PostgreSQL.

La reparación conserva un millón de hechos y cuatro millones de nodos; separa
el presupuesto de observaciones derivadas a dos millones. Se probó el fallback
h sin l y la independencia de los límites del importador. El watcher existente
se reinició limpiamente, sin cambiar su tarea ni activar SQL. Su arranque releyó
las 25 capturas con validación completa y después publicó el original actual.
Resultado final: **watching, running=true, last_error=null, 26 capturas y 17 estados**.
La nueva captura contiene 59.943 ítems/variantes y 803.339 hechos. Adquisición
23/12/2026 17:17:54 UTC; validación/publicación confirmada 17:19:04 UTC. Esas horas
describen adquisición y operación del archivador, no timestamps de scans.
El arranque frío tarda unos 17 minutos al reconstruir la caché de este archivo
histórico; el latido permanece activo. No se eludió esa validación para acelerarlo.

El Advisor está disponible en <http://127.0.0.1:5174>, API en 8765. El lanzador
`scripts/Advisor.ps1 Start|Status` comprobó estado e idempotencia con la instancia
activa. Se reinició sólo esta API/frontend al cambiar contratos; no se tocaron
los servicios anteriores.

## Limitaciones y siguiente paso

- Actualización de mercado: observaciones propias manuales; sin colector web.
- Azerite: falta clave/contrato Forever; Blizzard: falta referencia verificable
  y acceso; wowfah: referencia enlazada conforme a sus términos.
- Auctionator: contexto económico/fase, autorización por SHA/destino y límite
  de proyección de ingestión pendientes; no se promueven extremos a precios vivos.
- Desencantamiento: no hay probabilidades verificadas de Forever.
- Farming: categorías de rutas propias, sin catálogo geográfico ni drop rates
  verificados; la estimación depende de sesiones comparables.
- Addon de perfil: viabilidad investigada; sin integración instalada o validada.
- Sin cartera de operaciones simultáneas, modelo de demanda ni fechas previstas
  de venta. Cada alternativa es independiente y condicionada.

CI está configurado para un servicio PostgreSQL 16 efímero con bases separadas,
pytest, contratos, pruebas frontend y build. Los cambios exclusivamente de
documentación no vuelven a ejecutar la suite.

**CI remota aprobada** para el commit de código `904dcba`:
[Companion CI · ejecución 3](https://github.com/fedechiesa/wow-forever-companion/actions/runs/51392501446).
Todos los pasos finalizaron correctamente: pytest/PostgreSQL, OpenAPI --check,
npm ci, pruebas React, build TypeScript/Vite y árbol sin cambios generados.

La primera CI Linux encontró drift de dependencias: FastAPI 0.168.4/Pydantic
2.14.4 admitían en OpenAPI representaciones que el contrato histórico rechaza.
Se fijaron FastAPI 0.142.2/Pydantic 2.13.5, las versiones verificadas localmente,
sin quitar comprobaciones de precisión. La prueba de borradores privados ahora
inyecta su directorio temporal en cualquier plataforma, en vez de asumir
LOCALAPPDATA en Linux. No cambia la selección de rutas en producción.
