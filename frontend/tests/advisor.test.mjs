import test, { afterEach } from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { join } from "node:path";
const require = createRequire(import.meta.url);
const { JSDOM } = require("jsdom");
const dom = new JSDOM("<!doctype html><html><body></body></html>", { url: "http://localhost:5173/", pretendToBeVisual:true });
for (const name of ["window", "document", "HTMLElement", "HTMLInputElement", "Event", "MouseEvent", "FormData"]) globalThis[name] = name === "window" ? dom.window : dom.window[name];
Object.defineProperty(globalThis, "navigator", { configurable:true, value:dom.window.navigator });
globalThis.IS_REACT_ACT_ENVIRONMENT=true;
const React=require("react"), { act }=React, { createRoot }=require("react-dom/client");
const { App }=require(join(process.env.TEST_BUILD_DIR,"App.cjs"));
const { goldToCopper, copperToGold, materials }=require(join(process.env.TEST_BUILD_DIR,"features/advisor/money.js"));
const { assertResponse }=require(join(process.env.TEST_BUILD_DIR,"api/contracts.js"));
const json=(x,status=200)=>new Response(JSON.stringify(x),{ status,headers:{"Content-Type":"application/json"} });
let root, calls=[], view, plan, advanced, hybrid, operations, fail=false;
function fixtures() {
  view={ revision:0,updated_at:null,profile:{character_name:"Mi mago", character_class:"Mage",race:"Orc",level:60,faction:"Horde",primary_spec:"Arcane/Fire",farming_spec:"Frost",mount_percent:60,
    market:{region:"US",ruleset:"PvP",house:"Horde",economy_id:"",attested:false,reference:""},gold_copper:"4000000",reserve_copper:"1000000",operation_cap_copper:"500000",auction_cut_bps:500,deposit_budget_copper:"0",raids_per_week:2,farming_minutes:60,goal:"Consumibles y montura épica",goal_copper:null,professions:[{name:"Tailoring",level:null},{name:"Enchanting",level:null}],inventory:[],recipes:[],consumables:[] } };
  plan={engine_version:"gold-advisor-v1",generated_at:new Date().toISOString(),profile_revision:0,market_key:"US|PvP|Horde|",market_attested:false,spendable_copper:"3000000",recommended_reserve_copper:"1000000",raid_cost_copper:null,weekly_cost_copper:null,goal_remaining_copper:null,recommendations:[],abstentions:[{module:"market",subject:"Identidad económica",reason:"Confirmar mercado primero"}],consumables:[],quotes:[],sessions:[],farms:[],limitations:["No hay acciones automáticas dentro del juego."]};
  calls=[];fail=false;advanced=undefined;operations=[];
}
globalThis.fetch=async(url, options={})=>{
  calls.push([String(url),options]);
  if (fail) return json({detail:"PostgreSQL no disponible"},503);
  if(String(url).endsWith("/profile")) {
    if(options.method==="POST") { const body=JSON.parse(options.body); view={revision:view.revision+1,updated_at:new Date().toISOString(),profile:body.profile}; plan.profile_revision=view.revision; plan.market_attested=body.profile.market.attested; }
    return json(view);
  }
  if(String(url).endsWith("/plan"))return json(plan);
  if(String(url).endsWith("/advanced-plan"))return json(advanced);
  if(String(url).endsWith("/hybrid-status"))return json(hybrid);
  if(String(url).endsWith("/operations"))return json({operations});
  if(String(url).endsWith("/operations/reserve")) { advanced={...advanced,selected:[],selected_capital_copper:"0",estimated_net_copper:"0"}; return json({operations:[]}); }
  if(String(url).endsWith("/sources"))return json({sources:[]});
  if(String(url).endsWith("/observations")){const body=JSON.parse(options.body);return json({...body,market_key:plan.market_key,received_at:new Date().toISOString(),source:"manual_in_game",expected_revision:undefined,own_observation:undefined});}
  throw new Error(`Unexpected URL ${url}`);
};
async function mount(hash="",prepare=()=>{}) {fixtures();prepare();window.history.replaceState(null,"",hash||"/"); const c=document.createElement("div");document.body.append(c);root=createRoot(c);await act(async()=>root.render(React.createElement(App)));}
async function tick(){await act(async()=>{await new Promise(r=>setTimeout(r,0));});}
async function click(text){const b=[...document.querySelectorAll("button")].find(b=>b.textContent===text);assert.ok(b,text);await act(async()=>b.click());await tick();}
afterEach(async()=>{if(root)await act(async()=>root.unmount());root=undefined;document.body.innerHTML="";});

