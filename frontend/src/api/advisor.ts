import { assertResponse } from "./contracts";
import type { AdvisorPlan, AdvisorProfile, AdvisorSources, FarmSession, ManualObservation, ProfileView } from "./generated";

const base = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000").replace(/\/+$/, "");
type Schema = "ProfileView" | "AdvisorPlan" | "AdvisorSources" | "AdvisorQuote" | "SessionView" | "TradingPlan" | "DepthQuote" | "SnapshotView" | "TradingOperations" | "TradingOperation" | "HybridSourceStatus";
export async function request<T>(path: string, schema: Schema, body?: unknown, signal?: AbortSignal, milliseconds=15000): Promise<T> {
  const controller = new AbortController();
  const abort = () => controller.abort();
  signal?.addEventListener("abort", abort, { once: true });
  if (signal?.aborted) abort();
  const timer = setTimeout(abort, milliseconds);
  try {
    const response = await fetch(`${base}/advisor/${path}`, {
      method: body === undefined ? "GET" : "POST", signal: controller.signal,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data: unknown = await response.json();
    if (!response.ok) {
      const detail = (data as { detail?: unknown }).detail;
      throw new Error(typeof detail === "string" ? detail : response.status === 422 ? "Revisá los campos: cantidades enteras, precios positivos y fechas con zona horaria." : `Error HTTP ${response.status}.`);
    }
    assertResponse(data, schema);
    return data as T;
  } catch (error) {
    if (signal?.aborted) throw error;
    if (error instanceof TypeError || (error instanceof DOMException && error.name === "AbortError")) throw new Error("No se pudo conectar con FastAPI. Comprobá el servidor y volvé a intentar.");
    throw error;
  } finally { clearTimeout(timer); signal?.removeEventListener("abort", abort); }
}
export const advisorApi = {
  profile: (signal?: AbortSignal) => request<ProfileView>("profile", "ProfileView", undefined, signal),
  plan: (signal?: AbortSignal) => request<AdvisorPlan>("plan", "AdvisorPlan", undefined, signal),
  sources: (signal?: AbortSignal) => request<AdvisorSources>("sources", "AdvisorSources", undefined, signal),
  save: (revision: number, profile: AdvisorProfile) => request<ProfileView>("profile", "ProfileView", { expected_revision: revision, profile }),
  observe: (body: ManualObservation) => request("observations", "AdvisorQuote", body),
  session: (body: FarmSession) => request("sessions", "SessionView", body),
};
