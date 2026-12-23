"""Deterministic depth-aware marginal allocation. Never finances actions with expected sales."""
from datetime import datetime,timedelta,timezone
from fractions import Fraction
from hashlib import sha256
from statistics import median_low

from .advanced_models import TradingAction,TradingPlan,PurchaseLine,ExitComparison,SourceComparison,SourceDatum,SnapshotView
from .depth import acquire,minimum,floor,ceil,exact
from .disenchant import lookup,VERIFIED_TABLES
from .engine import after_cut
from .models import Material
from .hybrid import SourceObservation,reconcile


def signature(*parts):
    return sha256("|".join(map(str,parts)).encode()).hexdigest()[:24]


def build_trading_plan(view,snapshot,books,quotes,operations,history,*,now=None,tables=VERIFIED_TABLES,hybrid_observations=()):
    now=now or datetime.now(timezone.utc)
    p=view.profile;policy=p.trading_policy
    bookmap={b.item_key:b for b in books}
    comparisons=[];choices={}
    for key in sorted(set(bookmap)|{o.item_key for o in hybrid_observations}):
        observations=[o for o in hybrid_observations if o.item_key==key]
        b=bookmap.get(key);price=minimum(b)
        if b and price is not None and snapshot:
            observations.append(SourceObservation("blizzard_forever",p.market.key,key,price,b.as_of,snapshot.received_at,
                "blizzard-snapshot:"+snapshot.id,True,True,"snapshot_unit_minimum",True))
        choice=reconcile(p.market.key,key,observations,now=now);choices[key]=choice
        api=next((o for o in observations if o.source=="blizzard_forever"),None)
        native=next((o for o in sorted(observations,key=lambda x:x.effective_at or datetime.min.replace(tzinfo=timezone.utc),reverse=True) if o.source=="auctionator_verified"),None)
        comparisons.append(SourceComparison(item_key=key,preferred_source=choice.preferred.source if choice.preferred else None,
            blizzard_price_copper=exact(api.unit_price) if api else None,auctionator_price_copper=exact(native.unit_price) if native else None,
            effective_at=choice.preferred.effective_at if choice.preferred else None,difference_bps=choice.difference_bps,
            reasons=list(choice.reasons),references=[o.reference for o in observations],observations=[SourceDatum(
                source=o.source,price_copper=exact(o.unit_price),effective_at=o.effective_at,received_at=o.received_at,
                age_seconds=int((now-o.effective_at).total_seconds()) if o.effective_at else None,
                eligible=o in choice.usable,contains_depth=o.contains_depth,reference=o.reference) for o in observations]))
    native_valid=[c.preferred for c in choices.values() if c.preferred and c.preferred.source=="auctionator_verified"]
    if native_valid and (not snapshot or min(snapshot.listing_as_of,snapshot.commodity_as_of)<now-timedelta(hours=2)):
        at=min(o.effective_at for o in native_valid)
        digest=signature(*sorted(o.item_key+o.reference+o.effective_at.isoformat()+exact(o.unit_price) for o in native_valid))
        snapshot=SnapshotView(id="auctionator-"+digest,market_key=p.market.key,listing_as_of=at,commodity_as_of=at,received_at=max(o.received_at for o in native_valid),
            namespace="verified-auctionator-price-reference",house_id=p.market.auction_house_id or 113,content_hash=digest,item_count=len(native_valid),listing_count=0,
            primary_source="auctionator_verified",depth_available=False)
    open_ops=[o for o in operations if o.status in ("reserved","executed")]
    committed=sum(int(o.actual_cost_copper) if o.status=="executed" and o.actual_cost_copper is not None else int(o.action.capital_copper) for o in open_ops)
    budget=max(0,int(p.gold_copper)-int(p.reserve_copper)-committed)
    inventory={i.item_key:i.quantity for i in p.inventory}
    inventory_drift=False
    for op in open_ops:
        for m in op.action.inventory_used:
            if inventory.get(m.item_key,0)<m.quantity:inventory_drift=True
            inventory[m.item_key]=max(0,inventory.get(m.item_key,0)-m.quantity)
    warnings=["Las salidas AH son precios de publicación con descuento de riesgo, no órdenes de compra ni ventas garantizadas.",
              "Asignación marginal determinística; no garantiza el óptimo global. Las alternativas del ranking no se suman al plan."]
    abstentions=[]
    if inventory_drift: warnings.append("El inventario actual es menor que el reservado: revisar operaciones abiertas antes de reservar más.")
    active_recipe_counts={}
    for op in open_ops:
        if op.action.recipe_id:active_recipe_counts[op.action.recipe_id]=active_recipe_counts.get(op.action.recipe_id,0)+1
    stale=not snapshot or min(snapshot.listing_as_of,snapshot.commodity_as_of)<now-timedelta(hours=2)
    if stale:abstentions.append("Actualizar el snapshot oficial: no se seleccionan operaciones con datos de más de 2 horas.")
    if not p.market.auction_house_id:abstentions.append("Falta seleccionar una casa oficial con evidencia del usuario.")
    sales={}
    sale_days={}
    for q in quotes:
        if q.kind=="own_sale" and q.market_key==p.market.key and timedelta(0)<=now-q.observed_at<=timedelta(days=14):
            sales[q.item_key]=sales.get(q.item_key,0)+q.quantity
            sale_days.setdefault(q.item_key,set()).add(q.observed_at.date())
    skills={x.name.casefold():x.level for x in p.professions}
    historical={}
    for key,rows in history.items():
        # One sample per distinct source snapshot, never per HTTP reception.
        unique={at:price for at,price in rows if now-timedelta(days=14)<=at<=now-timedelta(hours=2)}
        historical[key]=sorted(unique.items())
    for key,rows in historical.items():
        choice=choices.get(key)
        if not choice or not choice.preferred or len(rows)<7:continue
        baseline=median_low([v for _,v in rows])
        price=choice.preferred.unit_price
        if price>baseline*4 or price*4<baseline:
            choices[key]=choice.__class__(None,choice.difference_bps,choice.reasons+("Precio anómalo: supera 4× de variación frente a la mediana histórica; requiere revisión.",),choice.usable)
            comparison=next(c for c in comparisons if c.item_key==key)
            comparison.preferred_source=None;comparison.effective_at=None
            comparison.reasons.append("Precio anómalo frente a al menos siete snapshots independientes; valoración bloqueada.")

    def exit_price(key,quantity):
        choice=choices.get(key)
        price=choice.preferred.unit_price if choice and choice.preferred else None
        if price is None:return None
        return after_cut(floor(price*quantity*(10000-policy.exit_discount_bps)/10000),p.auction_cut_bps)

    def de_receipts(key,quantity):
        table=lookup(key,policy,tables)
        if not table:return None,"Sin distribución Forever revisada para este ítem/build/contexto."
        if (skills.get("enchanting") or 0)<table.enchanting_required:return None,"Nivel de Enchanting insuficiente para la tabla revisada."
        total=Fraction(0)
        for outcome in table.outcomes:
            value=0
            for output,amount in outcome.materials:
                receipt=exit_price(output,amount*quantity)
                if receipt is None:return None,"Falta precio real de un posible resultado de desencantamiento."
                value+=receipt
            total+=outcome.probability*value
        return floor(total),f"EV de distribución revisada: {table.source_url}; build {table.build}; contexto {table.context}."

    def liquidity(key,outqty):
        units=sales.get(key,0)
        known=len(sale_days.get(key,set()))>=3
        return ("estimada con ventas propias de 14 días" if known else "rotación desconocida"),units,(max(1,units*2//14) if known else outqty)

    def candidate(recipe,used,stock,iteration,exit_used):
        rid=recipe.id
        count=iteration.get(rid,0)+active_recipe_counts.get(rid,0)
        if count >= (1 if recipe.cooldown_hours else policy.max_batches_per_recipe):return None
        if not recipe.known or not recipe.confirmed_in_game or skills.get(recipe.profession.casefold()) is None or skills[recipe.profession.casefold()]<recipe.skill_required:
            return None
        if recipe.cooldown_hours and (recipe.ready_at is None or recipe.ready_at>now):return None
        needed=[];own=[];cash=0;own_value=0;fills=[]
        materials=[] if recipe.sale_mode=="service" and recipe.customer_materials else recipe.materials
        for m in materials:
            held=min(stock.get(m.item_key,0),m.quantity)
            missing=m.quantity-held
            book=bookmap.get(m.item_key)
            choice=choices.get(m.item_key)
            if held and (not choice or not choice.preferred):return None
            if missing and (not snapshot or not snapshot.depth_available or snapshot.stale or not choice or not choice.preferred):return None
            valuation=acquire(book,held)
            purchase=acquire(book,missing,used)
            if purchase is None:return None
            if held and choice.preferred.source=="auctionator_verified":
                own_value+=ceil(choice.preferred.unit_price*held)
            elif valuation is not None:
                own_value+=valuation.cost
            else:return None
            cash+=purchase.cost
            if held:own.append(Material(item_key=m.item_key,quantity=held))
            needed.append((m,held,purchase))
            fills.extend((m.item_key,i,q) for i,q in purchase.used)
        fixed=int(recipe.service_fee_copper)+(int(p.deposit_budget_copper) if recipe.sale_mode=="auction" else 0)
        economic=cash+own_value+fixed
        capital=cash+fixed
        material_sale=0
        for m in materials:
            v=exit_price(m.item_key,m.quantity)
            if v is None:material_sale=None;break
            material_sale+=v
        auction=exit_price(recipe.output_item,recipe.output_quantity) if recipe.sale_mode=="auction" else None
        de,de_reason=de_receipts(recipe.output_item,recipe.output_quantity) if recipe.sale_mode=="auction" else (None,"Un servicio no produce un objeto desencantable.")
        vendor=int(recipe.vendor_output_copper)*recipe.output_quantity if recipe.sale_mode=="auction" and recipe.vendor_output_copper is not None else None
        service=int(recipe.customer_price_copper) if recipe.sale_mode=="service" else None
        exit_choices=[("craft",auction),("shuffle",de),("craft_vendor",vendor),("service",service)]
        exit_choices=[(k,v) for k,v in exit_choices if v is not None]
        if not exit_choices:return None
        chosen,receipts=max(exit_choices,key=lambda kv:(kv[1],kv[0]))
        exit_method={"craft":"auction","craft_vendor":"vendor","shuffle":"disenchant","service":"service"}[chosen]
        if chosen=="craft_vendor":chosen="craft"
        profit=receipts-economic
        roi=profit*10000//economic if economic else None
        limit=min(receipts-int(policy.minimum_profit_copper),receipts*10000//(10000+policy.minimum_roi_bps))-fixed
        purchases=[]
        for m,held,buy in needed:
            other_cost=economic-fixed-buy.cost
            max_unit=max(0,(limit-other_cost)//buy.quantity) if buy.quantity else 0
            purchases.append(PurchaseLine(item_key=m.item_key,needed_quantity=m.quantity,purchase_quantity=buy.quantity,
                                           inventory_quantity=held,cost_copper=str(buy.cost),average_unit_copper=exact(Fraction(buy.cost,buy.quantity)) if buy.quantity else "0",
                                           maximum_unit_copper=str(max_unit),auction_ids=buy.auction_ids,price_levels=buy.levels))
        liq,sold,capacity=liquidity(recipe.output_item,recipe.output_quantity)
        if recipe.sale_mode=="service":capacity=recipe.output_quantity*recipe.confirmed_orders
        executable=(profit>=int(policy.minimum_profit_copper) and (roi is None or roi>=policy.minimum_roi_bps)
                    and capital<=int(p.operation_cap_copper) and exit_used.get(recipe.output_item,0)+recipe.output_quantity<=capacity)
        action_warnings=["Beneficio condicionado a venta; no se usa ingreso estimado para financiar otras compras.",
                         "Los excedentes de stacks indivisibles se pagan completos y no se acreditan como ingreso."]
        if liq=="rotación desconocida":action_warnings.append("Como máximo un lote por producto en el plan sin rotación demostrada.")
        if recipe.sale_mode=="service":
            liq="pedidos confirmados" if recipe.confirmed_orders else "sin cliente confirmado"
            executable=executable and count<recipe.confirmed_orders
            if not recipe.confirmed_orders:action_warnings.append("Tarifa cotizada: no se reserva sin un pedido confirmado.")
        if auction is not None and recipe.output_item in bookmap and sum(l.quantity for l in bookmap[recipe.output_item].levels)<recipe.output_quantity*3:
            action_warnings.append("Producto con poca disponibilidad publicada; no demuestra rotación ni demanda.")
        if not executable:action_warnings.append("Alternativa de evaluación; no cumple margen, capital, rotación o pedidos para incorporarse al plan.")
        exits=[]
        for name,value,reason in (("venta_materiales",material_sale,"Valor de publicación de los materiales, después de comisión y descuento."),
                                  ("venta_producto",auction,"Salida AH condicionada."),("desencantar",de,de_reason),
                                  ("vendedor",vendor,"Valor de vendedor configurado por el jugador."),("servicio",service,"Cobro total configurado; requiere cliente confirmado.")):
            exits.append(ExitComparison(exit=name,net_receipts_copper=str(value) if value is not None else None,
                                       economic_profit_copper=str(value-economic) if value is not None and name!="venta_materiales" else None,
                                       margin_vs_materials_sale_copper=str(value-material_sale-fixed) if value is not None and material_sale is not None else None,reason=reason))
        aid=signature(snapshot.id,rid,count,chosen,capital,economic,receipts,[(x.item_key,x.purchase_quantity,x.cost_copper) for x in purchases],
                      sorted(o.preferred.reference+o.preferred.effective_at.isoformat() for o in choices.values() if o.preferred))
        action=TradingAction(id=aid,strategy=chosen,exit_method=exit_method,recipe_id=rid,title=recipe.name,output_item=recipe.output_item,
                             output_quantity=recipe.output_quantity,capital_copper=str(capital),economic_cost_copper=str(economic),estimated_net_copper=str(profit),
                             roi_bps=str(roi) if roi is not None else None,maximum_input_cost_copper=str(max(0,limit)),purchases=purchases,
                             inventory_used=own,market_used=[Material(item_key=m.item_key,quantity=buy.quantity) for m,_,buy in needed if buy.quantity],
                             exits=exits,liquidity=liq,historical_sale_units=sold,executable=executable,warnings=action_warnings,snapshot_id=snapshot.id,
                             calculation=[f"Coste económico {economic} = compras {cash} + materiales propios a reposición {own_value} + costes fijos {fixed} copper.",
                                          f"Salida elegida {chosen}: neto de salida {receipts} - coste {economic} = {profit} copper.",
                                          f"Límite de materiales {max(0,limit)} conserva beneficio mínimo {policy.minimum_profit_copper} y ROI mínimo {policy.minimum_roi_bps} bps.",
                                          "Los límites unitarios de cada material mantienen constantes los demás precios; no son presupuestos independientes.",
                                          f"Receta y parche declarados por el jugador: {recipe.reference}"])
        used_keys={m.item_key for m in materials}|{recipe.output_item}
        if chosen=="shuffle":
            used_keys.update(key for outcome in lookup(recipe.output_item,policy,tables).outcomes for key,_ in outcome.materials)
        action.valuation_sources=[f"{key}: {choices[key].preferred.source}; fecha efectiva {choices[key].preferred.effective_at.isoformat()}; {choices[key].preferred.reference}" for key in sorted(used_keys) if key in choices and choices[key].preferred]
        return action,fills

    def rank(pair):
        a=pair[0]
        if policy.priority=="roi":return (int(a.roi_bps) if a.roi_bps is not None else 10**30,int(a.estimated_net_copper),a.id)
        if policy.priority=="capital":return (-int(a.capital_copper),int(a.estimated_net_copper),a.id)
        return (int(a.estimated_net_copper),int(a.roi_bps or 0),a.id)

    if not snapshot:
        return TradingPlan(generated_at=now,profile_revision=view.revision,snapshot=None,budget_copper=str(budget),committed_copper=str(committed),selected_capital_copper="0",unallocated_copper=str(budget),estimated_net_copper="0",selected=[],ranking=[],warnings=warnings,abstentions=abstentions,optimization="Asignación marginal por prioridad configurable.",source_comparisons=comparisons,source_notes=["Auctionator requiere importación autorizada, binding revisado y fecha efectiva por ítem; m sin fecha no es fallback reciente."])
    used={}
    # Reserve quantities conservatively even across a newer snapshot: do not
    # promise the same listing twice while an older operation remains open.
    for op in open_ops:
        if op.market_key==p.market.key:
            for m in op.action.market_used:
                fill=acquire(bookmap.get(m.item_key),m.quantity,used)
                if fill:
                    for i,q in fill.used:used[(m.item_key,i)]=used.get((m.item_key,i),0)+q
                elif bookmap.get(m.item_key):
                    for i,l in enumerate(bookmap[m.item_key].levels):used[(m.item_key,i)]=l.quantity
                    warnings.append("Una reserva anterior supera la profundidad vigente; revisar esa operación antes de comprar más.")
    ranking_pairs=[]
    for recipe in p.recipes:
        pair=candidate(recipe,used,inventory,{}, {})
        if pair:ranking_pairs.append(pair)
        else:abstentions.append(f"{recipe.name}: falta receta/nivel confirmado, cooldown disponible o profundidad/precios completos.")
    def market_actions(used,iteration,exit_used):
        result=[]
        specs=[]
        for key,rows in historical.items():
            if not snapshot.depth_available:continue
            if key not in choices or not choices[key].preferred:continue
            price=minimum(bookmap.get(key))
            if price is None or len(rows)<7 or rows[-1][0]-rows[0][0]<timedelta(days=3):continue
            values=[v for _,v in rows]
            baseline=median_low(values);mad=median_low([abs(v-baseline) for v in values])
            if not (price*4>=baseline and price*100<=baseline*85 and baseline-price>mad*Fraction(5,2)):continue
            buy=acquire(bookmap[key],1,used)
            if not buy:continue
            target=floor(baseline*Fraction(9,10));receipt=after_cut(target*buy.quantity,p.auction_cut_bps)
            liq,sold,capacity=liquidity(key,buy.quantity)
            specs.append((key,"statistical_flip",receipt,buy,liq,sold,capacity,liq!="rotación desconocida",
                [f"{len(rows)} snapshots independientes; mediana {exact(baseline)}, MAD {exact(mad)}, objetivo {target} copper/unidad."],
                ["Descuento histórico no garantiza recuperación; se excluyen saltos mayores a 4×."]))
        if skills.get("enchanting"):
            for key,book in bookmap.items():
                if not snapshot.depth_available:continue
                if key not in choices or not choices[key].preferred:continue
                table=lookup(key,policy,tables)
                if not table or table.quality!="uncommon":continue
                buy=acquire(book,1,used)
                if not buy:continue
                receipt,reason=de_receipts(key,buy.quantity)
                if receipt is None:continue
                specs.append((key,"green_disenchant",receipt,buy,"rotación de materiales desconocida",0,buy.quantity,True,
                    [reason,"Probabilidades conjuntas completas; no se supone distribución uniforme dentro de un rango."],
                    ["Valor esperado, no beneficio garantizado. Un resultado de desencantamiento puede producir pérdida."]))
        for key,strategy,receipt,buy,liq,sold,capacity,liquid,calculation,risk in specs:
            tag="market:"+key
            if iteration.get(tag,0)>=1:continue
            fixed=int(p.deposit_budget_copper)
            cost=buy.cost+fixed;profit=receipt-cost
            if profit<int(policy.minimum_profit_copper):continue
            roi=profit*10000//cost if cost else None
            limit=min(receipt-int(policy.minimum_profit_copper),receipt*10000//(10000+policy.minimum_roi_bps))-fixed
            can=(liquid and (roi is None or roi>=policy.minimum_roi_bps) and cost<=int(p.operation_cap_copper)
                 and exit_used.get(key,0)+buy.quantity<=capacity)
            action=TradingAction(id=signature(snapshot.id,key,strategy,iteration.get(tag,0),buy.cost,receipt,
                sorted(o.preferred.reference+o.preferred.effective_at.isoformat() for o in choices.values() if o.preferred)),strategy=strategy,
                exit_method="disenchant" if strategy=="green_disenchant" else "auction",recipe_id=None,title=f"{strategy} · {key}",output_item=key,output_quantity=buy.quantity,
                capital_copper=str(cost),economic_cost_copper=str(cost),estimated_net_copper=str(profit),roi_bps=str(roi) if roi is not None else None,
                maximum_input_cost_copper=str(max(0,limit)),purchases=[PurchaseLine(item_key=key,needed_quantity=1,purchase_quantity=buy.quantity,inventory_quantity=0,
                    cost_copper=str(buy.cost),average_unit_copper=exact(Fraction(buy.cost,buy.quantity)),maximum_unit_copper=str(max(0,limit//buy.quantity)),auction_ids=buy.auction_ids,price_levels=buy.levels)],
                inventory_used=[],market_used=[Material(item_key=key,quantity=buy.quantity)],exits=[],liquidity=liq,historical_sale_units=sold,executable=can,
                warnings=risk+["Vigilancia, sin entrada al plan mientras falte rotación, margen o capital." if not can else "Operación condicionada; revisar precio y resultado en el juego."],
                calculation=calculation+[f"Neto de salida {receipt} - compra {buy.cost} - presupuesto de depósito {fixed} = {profit} copper."],snapshot_id=snapshot.id)
            source_keys={key}
            if strategy=="green_disenchant":
                source_keys.update(k for outcome in lookup(key,policy,tables).outcomes for k,_ in outcome.materials)
            action.valuation_sources=[f"Compra {key}: blizzard_forever; snapshot {snapshot.id}"]+[
                f"Valoración {k}: {choices[k].preferred.source}; fecha efectiva {choices[k].preferred.effective_at.isoformat()}; {choices[k].preferred.reference}"
                for k in sorted(source_keys) if k in choices and choices[k].preferred]
            result.append((action,[(key,i,q) for i,q in buy.used]))
        return result
    ranking_pairs.extend(market_actions(used,{},{}))
    selected=[];iteration={};exit_used={};spent=0
    for op in open_ops:
        if op.market_key==p.market.key:exit_used[op.action.output_item]=exit_used.get(op.action.output_item,0)+op.action.output_quantity
    if not stale and p.market.auction_house_id and not inventory_drift:
        for _ in range(policy.max_plan_actions):
            possible=[]
            for recipe in p.recipes:
                pair=candidate(recipe,used,inventory,iteration,exit_used)
                if pair and pair[0].executable and spent+int(pair[0].capital_copper)<=budget:possible.append(pair)
            possible.extend(pair for pair in market_actions(used,iteration,exit_used) if pair[0].executable and spent+int(pair[0].capital_copper)<=budget)
            if not possible:break
            action,fills=max(possible,key=rank)
            selected.append(action);spent+=int(action.capital_copper)
            iteration_key=action.recipe_id or "market:"+action.output_item
            iteration[iteration_key]=iteration.get(iteration_key,0)+1
            exit_used[action.output_item]=exit_used.get(action.output_item,0)+action.output_quantity
            for m in action.inventory_used:inventory[m.item_key]-=m.quantity
            for key,i,q in fills:used[(key,i)]=used.get((key,i),0)+q
    if not p.recipes:abstentions.append("Cargar recetas conocidas y niveles en Profesiones para calcular operaciones personales; no se presuponen recetas.")
    if not tables:abstentions.append("Shuffle y compra de verdes bloqueados: no hay distribuciones completas verificadas de Forever para el build/contexto. No se aplican tablas de Classic ni rangos uniformes inventados.")
    if not any(len(v)>=7 for v in historical.values()):abstentions.append("Sin muestra histórica independiente suficiente para infravaloración estadística.")
    return TradingPlan(generated_at=now,profile_revision=view.revision,snapshot=snapshot,budget_copper=str(budget),committed_copper=str(committed),selected_capital_copper=str(spent),unallocated_copper=str(budget-spent),
                       estimated_net_copper=str(sum(int(a.estimated_net_copper) for a in selected)),selected=selected,
                       ranking=[x[0] for x in sorted(ranking_pairs,key=rank,reverse=True)],warnings=warnings,abstentions=abstentions,
                       optimization="Heurística marginal por lotes; recalcula profundidad, inventario, cooldown, salida y capital tras cada selección; sin reinvertir beneficios previstos.",source_comparisons=comparisons,source_notes=["Blizzard: órdenes y profundidad; Auctionator: comparación o fallback de precio sólo con identidad, autorización y scan efectivos verificados.","Retención de libros oficiales: 14 días por defecto; cabeceras y operaciones preservadas. El archivador y evidencia de Auctionator no se purgan.","No hay bindings/timestamps elegibles de Auctionator." ] if not hybrid_observations else ["Procedencia y fecha efectiva preservadas por fuente; el precio de fallback no aporta profundidad ni ventas."])