test("gold input converts without floating point, including int64 maximum",()=>{
  assert.equal(goldToCopper("400"),"4000000");assert.equal(goldToCopper("0,0001"),"1");
  assert.equal(goldToCopper("922337203685477.5807"),"9223372036854775807");
  assert.equal(copperToGold("9223372036854775807"),"922337203685477.5807");
  for(const v of ["1e3","0.00001","-1","Infinity","922337203685477.5808"])assert.throws(()=>goldToCopper(v));
});
test("material input preserves variants and rejects fractional quantities",()=>{
  assert.deepEqual(materials("g:123:15 4\n456 1"),[{item_key:"g:123:15",quantity:4},{item_key:"456",quantity:1}]);assert.throws(()=>materials("123 0.5"));
});
test("default screen opens Gold Advisor with truthful abstention and eight sections",async()=>{
  await mount();assert.match(document.body.textContent,/Tu plan económico de hoy/);assert.match(document.body.textContent,/Identidad pendiente/);
  assert.equal(document.querySelectorAll(".view-nav button").length,8);assert.match(document.body.textContent,/Todavía no hay una operación/);
  assert.ok(calls.every(([url])=>url.includes("/advisor/")));
});
test("character form persists exact gold and leaves identity unverified",async()=>{
  await mount("#character");const gold=document.querySelector('input[name="gold"]');gold.value="400.0001";
  await act(async()=>document.querySelector("form").dispatchEvent(new Event("submit",{bubbles:true,cancelable:true})));await tick();
  const posted=calls.find(([url,o])=>url.endsWith("/profile")&&o.method==="POST");assert.ok(posted);const data=JSON.parse(posted[1].body);
  assert.equal(data.profile.gold_copper,"4000001");assert.equal(data.profile.market.attested,false);assert.equal(data.expected_revision,0);
});
test("navigation exposes recipe and consumption editors without fabricated market data",async()=>{
  await mount();await click("Profesiones");assert.ok(document.querySelector('textarea[name="materials"]'));assert.ok(document.querySelector('input[name="cooldown"]'));
  await click("Consumibles");assert.ok(document.querySelector('input[name="per-raid"]'));assert.match(document.body.textContent,/Faltan precios/);
});
test("connection failure removes calculations and supports retry",async()=>{
  await mount();fail=true;await click("Actualizar datos y plan");assert.match(document.querySelector('[role="alert"]').textContent,/PostgreSQL no disponible/);assert.equal(document.querySelectorAll(".advisor-metric").length,0);
  fail=false;await click("Reintentar conexión");assert.ok(document.querySelectorAll(".advisor-metric").length>0);
});
test("response contracts reject numeric copper and malformed timestamps",()=>{
  fixtures();assertResponse(plan,"AdvisorPlan");assert.throws(()=>assertResponse({...plan,spendable_copper:4000000},"AdvisorPlan"));assert.throws(()=>assertResponse({...plan,generated_at:"yesterday"},"AdvisorPlan"));
});
test("opportunity cards expose conditional net, exact ROI, calculation and dated evidence",async()=>{
  await mount();plan.market_attested=true;
  plan.recommendations=[{id:"fixture-card",module:"crafting",title:"Synthetic validation craft",action:"Evaluar un lote",confidence:"low",risk:"Venta no garantizada",capital_copper:"30000",net_copper:"65000",roi_bps:"21666",calculation:["100000 - 5000 - 30000 = 65000 copper"],evidence:[{id:"fixture-evidence",item_key:"101",price_copper:"10000",quantity:3,observed_at:new Date().toISOString(),reference:"synthetic test only",source:"manual_in_game"}],session_ids:[],conditional:true}];
  await click("Actualizar datos y plan");const card=document.querySelector(".advisor-recommendation");assert.ok(card);assert.match(card.textContent,/Synthetic validation craft/);assert.match(card.textContent,/216.66%/);assert.match(card.textContent,/Venta no garantizada/);
  const summary=card.querySelector("summary");await act(async()=>summary.click());assert.match(card.textContent,/65000 copper/);assert.match(card.textContent,/synthetic test only/);assert.ok(card.querySelector('[aria-label="6 oro, 50 plata"]'));
});

