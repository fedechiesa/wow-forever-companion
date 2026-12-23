# Gold Advisor — Personalized Market Intelligence

Actualización: [motor avanzado y fuentes híbridas](ADVANCED_GOLD_ADVISOR.md).
US/PvP/Horde/113 ya está seleccionado explícitamente; el lanzador dedicado habilita
actualizaciones oficiales periódicas. El estado del MVP descrito debajo es histórico.

Etapa iniciada el 23/12/2026 desde `main` limpio, HEAD `d8e9db1`.
MVP funcional de entrada manual propia, PostgreSQL, API y React. No contiene
precios precargados ni recetas supuestamente compatibles con Forever.
El acceso automático a precios auténticos sigue pendiente; no se afirma que una
actualización de pantalla descargue un mercado externo.

## Abrir la instancia preparada en esta computadora

Desde la raíz:

```powershell
.\scripts\Advisor.ps1 Start
.\scripts\Advisor.ps1 Status
```

Abrir <http://127.0.0.1:5174>. Backend dedicado en 8765; PostgreSQL portátil
en loopback y una base nueva `gold_advisor_local`. Sin servicios Windows ni
autoarranque nuevo. Configuración, contraseñas y logs quedan en
`.local/gold-advisor-lab/`, ignorado por Git. El lanzador vuelve a iniciar ese
clúster si está detenido; no instala herramientas ni aplica migraciones.
No detiene procesos que estén ocupando los puertos.

La base de uso local empieza sin precios, recetas, sesiones ni fixtures. El
perfil inicial se guardó por la interfaz con los datos proporcionados: Mage,
Orc, 60, Horde, Arcane/Fire y Frost, 400g, montura 60%, Tailoring y Enchanting.
La región US permanece declarada y la identidad sin confirmar. Los niveles de
profesión, recetas y objetivo monetario quedan vacíos. Reserva 100g, máximo por
operación 50g, 2 raids y 60 minutos son supuestos iniciales editables.

Esta instancia usa archivos privados locales que no viajan con la rama. En otra
computadora usar el desarrollo estándar de README: preparar una base propia,
configurar DATABASE_URL, aplicar migraciones 001–008, iniciar FastAPI y Vite.
Respaldo: conservar el clúster completo detenido o usar pg_dump de la base propia;
no publicar environment.json. El producto sigue siendo local y de un usuario,
sin autenticación para exposición pública.

## Primer uso con datos propios

1. En **Mi personaje**, ajustar los supuestos, niveles de profesión y objetivo.
   Para usar precios manuales, comprobar en el juego región, ruleset y casa.
   Registrar un identificador estable propio (por ejemplo `my-us-pvp-horde`) y
   una referencia de esa comprobación. Marcar la declaración y guardar. Ese ID
   es un alias personal; no pretende ser un ID oficial de Blizzard.
2. En **Gold Advisor**, ingresar ID/variante completa, nombre, precio **por
   unidad**, cantidad, hora real y referencia de cada observación propia.
   Se distinguen publicaciones AH, ventas propias completadas (precio bruto)
   y valor unitario de vendedor. No usar la cantidad publicada como ventas.
3. En **Profesiones**, registrar recetas comprobadas en el parche del juego:
   producto, rendimiento por lote, materiales, profesión, nivel, receta conocida
   y cooldown. Mooncloth, bolsas y equipamiento pueden registrarse aquí, sin
   heredar cantidades de Classic. Para materiales o inventario, una línea es
   `ID cantidad`; los IDs conservan sus variantes.
4. En **Consumibles**, registrar cantidades por raid y, si se conoce, una receta
   confirmada con tarifa por lote para comparar la contratación de un crafter.
   Repetir un ID actualiza ese consumible.
5. En **Farming**, registrar sesiones reales: ruta estable, parche/build,
   duración, dinero saqueado, dinero ya obtenido del vendedor, gastos y loot
   **todavía sin vender**. Tres sesiones de la misma ruta/parche y contexto de
   personaje permiten una estimación. El catálogo inicial ofrece categorías
   propias AoE/Frost, humanoides/tela y recorrido personalizado; no inventa
   ubicaciones, drop rates ni tablas de loot verificadas.
6. Usar **Actualizar datos y plan** para releer PostgreSQL y recalcular. Para
   actualizar precios, agregar nuevas observaciones; el botón no hace scraping.
   Cada alternativa muestra cálculo, fuente, referencia, hora, riesgo y confianza.

No es necesario confirmar una identidad técnica de Auctionator para registrar
la propia declaración manual. Tampoco sirve esa declaración para autorizar una
importación de Auctionator. Son circuitos y evidencias distintos.

## Cálculos y límites del MVP

