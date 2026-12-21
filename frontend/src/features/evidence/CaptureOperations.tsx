import { useEffect, useState } from "react";
import { apiBaseUrl } from "../../api/backend";
import { MoneyValue } from "../../components/MoneyValue";
import { useResource } from "../market/useResource";

type Health = { health: string; heartbeat_at: string | null; last_success_at: string | null;
  last_error: string | null; capture_count: number; economic_state_count: number;
  latest_item_count: number; latest_native_fact_count: number; last_capture_at: string | null };
type Capture = { capture_id: string; acquired_at: string; item_count: number; native_fact_count: number; simulated: boolean };
type LocalItem = { item_key: string; external_item_id: string; native_label: string; last_minimum: string | null;
  previous_minimum?: string | null; change_copper?: string | null;
  observations: { bucket: number; field: string; value: string }[] };
type ItemPage = { items: LocalItem[]; has_more: boolean; total: number; simulated: boolean; oversized_price_facts: number; equivalent_state?: boolean };
const stamp = (value: string | null) => value ? new Date(value).toLocaleString("es-AR") : "Sin registro";
const labels: Record<string, string> = { watching: "Captura activa", starting: "Iniciando captura", degraded: "Captura con errores",
  stale: "Sin latido: el recolector dejó de responder", stopped: "Captura detenida", failed: "Recolector falló", not_started: "Captura sin iniciar" };
async function get<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await fetch(`${apiBaseUrl}/capture/${path}`, { signal });
  if (!response.ok) throw new Error("Captura local no disponible");
  return response.json() as Promise<T>;
}

