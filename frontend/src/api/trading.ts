import { request } from "./advisor";
import type { TradingPlan, SnapshotView, DepthQuote, TradingOperations, TradingOperation, SettleOperation, HybridSourceStatus } from "./generated";
export const tradingApi={
  hybrid:(signal?:AbortSignal)=>request<HybridSourceStatus>("hybrid-status","HybridSourceStatus",undefined,signal),
  plan:(signal?:AbortSignal)=>request<TradingPlan>("advanced-plan","TradingPlan",undefined,signal),
  refresh:(revision:number)=>request<SnapshotView>("market/refresh","SnapshotView",{expected_revision:revision},undefined,90000),
  depth:(key:string,quantity:number)=>request<DepthQuote>(`depth?${new URLSearchParams({item_key:key,quantity:String(quantity)})}`,"DepthQuote"),
  operations:(signal?:AbortSignal)=>request<TradingOperations>("operations","TradingOperations",undefined,signal),
  reserve:(requestId:string,revision:number,snapshotId:string,ids:string[])=>request<TradingOperations>("operations/reserve","TradingOperations",{request_id:requestId,expected_revision:revision,snapshot_id:snapshotId,action_ids:ids}),
  settle:(id:string,body:SettleOperation)=>request<TradingOperation>(`operations/${id}/result`,"TradingOperation",body),
};