function official() {
  const at=new Date().toISOString();view.revision=2;plan.profile_revision=2;
  view.profile.market={...view.profile.market,auction_house_id:113,api_ruleset_id:1,economy_id:"blizzard-forever-us-house-113",attested:true,reference:"synthetic user comparison",selection_evidence:{selected_at:at,basis:"explicit_user_in_game_comparison",confidence:"high_operational",compared_materials:4,maximum_difference_bps:200,statement:"synthetic user comparison",limitations:["No prueba de identidad histórica de Auctionator"]}};
  advanced={engine_version:"gold-advisor-depth-v2",generated_at:at,profile_revision:2,snapshot:{id:"fixture-official",market_key:"fixture",listing_as_of:at,commodity_as_of:at,received_at:at,namespace:"dynamic-forever-us",house_id:113,content_hash:"fixture",item_count:2,listing_count:10,stale:false,primary_source:"blizzard_forever",depth_available:true},budget_copper:"3000000",committed_copper:"0",selected_capital_copper:"0",unallocated_copper:"3000000",estimated_net_copper:"0",selected:[],ranking:[],warnings:[],abstentions:["Cargar recetas conocidas y niveles en Profesiones"],optimization:"Heurística marginal",source_comparisons:[],source_notes:[]};
  hybrid={periodic_enabled:true,refresh_seconds:1800,official_retention_days:14,last_attempt:at,last_success:at,updater_status:"ready",persisted_native_launch_states:0,reviewed_binding_count:0,notes:["El mínimo m no tiene fecha efectiva de scan. No usar mtime como scan."]};
}
test("selected market displays hybrid status and abstains until the user loads recipes",async()=>{
  await mount("#advisor",official);await tick();
  assert.match(document.body.textContent,/casa 113/);assert.match(document.body.textContent,/cada 30 minutos/);
  assert.match(document.body.textContent,/No usar mtime como scan/);assert.match(document.body.textContent,/Cargar recetas conocidas/);
  assert.match(document.body.textContent,/Sin operaciones ejecutables/);
  assert.equal(document.querySelectorAll(".advisor-recommendation").length,0);
});
test("advanced shopping plan reserves only the feasible selection with exact snapshot and revision",async()=>{
  await mount("#advisor",()=>{official();const a={id:"fixture-action",strategy:"craft",exit_method:"auction",recipe_id:"fixture-recipe",title:"Synthetic funded craft",output_item:"100",output_quantity:1,capital_copper:"3000",economic_cost_copper:"3000",estimated_net_copper:"16000",roi_bps:"53333",maximum_input_cost_copper:"17272",purchases:[{item_key:"101",needed_quantity:3,purchase_quantity:3,inventory_quantity:0,cost_copper:"3000",average_unit_copper:"1000",maximum_unit_copper:"5757",auction_ids:[],price_levels:["3 × 1000 copper/unidad"]}],inventory_used:[],market_used:[{item_key:"101",quantity:3}],exits:[],liquidity:"rotación desconocida",historical_sale_units:0,executable:true,warnings:["Venta no garantizada"],calculation:["19000 - 3000 = 16000 copper"],snapshot_id:"fixture-official",valuation_sources:["101: blizzard_forever; fixture-only"]};advanced.selected=[a];advanced.ranking=[a];advanced.selected_capital_copper="3000";advanced.estimated_net_copper="16000";});
  await tick();assert.match(document.body.textContent,/Plan financiable · 1 operaciones/);assert.match(document.body.textContent,/Fuentes de valoración: Blizzard Forever/);
  await click("Reservar estas operaciones");
  const [,options]=calls.find(([url])=>url.endsWith("/operations/reserve"));const body=JSON.parse(options.body);
  assert.equal(body.expected_revision,2);assert.equal(body.snapshot_id,"fixture-official");assert.deepEqual(body.action_ids,["fixture-action"]);
  assert.match(document.body.textContent,/Plan reservado internamente/);
});