export function CaptureOperations() {
  const [tick, setTick] = useState(0);
  const [open, setOpen] = useState(false);
  const [capture, setCapture] = useState("");
  const [baseline, setBaseline] = useState("");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [lastStatus, setLastStatus] = useState<Health | null>(null);
  useEffect(() => { const timer = setInterval(() => setTick(n => n+1), 5000); return () => clearInterval(timer); }, []);
  const status = useResource(`capture:status:${tick}`, signal => get<Health>("status", signal));
  useEffect(() => { if (status.status === "success") setLastStatus(status.data); }, [status]);
  const captures = useResource(open ? `capture:list:${lastStatus?.capture_count ?? 0}` : null,
    signal => get<{items: Capture[]; total: number}>("captures", signal));
  const rows = useResource(open && capture ? `capture:items:${capture}:${baseline}:${search}:${offset}` : null,
    signal => get<ItemPage>(`items?capture_id=${capture}&search=${search}&offset=${offset}${baseline ? `&baseline_id=${baseline}` : ""}`, signal));
  const data = status.status === "error" ? null : lastStatus;
  return <section className="panel capture-operations" aria-label="Captura automática">
    <div className="panel-heading"><h2>Captura automática</h2><button onClick={() => setTick(n => n+1)}>Actualizar estado</button></div>
    {data ? <>
      <p role="status"><strong>{labels[data.health] ?? "Estado desconocido"}</strong>{data.last_error && <> · Código: {data.last_error}</>}</p>
      <p>{data.capture_count} capturas archivadas · {data.economic_state_count} estados nativos distintos · {data.latest_item_count} ítems / {data.latest_native_fact_count} hechos en la última captura.</p>
      <p>Último latido: {stamp(data.heartbeat_at)} · Última comprobación válida: {stamp(data.last_success_at)} · Última adquisición: {stamp(data.last_capture_at)}.</p>
    </> : <p role="status">{status.status === "error" ? "No se puede verificar la captura local. Revisá el recolector y la API." : "Comprobando captura…"}</p>}
    <p className="evidence-warning">Capturas locales sin clasificación económica verificada. La importación SQL está pendiente de contexto, separación de fases y límites numéricos. WoW debe guardar a disco mediante /reload o salida normal.</p>
    <details open={open} onToggle={e => setOpen(e.currentTarget.open)}><summary>Inspeccionar precios e historial del archivo local</summary>
      <p>Puede contener datos heredados de estrés. No representa un dataset launch verificado. Los índices nativos no son fechas civiles; adquisición no es hora del scan. Compará capturas seleccionándolas por hash. Estados con el mismo hash económico no aportan evolución nueva.</p>
      {captures.status === "error" && <p role="alert">No se pudo verificar el archivo de capturas.</p>}
      {captures.status === "success" && <label>Captura local<select value={capture} onChange={e => { setCapture(e.target.value); setOffset(0); }}>
        <option value="">Elegir captura</option>{captures.data.items.map(c => <option key={c.capture_id} value={c.capture_id}>{c.simulated ? "SIMULADO" : "Origen local · sin clasificar"} · {stamp(c.acquired_at)} · {c.capture_id.slice(0,12)} · {c.item_count} ítems</option>)}
      </select>{captures.data.total > 50 && <span>Se muestran las 50 adquisiciones más recientes.</span>}</label>}
      {capture && captures.status === "success" && <label>Comparar con otra copia<select value={baseline} onChange={e => setBaseline(e.target.value)}><option value="">Sin comparación</option>{captures.data.items.filter(c => c.capture_id !== capture).map(c => <option key={c.capture_id} value={c.capture_id}>{c.capture_id.slice(0,12)} · adquirido {stamp(c.acquired_at)}</option>)}</select></label>}
      {capture && <label>Buscar por ID<input type="search" value={search} onChange={e => { setSearch(e.target.value.replace(/[^0-9]/g, "").slice(0,20)); setOffset(0); }}/></label>}
      {rows.status === "error" && <p role="alert">No se pudieron verificar los precios de esta captura.</p>}
      {rows.status === "loading" && <p>Cargando precios locales…</p>}
      {rows.status === "success" && <>
        <p>{rows.data.simulated ? "DATOS SIMULADOS" : "Datos locales sin marcador de simulación · pendientes de clasificación"} · {rows.data.total} ítems visibles · {rows.data.oversized_price_facts} precios fuera del rango SQL. Valores originales conservados.</p>
        <p>Evolución temporal entre scans: sin contexto y reloj verificados no se calcula tendencia. La comparación opcional muestra sólo diferencias del mínimo sin fecha entre archivos del mismo origen. {rows.data.equivalent_state && "Ambos archivos contienen el mismo estado nativo; no hay evolución nueva."}</p>
        <div className="capture-table-scroll"><table className="capture-table"><thead><tr><th>Ítem / etiqueta nativa</th><th>Último mínimo sin fecha</th><th>Historial guardado</th></tr></thead><tbody>
          {rows.data.items.map(item => <tr key={`${item.native_label}:${item.item_key}`}><td>Item {item.external_item_id}<br/>{item.item_key} · {item.native_label}</td>
            <td>{item.last_minimum === null ? "Sin dato" : <MoneyValue value={item.last_minimum} compact/>}{baseline && <div>Cambio frente a la copia: {item.change_copper == null ? "Sin datos comparables" : <MoneyValue value={item.change_copper} compact/>}</div>}</td>
            <td><details><summary>{item.observations.length} hechos por índice</summary><ul>{item.observations.map(o => <li key={`${o.bucket}:${o.field}`}>Índice {o.bucket} · {o.field === "a" ? "disponibilidad máxima" : o.field === "l" ? "mínimo guardado" : "mayor mínimo guardado"}: {o.field === "a" ? `${o.value} unidades` : <MoneyValue value={o.value} compact/>}</li>)}</ul></details></td></tr>)}
        </tbody></table></div>
        {!rows.data.items.length && <p>Sin ítems para este ID.</p>}
        <nav className="evidence-pages" aria-label="Precios locales"><button disabled={!offset} onClick={() => setOffset(n => Math.max(0,n-50))}>Anteriores</button><span>Página {offset/50+1}</span><button disabled={!rows.data.has_more} onClick={() => setOffset(n => n+50)}>Siguientes</button></nav>
      </>}
    </details>
  </section>;
}
