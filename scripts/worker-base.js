const EMPTY='{"demo":false,"updated":null,"partial":false,"rows":[],"seen":{}}';
const json=(body,status=200,extra={})=>new Response(body,{status,headers:{'Content-Type':'application/json; charset=utf-8','X-Content-Type-Options':'nosniff',...extra}});
export default {async fetch(request,env){
 const u=new URL(request.url), path=u.pathname;
 if(path==='/' && request.method==='GET')return new Response(PAGE,{headers:{'Content-Type':'text/html; charset=utf-8','X-Content-Type-Options':'nosniff','Cache-Control':'public, max-age=300'}});
 if(path!=='/api/data')return new Response('Not found',{status:404});
 const allowed=Boolean(env.RADAR_TOKEN)&&request.headers.get('Authorization')==='Bearer '+env.RADAR_TOKEN;
 try{
  if(request.method==='GET'){
   const state=await env.RADAR_KV.get('radar-state',{cacheTtl:60});
   return json(state||EMPTY,200,{'Cache-Control':allowed?'no-store':'public, max-age=30'});
  }
  if(request.method==='PUT'){
   if(!allowed)return json('{"error":"unauthorized"}',401);
   const raw=await request.text();if(new TextEncoder().encode(raw).length>4_000_000)return json('{"error":"too large"}',413);
   let d;try{d=JSON.parse(raw)}catch{return json('{"error":"invalid JSON"}',400)}
   if(!d||d.demo!==false||!Array.isArray(d.rows)||d.rows.length>500||!Number.isFinite(Date.parse(d.updated)))return json('{"error":"invalid state"}',400);
   await env.RADAR_KV.put('radar-state',raw);return json('{"ok":true}');
  }
  return json('{"error":"method not allowed"}',405);
 }catch(e){return json('{"error":"storage unavailable"}',503)}
}};
