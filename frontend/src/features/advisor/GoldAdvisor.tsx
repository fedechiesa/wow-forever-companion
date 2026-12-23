import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { advisorApi } from "../../api/advisor";
import type { AdvisorPlan, AdvisorProfile, AdvisorRecipe, AdvisorSources, ProfileView, Recommendation } from "../../api/generated";
import { MoneyValue } from "../../components/MoneyValue";
import { copperToGold, goldToCopper, localTime, materials } from "./money";

export type AdvisorSection = "advisor" | "character" | "opportunities" | "professions" | "farming" | "consumables";
type Profile = Required<AdvisorProfile>;
type Save = (profile: AdvisorProfile) => Promise<void>;
const titles: Record<AdvisorSection, string> = { advisor: "Tu plan económico de hoy", character: "Mi personaje", opportunities: "Oportunidades", professions: "Profesiones", farming: "Farming", consumables: "Consumibles de raid" };
const moduleNames: Record<string, string> = { crafting: "Fabricar", flipping: "Compra y reventa", farming: "Farmear", consumables: "Preparar la raid", selling: "Vender" };
const field = (data: FormData, key: string) => String(data.get(key) ?? "").trim();
const num = (data: FormData, key: string) => Number(field(data, key));
const money = (data: FormData, key: string) => goldToCopper(field(data, key));

function Text({ name, label, value = "", required = true, type = "text", min, max }: { name: string; label: string; value?: string | number; required?: boolean; type?: string; min?: number; max?: number }) {
  return <label>{label}<input name={name} defaultValue={value} type={type} required={required} min={min} max={max} maxLength={type === "text" ? 500 : undefined}/></label>;
}
function Gold({ name, label, value = "0", required = true }: { name: string; label: string; value?: string; required?: boolean }) {
  return <label>{label} (g)<input name={name} defaultValue={value ? copperToGold(value) : ""} inputMode="decimal" required={required} pattern="[0-9]+([.,][0-9]{0,4})?"/></label>;
}
function Check({ name, children, checked = false }: { name: string; children: ReactNode; checked?: boolean }) {
  return <label className="advisor-check"><input name={name} type="checkbox" defaultChecked={checked}/>{children}</label>;
}
function Editor({ children, submit, label = "Guardar", className = "" }: { children: ReactNode; submit: (data: FormData) => Promise<void>; label?: string; className?: string }) {
  const [busy, setBusy] = useState(false), [error, setError] = useState(""), [saved, setSaved] = useState(false);
  async function handle(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    setBusy(true); setError(""); setSaved(false);
    try { await submit(data); setSaved(true); } catch (e) { setError(e instanceof Error ? e.message : "No se pudo guardar."); }
    finally { setBusy(false); }
  }
  return <form className={`advisor-editor ${className}`} onSubmit={handle}>{children}<div className="advisor-form-end"><button className="primary-button" disabled={busy}>{busy ? "Guardando…" : label}</button>{saved && <span role="status">Guardado.</span>}</div>{error && <p role="alert" className="advisor-error">{error}</p>}</form>;
}

