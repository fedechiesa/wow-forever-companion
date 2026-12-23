import { useEffect,useState,type FormEvent } from "react";
import { tradingApi } from "../../api/trading";
import type { ProfileView,TradingPlan,TradingAction,TradingOperation,DepthQuote,AdvisorProfile,HybridSourceStatus } from "../../api/generated";
import { MoneyValue } from "../../components/MoneyValue";
import { goldToCopper,copperToGold } from "./money";

const names:Record<string,string>={"14342":"Mooncloth","14256":"Felcloth","16203":"Greater Eternal Essence","13463":"Dreamfoil","13468":"Black Lotus"};
function item(key:string){return names[key] ?? `Objeto #${key}`;}
function Cash({value}:{value:string|null|undefined}){
  if(value==null)return <span>—</span>;
  const parts=value.split("/");
  return <div title={parts.length>1?`${value} copper exactos`:undefined}>{parts.length>1&&"≈ "}<MoneyValue value={parts.length>1?String(BigInt(parts[0])/BigInt(parts[1])):value} compact/></div>;
}
function GoldInput({name,label,value="",required=false}:{name:string;label:string;value?:string;required?:boolean}){
  return <label>{label} (g)<input name={name} defaultValue={value?copperToGold(value):""} inputMode="decimal" pattern="[0-9]+([.,][0-9]{0,4})?" required={required}/></label>;
}
const text=(d:FormData,key:string)=>String(d.get(key)??"").trim();
const amount=(d:FormData,key:string)=>text(d,key)?goldToCopper(text(d,key)):null;