| Módulo | Comportamiento disponible |
| --- | --- |
| Crafting | Un lote por evaluación, recetas conocidas/confirmadas, nivel y cooldown; materiales, comisión, tarifa y depósito presupuestado; neto, capital y ROI. |
| Flipping | Candidatos de una unidad con al menos tres días UTC distintos de ventas propias durante 14 días, mediana conservadora, descuento del 10%, comisión y capital. Confianza baja; no son órdenes de compra. |
| Desencantamiento | Abstención explícita. No se verificaron tablas de probabilidades de Forever; no se aplica una tabla de Classic. |
| Farming | Compatibilidad de nivel/clase/spec/montura/tiempo; media ponderada por duración de al menos tres sesiones comparables de 30 días. Dinero, vendedor y loot potencial separados. |
| Consumibles | Coste por raid y semana; lotes enteros y servicio de crafter; reserva recomendada = máximo de reserva manual y presupuesto semanal completo. Sin horarios óptimos no demostrados. |
| Venta | Valor de vendedor observado para stock no reservado por recetas conocidas/consumibles; sin afirmar que sea la mejor salida posible. |

Copper de entrada es un string decimal entero 0..2**63-1, nunca float. Python usa
enteros y React BigInt; los totales y ROI también viajan como strings, incluso
cuando un total supera int64. Comisión = techo(importe × bps / 10000), conservadora
al copper; ROI en bps se trunca hacia abajo. No hay redondeos monetarios flotantes.

Los materiales propios reducen el efectivo necesario, pero conservan su coste
de reposición para evaluar el beneficio. Un depósito cero es una configuración,
no una estimación de republicaciones gratuitas. El presupuesto de depósitos se
descuenta conservadoramente como pérdida por operación. No se modelan todas las
modalidades de encantamientos; sólo productos/servicios configurados y valorados.

Precios AH: hasta 2 horas, cantidad suficiente para los materiales faltantes.
Vendedor: hasta 7 días. Historial: hasta 14 días. Se usa observed_at, nunca
received_at, para edad y orden. Una separación de 4× frente a una mediana de
al menos tres días anteriores bloquea el precio; en flips se compara también
con ventas propias. Esto reduce anomalías simples, no prueba ausencia de
manipulación. IDs/variantes y mercados diferentes no se mezclan.

Las recomendaciones son **alternativas independientes**, no una cartera cuya
suma esté financiada. Se evalúa cada una contra el oro, reserva y máximo por
operación. Tampoco se suman ganancias estimadas para pronosticar una fecha de
montura. El progreso muestra capital que falta al objetivo configurado.

Confianza baja para observaciones manuales/listings y media sólo para farming
con sesiones comparables. No se ofrece confianza alta ni liquidez inferida por
cantidad publicada. Si falta un precio o la reserva semanal está incompleta,
se explica la limitación; no se inventa el dato.

## Fuentes investigadas el 23/12/2026

