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
let root, calls=[], view, plan, fail=false;
function fixtures() {
  view={ revision:0,updated_at:null,profile:{character_name:"Mi mago", character_class:"Mage",race:"Orc",level:60,faction:"Horde",primary_spec:"Arcane/Fire",farming_spec:"Frost",mount_percent:60,
    market:{region:"US",ruleset:"PvP",house:"Horde",economy_id:"",attested:false,reference:""},gold_copper:"4000000",reserve_copper:"1000000",operation_cap_copper:"500000",auction_cut_bps:500,deposit_budget_copper:"0",raids_per_week:2,farming_minutes:60,goal:"Consumibles y montura épica",goal_copper:null,professions:[{name:"Tailoring",level:null},{name:"Enchanting",level:null}],inventory:[],recipes:[],consumables:[] } };
  plan={engine_version:"gold-advisor-v1",generated_at:new Date().toISOString(),profile_revision:0,market_key:"US|PvP|Horde|",market_attested:false,spendable_copper:"3000000",recommended_reserve_copper:"1000000",raid_cost_copper:null,weekly_cost_copper:null,goal_remaining_copper:null,recommendations:[],abstentions:[{module:"market",subject:"Identidad económica",reason:"Confirmar mercado primero"}],consumables:[],quotes:[],sessions:[],farms:[],limitations:["No hay acciones automáticas dentro del juego."]};
  calls=[];fail=false;
}
globalThis.fetch=async(url, options={})=>{
  calls.push([String(url),options]);
  if (fail) return json({detail:"PostgreSQL no disponible"},503);
  if(String(url).endsWith("/profile")) {
    if(options.method==="POST") { const body=JSON.parse(options.body); view={revision:view.revision+1,updated_at:new Date().toISOString(),profile:body.profile}; plan.profile_revision=view.revision; plan.market_attested=body.profile.market.attested; }
    return json(view);
  }
  if(String(url).endsWith("/plan"))return json(plan);
  if(String(url).endsWith("/sources"))return json({sources:[]});
  if(String(url).endsWith("/observations")){const body=JSON.parse(options.body);return json({...body,market_key:plan.market_key,received_at:new Date().toISOString(),source:"manual_in_game",expected_revision:undefined,own_observation:undefined});}
  throw new Error(`Unexpected URL ${url}`);
};
async function mount(hash="") {fixtures();window.history.replaceState(null,"",hash||"/"); const c=document.createElement("div");document.body.append(c);root=createRoot(c);await act(async()=>root.render(React.createElement(App)));}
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
  assert.deepEqual(materials("123:variant 4\n456 1"),[{item_key:"123:variant",quantity:4},{item_key:"456",quantity:1}]);assert.throws(()=>materials("123 0.5"));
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
