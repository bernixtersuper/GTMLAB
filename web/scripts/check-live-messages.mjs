// Check for #130: staff messages reach an open team page live (SSE), without reload, and a tab that
// was away shows what it missed on return. Not part of CI (no browser there). Run against a local
// stack with a team that has a vertical and staff code ORG001:
//   LIVE_WEB=http://localhost:3130 LIVE_API=http://localhost:8130 LIVE_CODE=EQ1A2B NODE_PATH=<dir containing playwright> node scripts/check-live-messages.mjs
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)("playwright");
const WEB = process.env.LIVE_WEB ?? "http://localhost:3130", API = process.env.LIVE_API ?? "http://localhost:8130";
const login=async(code)=>(await fetch(API+"/auth/login",{method:"POST",headers:{"content-type":"application/json"},body:JSON.stringify({code})})).json();
const org=await login("ORG001"), team=await login(process.env.LIVE_CODE ?? "EQ1A2B");
const send=(m)=>fetch(API+"/staff/messages",{method:"POST",headers:{"content-type":"application/json",authorization:"Bearer "+org.token},body:JSON.stringify(m)});
const b=await chromium.launch();
const ok=(c,msg)=>{ if(!c){console.log("FAIL",msg);process.exitCode=1;} else console.log("ok",msg); };
async function open(vp,block){
  const ctx=await b.newContext({viewport:vp});
  const page=await ctx.newPage();
  if(block){ await page.route("**/messages/stream",r=>r.abort()); await page.route(/\/messages$/,r=>globalThis.__down?r.abort():r.continue()); }
  await page.addInitScript(s=>sessionStorage.setItem("gtmlab.session",JSON.stringify(s)),team);
  await page.goto(WEB+"/equipo",{waitUntil:"domcontentloaded"});
  await page.getByRole("button",{name:"Saltar"}).click({timeout:5000}).catch(()=>{});
  await page.waitForTimeout(2500);
  return {ctx,page};
}
// 1. live, no reload: urgent with link appears < 3 s
{
  const {ctx,page}=await open({width:1440,height:900});
  await page.evaluate(()=>{window.__noReload=1});
  const t0=Date.now();
  await send({body:"Cierre adelantado: subí tu entrega ahora.",level:"urgent",link:"/equipo/lanzar"});
  const al=page.locator("[role=alert]").filter({hasText:"Cierre adelantado"});
  await al.waitFor({timeout:3000});
  const dt=Date.now()-t0;
  ok(dt<3000,`urgent toast in ${dt} ms`);
  ok(await al.getByText("Organización").count()>0,"sender shown");
  ok(await al.getByText("Ir a Lanzar").count()>0,"link label shown");
  ok(await page.evaluate(()=>window.__noReload===1),"no reload");
  ok(/^\(1\)/.test(await page.title()),"title has unread count: "+await page.title());
  // info too
  await send({body:"Pasá por la mesa de mentores.",level:"info"});
  await page.getByText("Pasá por la mesa de mentores").waitFor({timeout:3000});
  ok(true,"info toast live");
  await page.waitForTimeout(31000);
  ok(await al.isVisible(),"urgent still visible after 31 s");
  await ctx.close();
}
// 2. hidden tab, stream and poll down; coming back refetches and toasts
{
  const {ctx,page}=await open({width:375,height:812},true);
  await page.evaluate(()=>{Object.defineProperty(document,"visibilityState",{get:()=>window.__vis??"visible",configurable:true});window.__vis="hidden";document.dispatchEvent(new Event("visibilitychange"));});
  globalThis.__down=true;
  await send({body:"Urgente mientras no mirabas.",level:"urgent"});
  await page.waitForTimeout(12000);
  ok(await page.getByText("Urgente mientras no mirabas").count()===0,"nothing while hidden and stream down");
  globalThis.__down=false;
  await page.evaluate(()=>{window.__vis="visible";document.dispatchEvent(new Event("visibilitychange"));});
  await page.getByText("Urgente mientras no mirabas").waitFor({timeout:3000});
  ok(true,"toast on return to the tab");
  await ctx.close();
}
await b.close();
