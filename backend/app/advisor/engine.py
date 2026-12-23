"""Pure calculations in integer copper; listings never become confirmed sales."""
from datetime import datetime, timedelta, timezone
from statistics import median_low

from .models import (
    Abstention, AdvisorPlan, AdvisorProfile, AdvisorQuote, ConsumableCost, Evidence,
    FarmDefinition, ProfileView, Recommendation, SessionView,
)

FARMS = [
    FarmDefinition(id="open-world-aoe", name="Ruta AoE propia · Frost", min_level=60,
                   character_class="Mage", spec="Frost", min_mount=0, difficulty="Alta · PvP y control de pulls",
                   expected_loot="Tela, dinero y objetos según tus sesiones; sin drop rates precargados.",
                   patch_status="Ruta a verificar en tu parche de Forever; registrar lugar en las notas.", minutes=30),
    FarmDefinition(id="cloth-humanoids", name="Humanoides para tela · ruta propia", min_level=50,
                   character_class=None, spec=None, min_mount=60, difficulty="Media · competencia PvP",
                   expected_loot="Tela y valor de vendedor medidos por el jugador.",
                   patch_status="Sin tabla de loot verificada para Forever; estimación sólo con sesiones propias.", minutes=30),
    FarmDefinition(id="custom-route", name="Mi recorrido de farming", min_level=1,
                   character_class=None, spec=None, min_mount=0, difficulty="Definida por el jugador",
                   expected_loot="Registrar loot sin vender; dinero y ventas al vendedor por separado.",
                   patch_status="La ruta, lugar y parche deben constar en cada sesión.", minutes=15),
]


def character_context(p: AdvisorProfile) -> str:
    return "|".join([p.character_name, p.character_class.casefold(), str(p.level), p.farming_spec.casefold(),
                     str(p.mount_percent), p.faction,
                     ",".join(sorted(f"{x.name.casefold()}:{x.level}" for x in p.professions))])


def eligible_farm(farm, p):
    return (p.level >= farm.min_level and p.mount_percent >= farm.min_mount
            and (farm.character_class is None or farm.character_class.casefold() == p.character_class.casefold())
            and (farm.spec is None or farm.spec.casefold() in p.farming_spec.casefold())
            and p.farming_minutes >= farm.minutes)


def after_cut(amount: int, bps: int) -> int:
    # Conservative: charge a fractional copper of commission as one full copper.
    return amount - (amount * bps + 9999) // 10000


def evidence(q: AdvisorQuote):
    return Evidence(id=q.id, item_key=q.item_key, price_copper=q.unit_price_copper,
                    quantity=q.quantity, observed_at=q.observed_at, reference=q.reference, source=q.source)