export function GoldAdvisor({ section }: { section: AdvisorSection }) {
  const [view, setView] = useState<ProfileView>(), [plan, setPlan] = useState<AdvisorPlan>(), [sources, setSources] = useState<AdvisorSources>();
  const [error, setError] = useState(""), [loading, setLoading] = useState(true), [reload, setReload] = useState(0), [filter, setFilter] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setError("");
    Promise.all([advisorApi.profile(controller.signal), advisorApi.plan(controller.signal), advisorApi.sources(controller.signal)])
      .then(([v, p, s]) => { if (!controller.signal.aborted) { if (v.revision !== p.profile_revision) throw new Error("El perfil cambió durante la lectura. Actualizá el plan."); setView(v); setPlan(p); setSources(s); } })
      .catch(e => { if (!controller.signal.aborted) { setError(e.message); setPlan(undefined); } })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [reload]);
  const refresh = () => setReload(x => x + 1);
  const save: Save = async profile => {
    if (!view) return;
    const saved = await advisorApi.save(view.revision, profile);
    setView(saved); setPlan(undefined); refresh();
  };
  const p = view?.profile as Profile | undefined;
  const module = section === "professions" ? "crafting" : section === "farming" ? "farming" : section === "consumables" ? "consumables" : "";
  const recommendations = plan?.recommendations.filter(r => (!module || r.module === module) && (!filter || r.module === filter)) ?? [];
  return <main className="app-shell advisor-shell">
    <header className="topbar"><a className="brand" href="#advisor"><span className="brand-mark" aria-hidden="true">W<span>◇</span></span><span>WOW FOREVER<small>COMPANION</small></span></a><span className="topbar-section">Gold Advisor</span><span className={`connection ${plan ? "connected" : ""}`}><i/>{plan ? "Perfil conectado" : "Conectando…"}</span></header>
    <div className="advisor-heading"><div><p className="eyebrow">PERSONALIZED MARKET INTELLIGENCE</p><h1>{titles[section]}</h1><p>{p ? `${p.character_class} · ${p.level} · ${p.primary_spec} / ${p.farming_spec}` : "Tu personaje, tus datos, decisiones explicables."}</p></div><button onClick={refresh} disabled={loading}>Actualizar datos y plan</button></div>
    {loading && <p role="status">Cargando perfil y evidencia…</p>}
    {error && <div role="alert" className="advisor-notice advisor-error"><p>{error}</p><button onClick={refresh}>Reintentar conexión</button></div>}
    {plan && p && <>
      <div className="advisor-metrics">
        <Metric title="Oro disponible" value={p.gold_copper}/><Metric title="Capital para invertir" value={plan.spendable_copper}/><Metric title="Reserva recomendada" value={plan.recommended_reserve_copper}/><Metric title="Hasta tu objetivo" value={plan.goal_remaining_copper} empty="Configurar objetivo"/>
      </div>
      <div className="advisor-context"><span>{p.market.region} · {p.market.ruleset} · {p.market.house}</span><strong>{plan.market_attested ? "Mercado declarado por vos" : "Identidad pendiente"}</strong><span>Plan: {new Date(plan.generated_at).toLocaleString()}</span></div>
      {!plan.market_attested && <div className="advisor-notice">Completá y guardá la identidad del mercado en <strong>Mi personaje</strong> para empezar. La región US aún no acredita la correspondencia técnica de las capturas de Auctionator.</div>}
      {section === "character" && view?.updated_at && <p role="status">Perfil guardado · revisión {view.revision} · {new Date(view.updated_at).toLocaleString()}</p>}
      {section === "character" && <ProfileEditor key={view!.revision} p={p} save={save}/>}
      {section === "professions" && <><section className="advisor-panel"><h2>Recetas y cooldowns</h2><p>Registrá lo que ves en el juego: Mooncloth, bolsas, equipamiento y crafts de Enchanting. Cantidades y cooldowns dependen del parche.</p><RecipeEditor p={p} save={save}/></section><InventoryEditor key={`inventory-${view!.revision}`} p={p} save={save}/></>}
      {section === "consumables" && <><ConsumablesEditor key={`consumables-${view!.revision}`} p={p} save={save}/><section className="advisor-panel"><h2>Presupuesto de raid</h2><div className="advisor-metrics"><Metric title="Por sesión" value={plan.raid_cost_copper} empty="Faltan precios"/><Metric title="Por semana" value={plan.weekly_cost_copper} empty="Faltan precios"/></div><div className="advisor-table-wrap"><table><thead><tr><th>Consumible</th><th>Unidades / raid</th><th>Comprar</th><th>Materiales + crafter</th><th>Alternativa</th></tr></thead><tbody>{plan.consumables.map(c => <tr key={c.item_key}><td>{c.name}</td><td>{c.quantity}</td><td><Amount value={c.buy_copper}/></td><td><Amount value={c.craft_copper}/></td><td>{c.chosen}</td></tr>)}</tbody></table></div></section></>}
      {section === "farming" && <><section className="advisor-panel"><h2>Rutas para tu personaje</h2><p>Sin oro/h inventado. Tres sesiones comparables permiten calcular una media; lugar y parche deben constar en las notas.</p><div className="advisor-grid">{plan.farms.map(f => <article className="advisor-farm" key={f.id}><h3>{f.name}</h3><p>{f.difficulty} · {f.minutes} min</p><p>{f.expected_loot}</p><small>{f.patch_status}</small></article>)}</div><SessionEditor key={`session-${view!.revision}`} plan={plan} revision={view!.revision} refresh={refresh}/></section><section className="advisor-panel"><h2>Sesiones registradas ({plan.sessions.length})</h2>{plan.sessions.map(s => <details key={s.id}><summary>{new Date(s.ended_at).toLocaleString()} · {s.route_name} · {s.patch} · {s.minutes} min</summary><p>{s.notes}</p><p>Dinero: <Amount value={s.immediate_copper}/> · Vendedor realizado: <Amount value={s.vendor_copper}/> · Gastos: <Amount value={s.expenses_copper}/></p><code>{s.id}</code></details>)}</section></>}
      {section !== "character" && <section className="advisor-panel"><div className="advisor-section-heading"><div><p className="eyebrow">DECISIONES CON EVIDENCIA</p><h2>{section === "advisor" ? "Qué podés hacer hoy" : "Alternativas disponibles"}</h2></div>{section === "opportunities" && <label>Filtrar por actividad<select value={filter} onChange={e => setFilter(e.target.value)}><option value="">Todas</option>{Object.entries(moduleNames).map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></label>}</div><p>Cada alternativa usa tu capital y tu inventario por separado. No sumes los beneficios de varias operaciones sin recalcular.</p>{recommendations.length ? <div className="advisor-grid">{recommendations.map(r => <RecommendationCard key={r.id} r={r} plan={plan}/>)}</div> : <div className="advisor-empty">Todavía no hay una operación respaldada por tus datos. Registrá precios propios, recetas o sesiones para evaluarla.</div>}
        <details className="advisor-abstentions" open={!recommendations.length}><summary>Qué falta para recomendar ({plan.abstentions.filter(a => !module || a.module === module || a.module === "market").length})</summary>{plan.abstentions.filter(a => !module || a.module === module || a.module === "market").map((a, i) => <div key={i}><strong>{a.subject}</strong><p>{a.reason}</p></div>)}</details>
      </section>}
      {(section === "advisor" || section === "opportunities") && <section className="advisor-panel"><h2>Actualizar observaciones del mercado</h2><p>Ingresá precios unitarios que observaste personalmente en el juego. No pegues capturas protegidas ni recopiles páginas de terceros. Guardar vuelve a calcular el plan.</p>{view!.revision > 0 && plan.market_attested ? <ObservationEditor revision={view!.revision} refresh={refresh}/> : <p>Primero guardá el perfil con la identidad de mercado confirmada.</p>}<details><summary>Historial propio · {plan.quotes.length} observaciones</summary><p>Últimos 14 días. Mostrando las primeras 100; una venta propia nunca se sustituye por cantidad publicada.</p><div className="advisor-table-wrap"><table><thead><tr><th>Objeto</th><th>Tipo</th><th>Precio unitario</th><th>Cantidad</th><th>Observación</th><th>Referencia</th></tr></thead><tbody>{plan.quotes.slice(0, 100).map(q => <tr key={q.id}><td>{q.name}<small> #{q.item_key}</small></td><td>{q.kind === "listing" ? "Publicado" : q.kind === "own_sale" ? "Venta propia" : "Vendedor"}</td><td><Amount value={q.unit_price_copper}/></td><td>{q.quantity}</td><td>{new Date(q.observed_at).toLocaleString()}{q.kind === "listing" && Date.now() - Date.parse(q.observed_at) > 7200000 && " · Obsoleto"}</td><td>{q.reference}</td></tr>)}</tbody></table></div></details></section>}
      <details className="advisor-panel"><summary>Fuentes y límites del plan</summary>{sources?.sources.map(s => <div className="advisor-source" key={s.id}><strong>{s.url.startsWith("https://") ? <a href={s.url} target="_blank" rel="noreferrer">{s.name}</a> : s.name}</strong><p>{s.detail}</p></div>)}{plan.limitations.map(x => <p className="advisor-limit" key={x}>{x}</p>)}</details>
    </>}
  </main>;
}

function Amount({ value }: { value: string | null }) { return value === null ? <span>—</span> : <MoneyValue value={value} compact/>; }
function Metric({ title, value, empty = "Sin datos" }: { title: string; value: string | null; empty?: string }) { return <div className="advisor-metric"><span>{title}</span>{value === null ? <strong>{empty}</strong> : <Amount value={value}/>}</div>; }
function RecommendationCard({ r, plan }: { r: Recommendation; plan: AdvisorPlan }) {
  return <article className="advisor-recommendation"><div className="advisor-card-tag"><span>{moduleNames[r.module]}</span><span>Confianza {r.confidence === "medium" ? "media" : "baja"}</span></div><h3>{r.title}</h3><p>{r.action}</p><div className="advisor-card-values"><Metric title={r.module === "consumables" ? "Gasto estimado" : "Neto estimado · condicionado"} value={r.net_copper}/><Metric title="Capital requerido" value={r.capital_copper}/></div>{r.roi_bps !== null && <p>ROI sobre capital nuevo: {`${BigInt(r.roi_bps) / 100n}.${String(BigInt(r.roi_bps) % 100n).padStart(2, "0")}`}%</p>}<p className="advisor-risk">{r.risk}</p><details><summary>Ver cálculo y datos utilizados</summary>{r.calculation.map(x => <p key={x}>{x}</p>)}{r.evidence.map(e => <div className="advisor-evidence" key={e.id}><strong>#{e.item_key}</strong> · <Amount value={e.price_copper}/> × {e.quantity}<p>{new Date(e.observed_at).toLocaleString()} · {e.source} · {e.reference}</p><small>{e.id}</small></div>)}{(r.session_ids ?? []).map(id => <p key={id}>Sesión {id}: {plan.sessions.find(s => s.id === id)?.notes}</p>)}</details></article>;
}

function ProfileEditor({ p, save }: { p: Profile; save: Save }) {
  return <section className="advisor-panel"><h2>Tu mago y tus límites</h2><p>Profesiones, reserva de 100g, límite de 50g, 2 raids y 60 min son valores iniciales editables. Los niveles de profesión quedan vacíos hasta que los informes.</p><Editor label="Guardar personaje" submit={async d => save({ ...p,
    character_name: field(d, "name"), character_class: field(d, "class"), race: field(d, "race"), level: num(d, "level"),
    faction: field(d, "faction") as Profile["faction"], primary_spec: field(d, "primary"), farming_spec: field(d, "frost"), mount_percent: num(d, "mount"),
    gold_copper: money(d, "gold"), reserve_copper: money(d, "reserve"), operation_cap_copper: money(d, "cap"), deposit_budget_copper: money(d, "deposit"),
    auction_cut_bps: num(d, "cut"), raids_per_week: num(d, "raids"), farming_minutes: num(d, "minutes"), goal: field(d, "goal"), goal_copper: field(d, "target") ? money(d, "target") : null,
    market: { region: field(d, "region") as "US", ruleset: field(d, "ruleset") as "PvP", house: field(d, "house") as "Horde", economy_id: field(d, "economy"), reference: field(d, "market-ref"), attested: d.has("attested") },
    professions: p.professions.map((x, i) => ({ ...x, level: field(d, `skill-${i}`) ? num(d, `skill-${i}`) : null })),
  })}>
    <div className="advisor-fields"><Text name="name" label="Nombre del personaje" value={p.character_name}/><Text name="class" label="Clase" value={p.character_class}/><Text name="race" label="Raza" value={p.race}/><Text name="level" label="Nivel" value={p.level} type="number" min={1} max={60}/><label>Facción<select name="faction" defaultValue={p.faction}><option>Horde</option><option>Alliance</option></select></label><Text name="primary" label="Especialización principal" value={p.primary_spec}/><Text name="frost" label="Especialización para farming" value={p.farming_spec}/><label>Montura<select name="mount" defaultValue={p.mount_percent}><option value={0}>Sin montura</option><option value={60}>60%</option><option value={100}>100% · épica</option></select></label></div>
    <h3>Economía personal</h3><div className="advisor-fields"><Gold name="gold" label="Oro disponible" value={p.gold_copper}/><Gold name="reserve" label="Reserva mínima" value={p.reserve_copper}/><Gold name="cap" label="Máximo por operación" value={p.operation_cap_copper}/><Gold name="deposit" label="Depósito perdido previsto por lote" value={p.deposit_budget_copper}/><Text name="cut" label="Comisión AH en puntos básicos (500 = 5%)" value={p.auction_cut_bps} type="number" min={0} max={3000}/><Text name="raids" label="Raids por semana" value={p.raids_per_week} type="number" min={0} max={14}/><Text name="minutes" label="Minutos disponibles para farming" value={p.farming_minutes} type="number" min={0} max={1440}/><Text name="goal" label="Objetivo" value={p.goal}/><Gold name="target" label="Capital objetivo" value={p.goal_copper ?? ""} required={false}/></div>
    <h3>Profesiones</h3><div className="advisor-fields">{p.professions.map((x, i) => <Text key={x.name} name={`skill-${i}`} label={`Nivel de ${x.name}`} value={x.level ?? ""} type="number" min={1} max={600} required={false}/>)}</div>
    <h3>Identidad de tu mercado</h3><p>Esto registra tu declaración para observaciones manuales. No valida ni autoriza la importación de Auctionator.</p><div className="advisor-fields"><label>Región declarada<select name="region" defaultValue={p.market.region}>{["US", "EU", "KR", "TW"].map(x => <option key={x}>{x}</option>)}</select></label><label>Ruleset<select name="ruleset" defaultValue={p.market.ruleset}>{["PvP", "Normal", "RP", "RP-PvP"].map(x => <option key={x}>{x}</option>)}</select></label><label>Casa de subastas<select name="house" defaultValue={p.market.house}>{["Horde", "Alliance", "Neutral"].map(x => <option key={x}>{x}</option>)}</select></label><Text name="economy" label="Identificador de economía propia (sin espacios)" value={p.market.economy_id} required={false}/><Text name="market-ref" label="Referencia de cómo comprobaste el mercado" value={p.market.reference} required={false}/></div><Check name="attested" checked={p.market.attested}>He comprobado región, ruleset y casa para mis observaciones propias.</Check>
  </Editor></section>;
}

function InventoryEditor({ p, save }: { p: Profile; save: Save }) {
  return <section className="advisor-panel"><h2>Materiales e inventario</h2><Editor label="Guardar inventario" submit={async d => save({ ...p, inventory: materials(field(d, "inventory")) })}><label>Un objeto por línea: ID cantidad<textarea name="inventory" rows={5} defaultValue={p.inventory.map(x => `${x.item_key} ${x.quantity}`).join("\n")} placeholder="ID cantidad"/></label><p>Conservá la variante completa del ID. Una línea ausente equivale a no registrar stock.</p></Editor></section>;
}

function RecipeEditor({ p, save }: { p: Profile; save: Save }) {
  const [selected, setSelected] = useState("");
  const r = p.recipes.find(x => x.id === selected);
  return <><label>Editar receta<select value={selected} onChange={e => setSelected(e.target.value)}><option value="">Añadir receta</option>{p.recipes.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label><Editor key={`${selected}:${JSON.stringify(r)}`} label={r ? "Guardar receta" : "Añadir receta"} submit={async d => {
    const recipe: AdvisorRecipe = { id: r?.id ?? crypto.randomUUID(), name: field(d, "recipe-name"), profession: field(d, "profession"), skill_required: num(d, "skill"), output_item: field(d, "output"), output_quantity: num(d, "yield"), materials: materials(field(d, "materials")), known: d.has("known"), confirmed_in_game: d.has("confirmed"), reference: field(d, "recipe-ref"), cooldown_hours: num(d, "cooldown"), ready_at: field(d, "ready") ? new Date(field(d, "ready")).toISOString() : null, service_fee_copper: money(d, "service") };
    await save({ ...p, recipes: [...p.recipes.filter(x => x.id !== recipe.id), recipe] }); setSelected(recipe.id);
  }}><div className="advisor-fields"><Text name="recipe-name" label="Nombre de la receta" value={r?.name}/><Text name="profession" label="Profesión (Tailoring / Enchanting / Alchemy…)" value={r?.profession ?? "Tailoring"}/><Text name="skill" label="Nivel requerido" type="number" min={1} max={600} value={r?.skill_required ?? 1}/><Text name="output" label="ID del producto y variante" value={r?.output_item}/><Text name="yield" label="Unidades por lote" type="number" min={1} max={1000000} value={r?.output_quantity ?? 1}/><Text name="cooldown" label="Cooldown en horas (0 si no tiene)" type="number" min={0} max={720} value={r?.cooldown_hours ?? 0}/><Text name="ready" label="Disponible desde (hora local)" type="datetime-local" required={false} value={r?.ready_at ? localTime(r.ready_at) : ""}/><Gold name="service" label="Servicio de crafter por lote" value={r?.service_fee_copper ?? "0"}/><Text name="recipe-ref" label="Referencia de receta y parche comprobados" value={r?.reference}/></div><label>Materiales · una línea por ID y cantidad<textarea name="materials" required rows={4} defaultValue={r?.materials.map(x => `${x.item_key} ${x.quantity}`).join("\n")}/></label><Check name="known" checked={r?.known}>Mi personaje conoce esta receta.</Check><Check name="confirmed" checked={r?.confirmed_in_game}>He comprobado materiales, rendimiento y cooldown en Forever.</Check></Editor>{r && <button type="button" onClick={() => { save({ ...p, recipes: p.recipes.filter(x => x.id !== r.id) }).then(() => setSelected("")).catch(e => window.alert(e.message)); }}>Quitar esta receta del perfil</button>}</>;
}

function ConsumablesEditor({ p, save }: { p: Profile; save: Save }) {
  return <section className="advisor-panel"><h2>Tu lista para raids</h2><p>Podés registrar flasks, pociones, comida y reactivos. La reserva compara el coste de una semana completa, sin suponer horarios favorables.</p>{p.consumables.map(c => <div className="advisor-list-row" key={c.item_key}><span>{c.name} · #{c.item_key} · {c.per_raid} por raid</span><button onClick={() => { save({ ...p, consumables: p.consumables.filter(x => x.item_key !== c.item_key) }).catch(e => window.alert(e.message)); }}>Quitar {c.name}</button></div>)}<Editor label="Guardar consumible" submit={async d => { const item_key = field(d, "consumable-id"); await save({ ...p, consumables: [...p.consumables.filter(x => x.item_key !== item_key), { item_key, name: field(d, "consumable-name"), per_raid: num(d, "per-raid"), recipe_id: field(d, "consumable-recipe") || null }] }); }}><div className="advisor-fields"><Text name="consumable-id" label="ID del consumible"/><Text name="consumable-name" label="Nombre del consumible"/><Text name="per-raid" label="Unidades por raid" type="number" min={1} max={1000000} value={1}/><label>Receta para comparar contratación<select name="consumable-recipe"><option value="">Sin receta</option>{p.recipes.map(r => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label></div></Editor></section>;
}

function ObservationEditor({ revision, refresh }: { revision: number; refresh: () => void }) {
  const [id, setId] = useState(() => crypto.randomUUID());
  return <Editor label="Registrar precio propio" submit={async d => { if (!d.has("own")) throw new Error("Confirmá que es una observación propia en el juego."); await advisorApi.observe({ id, expected_revision: revision, item_key: field(d, "item"), name: field(d, "item-name"), unit_price_copper: money(d, "price"), quantity: num(d, "quantity"), kind: field(d, "kind") as "listing", observed_at: new Date(field(d, "observed")).toISOString(), reference: field(d, "reference"), own_observation: true }); setId(crypto.randomUUID()); refresh(); }}><div className="advisor-fields"><Text name="item" label="ID del objeto y variante"/><Text name="item-name" label="Nombre del objeto"/><Gold name="price" label="Precio por unidad"/><Text name="quantity" label="Cantidad observada (no ventas estimadas)" type="number" min={1} max={1000000} value={1}/><label>Tipo de evidencia<select name="kind"><option value="listing">Precio publicado en AH</option><option value="own_sale">Venta propia completada · precio bruto</option><option value="vendor">Precio que paga el vendedor</option></select></label><Text name="observed" label="Fecha de observación (hora local)" type="datetime-local" value={localTime()}/><Text name="reference" label="Referencia propia (qué y dónde comprobaste)"/></div><Check name="own">Lo observé personalmente en el juego; no es un precio simulado ni copiado de una captura protegida.</Check></Editor>;
}

function SessionEditor({ plan, revision, refresh }: { plan: AdvisorPlan; revision: number; refresh: () => void }) {
  const [id, setId] = useState(() => crypto.randomUUID());
  if (!plan.market_attested || !plan.farms.length) return <p>Confirmá el mercado y revisá el tiempo disponible para registrar sesiones.</p>;
  return <Editor label="Registrar sesión real" submit={async d => { await advisorApi.session({ id, expected_revision: revision, farm_id: field(d, "farm"), route_name: field(d, "route-name"), patch: field(d, "patch"), ended_at: new Date(field(d, "ended")).toISOString(), minutes: num(d, "duration"), immediate_copper: money(d, "immediate"), vendor_copper: money(d, "vendor"), expenses_copper: money(d, "expenses"), loot: materials(field(d, "loot")), notes: field(d, "notes") }); setId(crypto.randomUUID()); refresh(); }}><div className="advisor-fields"><label>Recorrido<select name="farm">{plan.farms.map(f => <option value={f.id} key={f.id}>{f.name}</option>)}</select></label><Text name="route-name" label="Nombre estable de tu ruta"/><Text name="patch" label="Parche o build de Forever"/><Text name="ended" label="Fin de la sesión (hora local)" type="datetime-local" value={localTime()}/><Text name="duration" label="Duración en minutos" type="number" min={1} max={1440} value={30}/><Gold name="immediate" label="Dinero saqueado"/><Gold name="vendor" label="Dinero ya obtenido del vendedor"/><Gold name="expenses" label="Gastos (reparar, viajar, consumibles)"/></div><label>Loot que sigue SIN vender · ID cantidad<textarea name="loot" rows={3}/></label><Text name="notes" label="Lugar exacto, parche, dificultad y notas"/></Editor>;
}