| Fuente | Hallazgo y decisión |
| --- | --- |
| [wowfah mercado](https://wowfah.com/us/pvp/horde) y [profesiones](https://wowfah.com/us/pvp/horde/professions) | Publican precios, cantidades y estimaciones; declaran actualización aproximada por hora. Las recetas no consideran todas las restricciones del personaje. Sólo referencia externa. |
| [wowfah términos](https://wowfah.com/terms) y [metodología](https://wowfah.com/about) | Permiten lectura y citas enlazadas; prohíben recopilar precios en bloque por scripts u otros medios. Las desapariciones no son ventas confirmadas y el mapping de ruleset tiene su propia evidencia. No se implementó colector. |
| [Azerite Forever](https://azerite.exchange/forever), [términos](https://azerite.exchange/terms) y [metodología](https://azerite.exchange/about) | Los términos documentan API pública `/api/v1` con clave de cuenta y la misma cuota/tier. Prohíben automatización de páginas/API interna y redistribución como producto propio. No se verificaron rutas/contrato de Forever ni hubo credenciales. La página Forever no fue accesible directamente por el lector; el índice de búsqueda la describe. La metodología general no se traslada automáticamente a Forever. |
| [Blizzard Developer](https://develop.battle.net/documentation) | No se obtuvo una referencia oficial verificable de AH Forever ni acceso de aplicación registrado. No se implementan rutas inferidas o descubiertas por probing. No se concluye que el servicio no exista. |
| Auctionator existente | Conserva fuentes, contexto y guardas de Fase 7. No aporta por sí solo precios actuales fechados, profundidad viva ni ventas confirmadas. No se importó ningún original auténtico. |
| Observación propia | Adaptación disponible sin red: contrato estricto, referencia, hora de observación, recepción independiente, identidad declarada y registros idempotentes. No se verifica independientemente lo que declara el jugador. |

Para incorporar una API autorizada se necesita su contrato real, clave local
en backend, condiciones de uso y correspondencia exacta región/ruleset/casa.
El adaptador deberá preservar source/as-of/received/expiry, IDs de variantes,
precio unitario frente a precio por stack, semántica de cantidad y origen de
cualquier estimación de ventas. Caché por identidad de mercado y snapshot;
respeto de Retry-After/cuotas, timeouts y rechazo de respuestas incompletas.
Nunca convertir una respuesta fallida en precios cero o renovar el as-of por
haber servido una caché. No se creó un adaptador de red con endpoints supuestos.

## Addon de perfil: viabilidad y siguiente validación

SavedVariables ya es un mecanismo utilizable por el proyecto con Auctionator.
Se revisaron en lectura 345 archivos Lua de la instalación actual: referencias
a GetMoney (19 archivos), C_Container (6), C_TradeSkillUI (10) y GetTradeSkillInfo
(1). Esto demuestra uso en el addon instalado, no garantiza que todo el perfil
pueda leerse con esas APIs ni constituye autorización oficial independiente.

Es viable plantear un addon propio opt-in que exporte exclusivamente campos
visibles y permitidos del jugador a **sus propias** SavedVariables, con versión
de esquema/build/hora de exportación y cobertura de campos. Hay que verificar
contra el cliente actual las APIs de identidad/nivel, inventario/banco,
profesiones, recetas y cooldowns; banco o recetas no cargados deben quedar
desconocidos, no vacíos. No usar APIs protegidas, secretos de combate, memoria
del proceso, automatización de acciones o inferencias de región técnica.

No se instaló ni entregó un addon como si estuviera validado. Faltan pruebas en
el cliente de Forever y comprobar las condiciones aplicables al exportador.
El importador futuro debe leer sólo el archivo propio, con límites y parsing
de literales sin ejecutar Lua, mostrar un diff antes de reemplazar el perfil y
no marcar el mercado verificado a partir del portal del cliente.

## Arquitectura, persistencia y contratos

Se conserva FastAPI/Python, psycopg/PostgreSQL y React/TypeScript/Vite. Módulo
`backend/app/advisor`: contratos, motor puro y repositorio; router
`backend/app/api/advisor.py`. No usa LLM, no cambia los motores 3A/3B y no lee
capturas protegidas ni tablas de evidencia para producir precios actuales.

Migración **008** agrega perfil personal JSONB con revisión optimista y
observaciones/sesiones append-only por UUID, sin cambiar 001–007. Transacciones
atómicas, conflictos 409, cantidades estrictas, timestamps UTC y rechazo de
fechas futuras. Repetir UUID y contenido devuelve la evidencia existente;
cambiar su contenido produce conflicto. Lectura del plan en REPEATABLE READ.
Un cambio de economía excluye las observaciones/sesiones del mercado anterior.
Límites de lectura: 5000 observaciones y 1000 sesiones; exceso falla explícitamente
sin ranking sobre datos truncados. El historial visual muestra las primeras 100
observaciones y lo declara.

| API | Uso |
| --- | --- |
| GET /advisor/profile | Perfil o defaults sin persistir, revisión y updated_at. |
| POST /advisor/profile | Guardar perfil completo con expected_revision. |
| POST /advisor/observations | Observación manual propia; requiere perfil guardado, mercado declarado y revisión vigente. |
| POST /advisor/sessions | Sesión propia con contexto de personaje, ruta y parche. |
| GET /advisor/plan | Cálculos, alternativas, abstenciones, datos usados, sesiones y catálogo. |
| GET /advisor/sources | Disponibilidad y bloqueos explícitos de cada fuente. |

Los contratos de respuesta y escritura están generados desde OpenAPI; el cliente
valida respuestas en runtime. Requests con timeout y cancelación; errores no
conservan cálculos viejos como vigentes. La UI detecta revisiones distintas entre
perfil y plan. El historial y la evidencia anteriores siguen en sus secciones.

## Auditoría del watcher

Al comenzar: proceso activo, `degraded/invalid_content`, 25 capturas y 16 estados;
última válida el 05/12. La validación offline del original actual (7.078.281 bytes)
identificó 803.339 hechos y 1.163.675 observaciones: h sin l agrega un fallback
derivado, superando el millón de observaciones sin exceder el millón de hechos.

Se separaron los presupuestos: **2 millones de observaciones locales** y
**1 millón de hechos nativos**. Se conservan 16 MiB, 4 millones de nodos, profundidad,
validación estructural, SHA/linaje, rango de precio y límites de disponibilidad.
El importador 357 conserva un millón de observaciones; no se habilita la importación
de este original con la reparación del watcher. La validación offline auténtica
terminó completa sin persistencia SQL ni reinterpretación de fechas o identidad.
Se reinició limpiamente el watcher existente para cargar el código; su verificación
inicial de todo el archivo histórico puede tardar varios minutos. La tarea de
autoarranque existente no se modificó. Ver el resultado final de ejecución en
[GOLD_ADVISOR_VALIDATION.md](GOLD_ADVISOR_VALIDATION.md).

Los pendientes de Fase 7 se resuelven con evidencia, no con defaults: referencia de
región técnica/economía/casa/facción, fase de todo el contenido por SHA y autorización
de un SHA/contexto/destino concreto después del preflight. No se los puede resolver
con la etiqueta US del perfil ni con la fecha de adquisición del archivo.

## Pruebas y CI

Los fixtures existen sólo en tests y bases `_test` aisladas; no se exponen como
mercado real. La validación y resultados están en
[GOLD_ADVISOR_VALIDATION.md](GOLD_ADVISOR_VALIDATION.md).
CI usa PostgreSQL 16 efímero y cuatro bases separadas, contratos OpenAPI,
pytest, pruebas React/jsdom y build Vite. Los ensayos de escala y prelaunch
siguen siendo opt-in. No fusionar hasta revisar la rama y sus resultados.