export function AdvancedAdvisor({view,onChange}:{view:ProfileView;onChange:()=>void}){
  const [plan,setPlan]=useState<TradingPlan>(),[ops,setOps]=useState<TradingOperation[]>([]),[depth,setDepth]=useState<DepthQuote>();
  const [sources,setSources]=useState<HybridSourceStatus>();
  const [busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState(""),[retry,setRetry]=useState(0);
  const [reservation,setReservation]=useState(()=>crypto.randomUUID());
  useEffect(()=>{
    const controller=new AbortController();setError("");
    Promise.all([tradingApi.plan(controller.signal),tradingApi.operations(controller.signal),tradingApi.hybrid(controller.signal)]).then(([p,o,h])=>{
      if(controller.signal.aborted)return;
      if(p.profile_revision!==view.revision)throw new Error("El perfil cambió. Actualizá el plan antes de reservar.");
      setPlan(p);setOps(o.operations);setSources(h);
    }).catch(e=>{if(!controller.signal.aborted){setError(e.message);setPlan(undefined);}});
    return()=>controller.abort();
  },[view.revision,retry]);
  async function perform(task:()=>Promise<unknown>,message:string){
    setBusy(true);setError("");setNotice("");
    try{await task();setNotice(message);setRetry(x=>x+1);}catch(e){setError(e instanceof Error?e.message:"La operación no se completó.");}
    finally{setBusy(false);}
  }
  const market=view.profile.market;
  const selected=plan?.selected??[];
  const shopping=new Map<string,{quantity:number;cost:bigint}>();
  for(const action of selected)for(const p of action.purchases)if(p.purchase_quantity){
    const row=shopping.get(p.item_key)??{quantity:0,cost:0n};row.quantity+=p.purchase_quantity;row.cost+=BigInt(p.cost_copper);shopping.set(p.item_key,row);
  }
  return <>
    <section className="advisor-panel advanced-advisor">
      <div className="advisor-section-heading"><div><p className="eyebrow">MOTOR DE OPERACIONES · DATOS REALES</p><h2>US / PvP / Horde · casa {market?.auction_house_id}</h2></div>
        <button disabled={busy} onClick={()=>perform(()=>tradingApi.refresh(view.revision),"Snapshot oficial actualizado; plan recalculado.")}>{busy?"Actualizando…":"Actualizar mercado oficial"}</button></div>
      <p>Selección explícita del usuario · confianza operativa alta. Cada compra se calcula recorriendo la profundidad publicada.</p>
      <details><summary>Evidencia de identificación</summary><p>{market?.selection_evidence?.statement}</p>{market?.selection_evidence?.limitations.map(x=><p key={x}>{x}</p>)}</details>
      {error&&<p role="alert" className="advisor-error">{error}</p>}{notice&&<p role="status">{notice}</p>}
      {plan?.snapshot?<p className="advisor-limit">Referencia {plan.snapshot.primary_source==="auctionator_verified"?"Auctionator · sólo precio, sin profundidad":"Blizzard"}: {new Date(plan.snapshot.commodity_as_of).toLocaleString()} · {plan.snapshot.item_count} objetos/variantes · {plan.snapshot.stale?"OBSOLETO: no reservar":"observación vigente"}. Recepción: {new Date(plan.snapshot.received_at).toLocaleString()}.</p>:<p>Actualizar el mercado para obtener profundidad real. No hay precios de ejemplo.</p>}
      {plan&&<><div className="advisor-metrics"><div className="advisor-metric"><span>Capital libre tras reserva y operaciones</span><Cash value={plan.budget_copper}/></div><div className="advisor-metric"><span>Capital ya comprometido</span><Cash value={plan.committed_copper}/></div><div className="advisor-metric"><span>Presupuesto de este plan</span><Cash value={plan.selected_capital_copper}/></div><div className="advisor-metric"><span>Beneficio económico estimado · condicionado</span><Cash value={plan.estimated_net_copper}/></div></div>
        <p>{plan.optimization}</p>
        <h3>Plan financiable · {selected.length} operaciones</h3>
        {!!selected.length&&<><p>No superar el presupuesto total del plan. Los techos económicos unitarios mantienen constantes los otros materiales; si cambia cualquier tramo, actualizar y recalcular antes de comprar.</p>
          <div className="advisor-table-wrap"><table><thead><tr><th>Comprar</th><th>Unidades</th><th>Gasto del snapshot</th></tr></thead><tbody>{[...shopping].map(([key,r])=><tr key={key}><td>{item(key)}</td><td>{r.quantity}</td><td><Cash value={String(r.cost)}/></td></tr>)}</tbody></table></div>
          <button className="primary-button" disabled={busy} onClick={()=>perform(async()=>{await tradingApi.reserve(reservation,view.revision,plan.snapshot!.id,selected.map(a=>a.id));setReservation(crypto.randomUUID());},"Plan reservado internamente. Las compras y acciones se realizan manualmente en el juego.")}>Reservar estas operaciones</button></>}
        {!selected.length&&<p className="advisor-empty">Sin operaciones ejecutables con la evidencia, recetas y límites actuales. Revisá el ranking y las abstenciones.</p>}
        <div className="advisor-grid">{selected.map(a=><Action key={a.id} action={a}/>)}</div>
        <details open={!selected.length}><summary>Ranking de alternativas · {plan.ranking.length}</summary><p>Es un ranking de evaluación; únicamente las operaciones del plan superior comparten un presupuesto financiado. Liquidez estimada sólo con ventas propias; lo desconocido queda marcado.</p><div className="advisor-grid">{plan.ranking.map(a=><Action key={a.id} action={a}/>)}</div></details>
        <details open={!selected.length}><summary>Abstenciones y límites</summary>{plan.abstentions.map(x=><p key={x}>{x}</p>)}{plan.warnings.map(x=><p key={x}>{x}</p>)}</details>
      </>}
    </section>
    <section className="advisor-panel"><h2>Fuentes híbridas y frescura</h2>
      {sources&&<><p>Blizzard periódico: {sources.periodic_enabled?`cada ${sources.refresh_seconds/60} minutos mientras la API esté abierta`:"desactivado"} · estado {sources.updater_status} · último éxito {sources.last_success?new Date(sources.last_success).toLocaleString():"sin registro en este proceso"}.</p><p>Estados launch nativos persistidos: {sources.persisted_native_launch_states} · bindings revisados: {sources.reviewed_binding_count}. No son automáticamente observaciones recientes.</p>{sources.notes.map(x=><p className="advisor-limit" key={x}>{x}</p>)}</>}
      {!!plan?.source_comparisons?.length&&<details><summary>Contraste por ítem y variante</summary><div className="advisor-table-wrap"><table><thead><tr><th>Objeto/variante</th><th>Blizzard</th><th>Auctionator</th><th>Preferida y fecha efectiva</th></tr></thead><tbody>{plan.source_comparisons.map(c=><tr key={c.item_key}><td>{item(c.item_key)}</td><td><Cash value={c.blizzard_price_copper}/>{c.observations?.filter(o=>o.source==="blizzard_forever").map(o=><p key={o.reference}>{o.effective_at?new Date(o.effective_at).toLocaleString():"Sin fecha efectiva"} · {o.age_seconds===null?"edad desconocida":`${Math.floor(o.age_seconds/60)} min`} · {o.eligible?"válida":"no elegible"}</p>)}</td><td><Cash value={c.auctionator_price_copper}/>{c.observations?.filter(o=>o.source==="auctionator_verified").map(o=><p key={o.reference}>{o.effective_at?new Date(o.effective_at).toLocaleString():"Sin fecha efectiva"} · {o.age_seconds===null?"edad desconocida":`${Math.floor(o.age_seconds/60)} min`} · {o.eligible?"válida":"no elegible"}</p>)}</td><td>{c.preferred_source??"Sin fuente elegible"}<p>{c.effective_at?new Date(c.effective_at).toLocaleString():"sin fecha efectiva"}</p>{c.difference_bps!==null&&<p>Diferencia: {c.difference_bps} bps</p>}{c.reasons.map(x=><p key={x}>{x}</p>)}<details><summary>Procedencia y recepción</summary>{c.observations?.map(o=><p key={o.reference}>{o.source} · recibido {new Date(o.received_at).toLocaleString()} · {o.reference}</p>)}</details></td></tr>)}</tbody></table></div></details>}{plan?.source_notes?.map(x=><p key={x}>{x}</p>)}
    </section>
    <section className="advisor-panel"><h2>Profundidad y coste de adquisición</h2><p>Compará cantidades sobre órdenes reales. Los stacks indivisibles se pagan completos; no se inventa volumen a partir de mínimos de Auctionator.</p>
      <form className="advisor-editor" onSubmit={(e:FormEvent<HTMLFormElement>)=>{e.preventDefault();const d=new FormData(e.currentTarget);perform(async()=>setDepth(await tradingApi.depth(text(d,"key"),Number(text(d,"quantity")))),"Profundidad consultada.");}}>
        <div className="advisor-fields"><label>ID completo del objeto o variante<input name="key" defaultValue="14342" required/></label><label>Unidades necesarias<input name="quantity" type="number" min="1" max="1000000" defaultValue="10" required/></label></div><button disabled={busy}>Calcular coste por tramos</button>
      </form>{depth&&<><p>{item(depth.item_key)} · disponibilidad: {depth.total_available} · unidades a comprar: {depth.purchased_quantity}</p><div className="advisor-metrics"><div className="advisor-metric"><span>Coste total</span><Cash value={depth.cost_copper}/></div><div className="advisor-metric"><span>Precio medio unitario</span><Cash value={depth.average_unit_copper}/></div><div className="advisor-metric"><span>Último tramo utilizado</span><Cash value={depth.marginal_unit_copper}/></div></div>{depth.warnings.map(w=><p key={w}>{w}</p>)}<details><summary>Niveles publicados · {depth.levels.length}</summary><div className="advisor-table-wrap"><table><thead><tr><th>Precio unitario</th><th>Cantidad</th><th>Tipo / publicación</th></tr></thead><tbody>{depth.levels.slice(0,100).map((l,i)=><tr key={i}><td><Cash value={`${l.unit_numerator}/${l.unit_denominator}`}/></td><td>{l.quantity}</td><td>{l.divisible?"Commodity divisible":`Stack indivisible · ${l.auction_id}`}</td></tr>)}</tbody></table></div>{depth.levels.length>100&&<p>Se muestran los primeros 100 niveles; el cálculo usa todos.</p>}</details></>}
    </section>
    <section className="advisor-panel"><h2>Registro de operaciones y resultados</h2><p>Las reservas descuentan capital del siguiente plan. Al liquidar, el saldo cambia por el flujo de caja real; el beneficio económico incluye el coste contable declarado del stock propio.</p>
      {!ops.length&&<p>Todavía no hay operaciones registradas. Reservá un plan financiable para comenzar.</p>}
      {ops.map(o=><Operation key={`${o.id}:${o.status}`} op={o} busy={busy} submit={body=>perform(async()=>{await tradingApi.settle(o.id,body);onChange();},"Estado y resultado registrados.")}/>)}
    </section>
  </>;
}

function Action({action:a}:{action:TradingAction}){
  const step=a.strategy==="shuffle"?"Fabricar y desencantar":a.strategy==="green_disenchant"?"Comprar y desencantar":a.strategy==="service"?"Prestar servicio":a.strategy==="statistical_flip"?"Comprar y revender":a.exit_method==="vendor"?"Fabricar y vender al vendedor":"Fabricar y publicar";
  return <article className="advisor-recommendation"><div className="advisor-card-tag"><span>{step}</span><span>{a.executable?"Cumple reglas de entrada":"Sólo evaluación"}</span></div><h3>{a.title}</h3><p>{a.output_quantity} unidades · {a.liquidity}</p><div className="advisor-card-values"><div className="advisor-metric"><span>Beneficio neto estimado</span><Cash value={a.estimated_net_copper}/></div><div className="advisor-metric"><span>Capital / gasto máximo reservado del lote</span><Cash value={a.capital_copper}/></div></div>
    <p>Fuentes de valoración: {a.valuation_sources?.length?[...new Set(a.valuation_sources.map(v=>v.includes("auctionator_verified")?"Auctionator verificado":"Blizzard Forever"))].join(" + "):"tarifa configurada / materiales del cliente"}.</p><p>ROI económico: {a.roi_bps===null?"sin desembolso ni coste imputado":`${BigInt(a.roi_bps)/100n}.${String(BigInt(a.roi_bps)%100n).padStart(2,"0")}%`} · salida: {a.exit_method}</p>
    <div className="advisor-table-wrap"><table><thead><tr><th>Material</th><th>Comprar / propio</th><th>Coste</th><th>Techo económico / ud.</th></tr></thead><tbody>{a.purchases.map(p=><tr key={p.item_key}><td>{item(p.item_key)}</td><td>{p.purchase_quantity} / {p.inventory_quantity}</td><td><Cash value={p.cost_copper}/></td><td><Cash value={p.maximum_unit_copper}/></td></tr>)}</tbody></table></div>
    <details><summary>Comparar salidas, tramos y fórmulas</summary>{a.exits.map(x=><div key={x.exit}><strong>{x.exit}</strong><Cash value={x.net_receipts_copper}/><p>{x.reason}</p><p>Beneficio económico: <Cash value={x.economic_profit_copper}/> · mejora frente a vender materiales: <Cash value={x.margin_vs_materials_sale_copper}/></p></div>)}{a.purchases.map(p=><div key={p.item_key}><p>#{p.item_key} · media exacta: {p.average_unit_copper} copper. {p.price_levels.join("; ")}</p>{!!p.auction_ids.length&&<p>Publicaciones: {p.auction_ids.join(", ")}</p>}</div>)}{a.calculation.map(x=><p key={x}>{x}</p>)}<p>Fuente de compra: {a.purchases.some(p=>p.purchase_quantity>0)?"Blizzard Forever (profundidad)":"sin compra AH; inventario propio/cliente"} · snapshot {a.snapshot_id}. La salida es una estimación condicionada.</p>{a.valuation_sources?.map(x=><p key={x}>{x}</p>)}</details>{a.warnings.map(w=><p className="advisor-risk" key={w}>{w}</p>)}
  </article>;
}

function Operation({op:o,busy,submit}:{op:TradingOperation;busy:boolean;submit:(body:Parameters<typeof tradingApi.settle>[1])=>Promise<void>}){
  const [status,setStatus]=useState<"executed"|"settled"|"cancelled">(o.status==="reserved"?"executed":"settled");
  return <details><summary>{o.action.title} · {o.status} · {o.id.slice(0,8)}</summary><p>Estimado: <Cash value={o.action.estimated_net_copper}/> · realizado: <Cash value={o.realized_profit_copper}/> · diferencia: <Cash value={o.estimate_error_copper}/></p>{(o.status==="reserved"||o.status==="executed")&&<form className="advisor-editor" onSubmit={e=>{e.preventDefault();const d=new FormData(e.currentTarget);submit({expected_status:o.status as "reserved"|"executed",status,actual_cost_copper:amount(d,"cost"),actual_gross_copper:amount(d,"gross"),actual_fees_copper:amount(d,"fees"),actual_inventory_basis_copper:amount(d,"basis"),notes:text(d,"notes")});}}>
    <label>Registrar estado<select value={status} onChange={e=>setStatus(e.target.value as typeof status)}>{o.status==="reserved"&&<option value="executed">Compra/servicio ejecutado manualmente</option>}<option value="settled">Liquidada · resultado real completo</option>{o.status==="reserved"&&<option value="cancelled">Cancelar reserva sin ejecutar</option>}</select></label>
    {status!=="cancelled"&&<div className="advisor-fields"><GoldInput name="cost" label="Dinero realmente desembolsado" value={o.actual_cost_copper??""} required/><GoldInput name="gross" label="Ingresos brutos reales" required={status==="settled"}/><GoldInput name="fees" label="Comisiones y gastos reales adicionales" required={status==="settled"}/><GoldInput name="basis" label="Coste contable real de materiales propios" value={o.action.inventory_used.length?"":"0"} required={status==="settled"&&!!o.action.inventory_used.length}/></div>}<label>Notas del resultado<input name="notes" maxLength={1000}/></label><button disabled={busy}>Registrar resultado real</button></form>}</details>;
}

export function TradingPolicyEditor({profile:p,save}:{profile:AdvisorProfile;save:(p:AdvisorProfile)=>Promise<void>}){
  const policy=p.trading_policy;
  const [error,setError]=useState(""),[busy,setBusy]=useState(false);
  return <section className="advisor-panel"><h2>Política de asignación de capital</h2><form className="advisor-editor" onSubmit={async e=>{e.preventDefault();setBusy(true);setError("");const d=new FormData(e.currentTarget);try{await save({...p,trading_policy:{...policy,priority:text(d,"priority") as "net_profit",minimum_profit_copper:goldToCopper(text(d,"profit")),minimum_roi_bps:Math.round(Number(text(d,"roi"))*100),exit_discount_bps:Math.round(Number(text(d,"discount"))*100),max_batches_per_recipe:Number(text(d,"batches")),max_plan_actions:Number(text(d,"actions")),forever_build:text(d,"build"),disenchant_context:text(d,"de-context")}});}catch(e){setError(e instanceof Error?e.message:"No se pudo guardar.");}finally{setBusy(false);}}}>
    <div className="advisor-fields"><label>Priorizar<select name="priority" defaultValue={policy?.priority??"net_profit"}><option value="net_profit">Beneficio neto</option><option value="roi">ROI económico</option><option value="capital">Menor capital inicial</option></select></label><GoldInput name="profit" label="Beneficio mínimo por operación" value={policy?.minimum_profit_copper??"10000"} required/><label>ROI mínimo (%)<input name="roi" type="number" min="0" max="1000" step="0.01" defaultValue={(policy?.minimum_roi_bps??1000)/100} required/></label><label>Descuento sobre la salida publicada (%)<input name="discount" type="number" min="0" max="90" step="0.01" defaultValue={(policy?.exit_discount_bps??1000)/100} required/></label><label>Máximo de lotes por receta<input name="batches" type="number" min="1" max="50" defaultValue={policy?.max_batches_per_recipe??5} required/></label><label>Máximo de operaciones por plan<input name="actions" type="number" min="1" max="50" defaultValue={policy?.max_plan_actions??20} required/></label><label>Build de Forever para desencantamiento<input name="build" defaultValue={policy?.forever_build??"unverified"}/></label><label>Contexto de desencantamiento (buffs/Salvager)<input name="de-context" defaultValue={policy?.disenchant_context??"unverified"}/></label></div><p>Estos campos no verifican una tabla de probabilidades. El motor exige un registro de Forever revisado antes de usar valor esperado.</p><button disabled={busy}>Guardar política</button>{error&&<p role="alert">{error}</p>}</form></section>;
}