def build_plan(view: ProfileView, quotes: list[AdvisorQuote], sessions: list[SessionView], *, now=None):
    now = now or datetime.now(timezone.utc)
    p = view.profile
    # Scope is enforced again here even when a repository adapter already filtered it.
    quotes = [q for q in quotes if q.market_key == p.market.key and q.observed_at <= now]
    quotes.sort(key=lambda q: (q.observed_at, q.id), reverse=True)
    blocked: list[Abstention] = []
    recs: list[Recommendation] = []
    costs: list[ConsumableCost] = []
    listings = {}
    vendors = {}
    history = {}
    sales = {}
    for q in quotes:
        age = now - q.observed_at
        if q.kind == "listing":
            if age <= timedelta(hours=2):
                listings.setdefault(q.item_key, q)
            if age <= timedelta(days=14):
                history.setdefault(q.item_key, []).append(q)
        if q.kind == "vendor" and age <= timedelta(days=7):
            vendors.setdefault(q.item_key, q)
        if q.kind == "own_sale" and age <= timedelta(days=14):
            sales.setdefault(q.item_key, []).append(q)

    def abstain(module, subject, reason):
        blocked.append(Abstention(module=module, subject=subject, reason=reason))

    def quote(key, quantity=1):
        q = listings.get(key)
        if not q or q.quantity < quantity:
            return None
        previous = [x for x in history.get(key, []) if x.observed_at < q.observed_at]
        # One observation per UTC day stops repeated manual entries inflating the baseline.
        days = {}
        for x in previous:
            days.setdefault(x.observed_at.date(), x)
        if len(days) >= 3:
            base = median_low([int(x.unit_price_copper) for x in days.values()])
            if int(q.unit_price_copper) > base * 4 or int(q.unit_price_copper) * 4 < base:
                return None
        return q

    def add(module, id, title, action, capital, net, calculation, inputs, risk, *, session_ids=None, confidence="low"):
        recs.append(Recommendation(id=id, module=module, title=title, action=action, confidence=confidence,
                                  risk=risk, capital_copper=str(capital), net_copper=str(net),
                                  roi_bps=str(net * 10000 // capital) if capital else None,
                                  calculation=calculation, evidence=list({q.id: evidence(q) for q in inputs}.values()),
                                  session_ids=session_ids or []))

    inventory = {x.item_key: x.quantity for x in p.inventory}
    recipes = {r.id: r for r in p.recipes}
    professions = {x.name.casefold(): x.level for x in p.professions}

    def material_cost(recipe, batches, use_inventory):
        economic = 0
        cash = 0
        inputs = []
        for mat in recipe.materials:
            needed = mat.quantity * batches
            missing = max(0, needed - inventory.get(mat.item_key, 0)) if use_inventory else needed
            q = quote(mat.item_key, max(1, missing))
            if q is None:
                return None
            price = int(q.unit_price_copper)
            economic += price * needed
            cash += price * missing
            inputs.append(q)
        return economic, cash, inputs

    # Calculate consumption first, so speculative opportunities protect a week's supplies.
    raid_total = 0
    for c in p.consumables:
        remaining = max(0, c.per_raid - inventory.get(c.item_key, 0))
        q = quote(c.item_key, max(1, remaining))
        buy = int(q.unit_price_copper) * c.per_raid if q else None
        r = recipes.get(c.recipe_id)
        craft = None
        if r and r.confirmed_in_game and r.output_item == c.item_key:
            batches = (c.per_raid + r.output_quantity - 1) // r.output_quantity
            mat = material_cost(r, batches, False)
            if mat:
                craft = mat[0] + int(r.service_fee_copper) * batches
        choices = [x for x in (buy, craft) if x is not None]
        chosen = "Sin precios actuales" if not choices else "Comprar" if buy is not None and (craft is None or buy <= craft) else "Materiales + crafter"
        costs.append(ConsumableCost(item_key=c.item_key, name=c.name, quantity=c.per_raid,
                                    buy_copper=str(buy) if buy is not None else None,
                                    craft_copper=str(craft) if craft is not None else None, chosen=chosen))
        if not choices:
            abstain("consumables", c.name, "Faltan precios actuales y cantidades suficientes para valorar una sesión.")
        else:
            raid_total += min(choices)
        if q and remaining and (craft is None or buy <= craft):
            cash = int(q.unit_price_copper) * remaining
            if cash <= min(int(p.operation_cap_copper), max(0, int(p.gold_copper) - int(p.reserve_copper))):
                add("consumables", f"consume:{c.item_key}", f"Preparar {c.name}", f"Comprar hasta {remaining} unidades para la próxima raid.",
                    cash, -cash, [f"{remaining} × {q.unit_price_copper} = {cash} copper de gasto; stock propio descontado.",
                                 "Sin patrón horario verificado: no se recomienda esperar a un día concreto."], [q],
                    "Gasto de raid, no beneficio. Confirmar el precio y las cantidades en el juego.")

    complete_cost = len(costs) == len(p.consumables) and bool(costs) and all(c.buy_copper is not None or c.craft_copper is not None for c in costs)
    weekly = raid_total * p.raids_per_week if complete_cost else None
    reserve = max(int(p.reserve_copper), weekly or 0)
    spendable = max(0, int(p.gold_copper) - reserve)
    cap = min(spendable, int(p.operation_cap_copper))

    if not p.market.attested:
        abstain("market", "Identidad económica", "Confirmar región, ruleset, casa y referencia propia en Mi personaje. Ningún precio se usa hasta entonces.")
        return AdvisorPlan(generated_at=now, profile_revision=view.revision, market_key=p.market.key, market_attested=False,
                           spendable_copper=str(max(0, int(p.gold_copper) - int(p.reserve_copper))),
                           recommended_reserve_copper=p.reserve_copper, raid_cost_copper=None, weekly_cost_copper=None,
                           goal_remaining_copper=str(max(0, int(p.goal_copper) - int(p.gold_copper))) if p.goal_copper else None,
                           recommendations=[], abstentions=blocked[-1:], consumables=[], quotes=quotes, sessions=sessions,
                           farms=[f for f in FARMS if eligible_farm(f, p)], limitations=limitations())

    ordered = sorted(p.recipes, key=lambda r: (r.profession.casefold() not in ("tailoring", "enchanting"), r.name))
    for r in ordered:
        if r.sale_mode == "service":
            continue  # Services are evaluated by the depth/budget planner.
        level = professions.get(r.profession.casefold())
        if not r.confirmed_in_game or not r.known or level is None or level < r.skill_required:
            abstain("crafting", r.name, "Confirmar receta en Forever, receta conocida y nivel suficiente de profesión.")
            continue
        if r.cooldown_hours and (r.ready_at is None or r.ready_at > now):
            abstain("crafting", r.name, "Cooldown desconocido o todavía activo; indicar cuándo está disponible.")
            continue
        out = quote(r.output_item)
        mat = material_cost(r, 1, True)
        if not out or not mat:
            abstain("crafting", r.name, "Faltan precios de hace menos de 2 h, profundidad de materiales o hay una anomalía de 4× frente al histórico.")
            continue
        full_cost, missing_cost, inputs = mat
        gross = int(out.unit_price_copper) * r.output_quantity
        proceeds = after_cut(gross, p.auction_cut_bps)
        deposit = int(p.deposit_budget_copper)
        fee = int(r.service_fee_copper)
        net = proceeds - full_cost - deposit - fee
        capital = missing_cost + deposit + fee
        if net <= 0 or capital > cap:
            abstain("crafting", r.name, "Sin margen neto positivo o excede el capital por operación después de proteger la reserva.")
            continue
        add("crafting", f"craft:{r.id}", r.name, f"Fabricar un lote de {r.output_quantity}; revisar la competencia antes de publicar.", capital, net,
            [f"Materiales a coste de reposición: {full_cost} copper; compra faltante: {missing_cost}.",
             f"Ingreso listado {gross} − comisión {gross-proceeds} − materiales {full_cost} − depósito presupuestado {deposit} − servicio {fee} = {net} copper.",
             f"Receta confirmada por el jugador: {r.reference}",
             "Los materiales propios tienen coste de oportunidad; un lote por evaluación."], inputs + [out],
            "Beneficio condicionado a vender al precio listado. Depósito perdido presupuestado; cero no cubre republicaciones. Liquidez desconocida.")

    for key, q in listings.items():
        current = quote(key)
        sale_days = {}
        for s in sales.get(key, []):
            sale_days.setdefault(s.observed_at.date(), s)
        if len(sale_days) < 3 or not current:
            continue
        baseline = median_low([int(s.unit_price_copper) for s in sale_days.values()])
        price = int(current.unit_price_copper)
        # Extreme gaps are excluded rather than treated as spectacular opportunities.
        if price * 4 < baseline or price >= baseline * 4:
            abstain("flipping", q.name, "Precio separado por 4× de las ventas propias: posible anomalía o cambio estructural.")
            continue
        resale = baseline * 90 // 100
        net = after_cut(resale, p.auction_cut_bps) - price - int(p.deposit_budget_copper)
        capital = price + int(p.deposit_budget_copper)
        if net > 0 and capital <= cap:
            add("flipping", f"flip:{key}", f"Revisar {q.name}", "Inspeccionar una unidad y comprobar variante y precio antes de comprar.", capital, net,
                [f"Mediana conservadora de {len(sale_days)} días con ventas propias: {baseline}; objetivo con descuento del 10%: {resale}.",
                 f"Neto {after_cut(resale, p.auction_cut_bps)} − compra {price} − depósito {p.deposit_budget_copper} = {net} copper."],
                [current] + list(sale_days.values()), "Riesgo alto: ventas propias pasadas no aseguran demanda actual; una unidad, salida no garantizada.")

    for key, amount in inventory.items():
        q = vendors.get(key)
        if q and amount and key not in {m.item_key for r in p.recipes if r.known for m in r.materials} and key not in {c.item_key for c in p.consumables}:
            net = amount * int(q.unit_price_copper)
            add("selling", f"vendor:{key}", f"Revisar venta al vendedor · {q.name}", f"Vender hasta {amount} unidades si no las necesitas.", 0, net,
                [f"{amount} × {q.unit_price_copper} = {net} copper inmediatos; comprobar valor en el vendedor."], [q],
                "Puede existir una salida mejor en subasta. Confirmar que no necesitas estos objetos.")

    valid_sessions = [s for s in sessions if s.character_context == character_context(p) and timedelta(0) <= now-s.ended_at <= timedelta(days=30)]
    eligible = [f for f in FARMS if eligible_farm(f, p)]
    for farm in eligible:
        groups = {}
        for session in valid_sessions:
            if session.farm_id == farm.id:
                groups.setdefault((session.route_name, session.patch), []).append(session)
        if not groups:
            groups[(farm.name, "sin sesiones")] = []
        for (route, patch), sample in sorted(groups.items()):
            if len(sample) < 3:
                abstain("farming", farm.name, f"Registrar al menos 3 sesiones comparables de los últimos 30 días; disponibles: {len(sample)}.")
                continue
            minutes = sum(s.minutes for s in sample)
            immediate = sum(int(s.immediate_copper) for s in sample)
            vendor = sum(int(s.vendor_copper) for s in sample)
            expenses = sum(int(s.expenses_copper) for s in sample)
            actual_hour = (immediate + vendor - expenses) * 60 // minutes
            potential = 0
            inputs = []
            unpriced = 0
            for s in sample:
                for loot in s.loot:
                    q = quote(loot.item_key)
                    if q:
                        potential += after_cut(int(q.unit_price_copper) * loot.quantity, p.auction_cut_bps)
                        inputs.append(q)
                    else:
                        unpriced += 1
            minutes_today = min(p.farming_minutes, 60)
            estimated = actual_hour * minutes_today // 60
            if estimated > 0:
                add("farming", f"farm:{farm.id}:{route}:{patch}", f"{farm.name} · {route}", f"Dedicar {minutes_today} minutos a la misma ruta y registrar el resultado.", 0, estimated,
                    [f"Ruta {route}, parche {patch}: {len(sample)} sesiones / {minutes} minutos: dinero {immediate} + vendedor realizado {vendor} − gastos {expenses}.",
                     f"Rendimiento realizado medio: {actual_hour} copper/h; estimación para {minutes_today} min: {estimated}.",
                     f"Loot sin vender valorado hoy: {potential * 60 // minutes} copper/h potenciales adicionales; {unpriced} entradas sin precio. No incluido en el beneficio.",
                     "No añadir otra vez al loot los objetos ya vendidos al vendedor."], inputs,
                    "Media de sesiones propias; competencia PvP, muertes y parche pueden cambiar el rendimiento. Revisar gastos antes de salir.",
                    session_ids=[s.id for s in sample], confidence="medium")

    if not any(r.module == "flipping" for r in recs):
        abstain("flipping", "Compra y reventa", "Sin oportunidad que cumpla margen, capital y 3 días distintos con ventas propias recientes. La disponibilidad no acredita liquidez.")
    abstain("disenchant", "Desencantamiento", "Sin tablas de probabilidades verificadas para este parche de Forever; no se calcula valor esperado ni se recomienda comprar objetos.")
    if not p.recipes:
        abstain("crafting", "Profesiones", "Añadir recetas comprobadas en el juego: Mooncloth, bolsas, equipamiento o crafts de Enchanting. No se presuponen cantidades de Classic.")
    if not p.consumables:
        abstain("consumables", "Reserva para raids", "Configurar consumibles y cantidades para calcular gasto y reserva semanal.")
    return AdvisorPlan(generated_at=now, profile_revision=view.revision, market_key=p.market.key, market_attested=True,
                       spendable_copper=str(spendable), recommended_reserve_copper=str(reserve),
                       raid_cost_copper=str(raid_total) if complete_cost else None, weekly_cost_copper=str(weekly) if weekly is not None else None,
                       goal_remaining_copper=str(max(0, int(p.goal_copper)-int(p.gold_copper))) if p.goal_copper else None,
                       recommendations=sorted(recs, key=lambda r: (r.module == "consumables", -int(r.net_copper))),
                       abstentions=blocked, consumables=costs, quotes=quotes, sessions=sessions, farms=eligible,
                       limitations=limitations() + (["Reserva semanal incompleta: faltan consumibles o precios; revisar la reserva manual antes de invertir."] if not complete_cost else []))


def limitations():
    return ["Observaciones manuales propias, declaradas por el jugador; no verificadas independientemente ni conectadas al namespace de Blizzard.",
            "Cada recomendación es una alternativa independiente. No sumar beneficios ni comprometer el mismo oro o inventario en varias operaciones.",
            "Precios de subasta válidos durante 2 h, vendedor 7 días; históricos de ventas 14 días. Reconfirmar en el juego.",
            "Cantidad publicada, loot potencial y ventas propias son magnitudes distintas. No se estiman ventas a partir de desapariciones.",
            "No hay compras, ventas ni acciones automáticas dentro del juego."]
