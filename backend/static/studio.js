const $=id=>document.getElementById(id);
let session=null,brands=[],products=[],videos=[],channels=[],schedules=[],images=[],editingProduct=null,editingSchedule=null,config=null;
const pages={overview:["Overview","Your content pipeline at a glance."],products:["Product studio","Manage products and upload images from different angles."],media:["Media library","Upload and preview finished promotional videos."],calendar:["Publishing calendar","Schedule content and monitor automation."],channels:["YouTube channels","Manage your authorized publishing destinations."]};
function notify(message,error=false){$("notice").textContent=message;$("notice").className=error?"error":"";$("notice").hidden=false;clearTimeout(notify.timer);notify.timer=setTimeout(()=>$("notice").hidden=true,7000)}
function node(tag,text,cls){const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e}
function action(label,fn){const b=node("button",label);b.type="button";b.onclick=()=>run(fn,b);return b}
async function run(fn,b){if(b)b.disabled=true;try{await fn()}catch(e){notify(e.message,true)}finally{if(b)b.disabled=false}}
let refreshing=null, signingOut=false;
function clearSession(){session=null;sessionStorage.removeItem("jp_session");showAuth()}
async function refreshSession(){
 if(signingOut)throw Error("Signed out");
 if(!refreshing)refreshing=(async()=>{
  const r=await fetch("/api/auth/refresh",{method:"POST",credentials:"same-origin",cache:"no-store"});
  if(!r.ok){if(r.status===401)clearSession();throw Error(r.status===401?"Session expired. Sign in again.":"Session service unavailable. Try again.")}
  const data=await r.json();if(signingOut)throw Error("Signed out");session=data;return data;
 })().finally(()=>{refreshing=null});
 return refreshing
}
async function request(path,options={}){
 const headers={...options.headers};
 let body=options.body;
 if(body && !(body instanceof FormData)){headers["Content-Type"]="application/json";body=JSON.stringify(body)}
 const authPath=path.startsWith("/api/auth/");
 const send=()=>{const h={...headers};if(session)h.Authorization="Bearer "+session.access_token;return fetch(path,{...options,body,headers:h,credentials:"same-origin",cache:"no-store"})};
 const previous=session?.access_token;
 let r=await send();
 if(r.status===401&&!authPath&&!signingOut){
  if(!session||session.access_token===previous)await refreshSession();
  r=await send();
 }
 let d=await r.json().catch(()=>({}));
 if(!r.ok){if(r.status===401&&!authPath)clearSession();throw Error(typeof d.detail==="string"?d.detail:"Request failed ("+r.status+")")}return d
}
function saveSession(s){session=s;sessionStorage.removeItem("jp_session")}
function showAuth(){$("auth").hidden=false;$("workspace").hidden=true}
async function enter(){$("auth").hidden=true;$("workspace").hidden=false;$("user-email").textContent=session.user?.email||"";await refresh()}
async function authenticate(signup){const f=$("login-form");if(!f.reportValidity())return;const data=Object.fromEntries(new FormData(f));const s=await request(signup?"/api/auth/signup":"/api/auth/login",{method:"POST",body:data});f.elements.password.value="";if(s.access_token){saveSession(s);await enter()}else notify("Check your email to confirm registration. Then sign in.")}
function go(page){for(const p of Object.keys(pages))$(p).hidden=p!==page;document.querySelectorAll("[data-page]").forEach(b=>b.classList.toggle("active",b.dataset.page===page));$("page-title").textContent=pages[page][0];$("page-subtitle").textContent=pages[page][1]}
function fill(select,rows,label){const prev=select.value;select.replaceChildren(new Option("Select…",""));for(const row of rows)select.add(new Option(label(row),row.id));if([...select.options].some(o=>o.value===prev))select.value=prev}
function list(id,rows,render,empty){const root=$(id);root.replaceChildren();if(!rows.length)root.append(node("p",empty,"muted"));for(const row of rows)root.append(render(row))}
function item(title,detail){const e=node("div",null,"item");e.append(node("h3",title),node("p",detail));return e}
function actions(e,...buttons){const a=node("div",null,"actions");a.append(...buttons);e.append(a)}
function date(value){return new Date(value).toLocaleString()}
function brandName(id){return brands.find(b=>b.id===id)?.name||"Brand"}
async function refresh(){
 [brands,products,videos,channels,schedules]=await Promise.all(["brands","products","videos","channels","schedules"].map(p=>request("/api/"+p)));
 fill($("brand-select"),brands,b=>b.name);document.querySelectorAll(".product-select").forEach(s=>fill(s,products,p=>p.name+" · "+brandName(p.brand_id)));
 fill($("video-select"),videos,v=>v.title);fill($("channel-select"),channels.filter(c=>c.is_active),c=>c.channel_name);
 $("metrics").replaceChildren(...[["Products",products.length],["Videos",videos.length],["Scheduled",schedules.filter(s=>s.status==="scheduled").length],["Published",schedules.filter(s=>s.status==="published").length]].map(([label,n])=>{const e=node("div",null,"metric");e.append(node("strong",n),node("span",label));return e}));
 list("product-list",products,p=>{const e=item(p.name,brandName(p.brand_id)+" · "+(p.category||"Product")+(p.price!=null?" · PKR "+p.price:""));actions(e,action("Edit",async()=>{editingProduct=p.id;const f=$("product-form");for(const k of ["brand_id","name","category","description","price"])f.elements[k].value=p[k]??"";$("product-form-heading").textContent="Edit product";$("product-reset").hidden=false}),action("View images",async()=>{$("image-form").elements.product_id.value=p.id;await loadImages(p.id)}));return e},"No products yet.");
 list("video-list",videos,v=>{const e=item(v.title,v.file_name+" · "+Math.round(v.file_size/1024)+" KB");actions(e,action("Preview",async()=>{const d=await request("/api/media/videos/"+v.id+"/preview");$("video-preview").src=d.url;$("preview-panel").hidden=false}),action("Schedule",async()=>{go("calendar");$("video-select").value=v.id;await selectVideo()}));return e},"No videos uploaded.");
 list("channel-list",channels,c=>item(c.channel_name,c.is_active?"Connected":"Inactive"),"Connect a YouTube channel to start publishing.");
 const renderSchedule=s=>{const e=item(s.title,date(s.scheduled_at)+" · "+s.visibility);e.append(node("span",s.status,"pill "+s.status));const buttons=[action("Activity",async()=>{const rows=await request("/api/schedules/"+s.id+"/logs");$("logs-panel").hidden=false;list("logs-list",rows,l=>item(l.event,date(l.created_at)+" · "+(l.message||"")),"No activity yet.");go("calendar")})];if(["draft","scheduled"].includes(s.status)){buttons.push(action("Edit",async()=>{await editSchedule(s)}),action("Cancel",async()=>{if(confirm("Cancel this scheduled publication?")){await request("/api/schedules/"+s.id,{method:"DELETE"});await refresh()}}))}if(s.youtube_video_id){const a=node("a","Open on YouTube");a.href="https://www.youtube.com/watch?v="+encodeURIComponent(s.youtube_video_id);a.target="_blank";a.rel="noopener";buttons.push(a)}if(s.last_error)e.append(node("p",s.last_error));actions(e,...buttons);return e};
 list("schedule-list",schedules,renderSchedule,"No scheduled publications.");
 list("upcoming",schedules.filter(s=>s.status==="scheduled").sort((a,b)=>new Date(a.scheduled_at)-new Date(b.scheduled_at)).slice(0,5),renderSchedule,"Nothing scheduled yet.");
 if($("image-form").elements.product_id.value)await loadImages($("image-form").elements.product_id.value)
}
async function loadImages(id){images=id?await request("/api/products/"+id+"/images"):[];list("image-list",images,i=>{const e=node("div");e.append(node("small",i.angle||i.file_name),action("Preview",async()=>{const d=await request("/api/media/images/"+i.id+"/preview");const img=node("img");img.src=d.url;img.alt=i.angle||i.file_name;e.append(img)}));return e},"No images yet.")}
async function selectVideo(prefill=true){const v=videos.find(v=>v.id===$("video-select").value);if(!v)return;const f=$("schedule-form");if(prefill){f.elements.title.value=v.title;f.elements.description.value=v.description||""}const rows=await request("/api/products/"+v.product_id+"/images");fill($("thumb-select"),rows.filter(i=>["image/jpeg","image/png"].includes(i.mime_type)&&i.file_size<=2097152),i=>i.angle||i.file_name);$("thumb-select").options[0].text="YouTube default";return rows}
function resetProduct(){editingProduct=null;$("product-form").reset();$("product-form-heading").textContent="New product";$("product-reset").hidden=true}
function resetSchedule(){editingSchedule=null;$("schedule-form").reset();$("schedule-heading").textContent="Schedule a video";$("schedule-reset").hidden=true}
async function editSchedule(s){go("calendar");editingSchedule=s.id;const f=$("schedule-form");f.elements.video_id.value=s.video_id;const rows=await selectVideo(false)||[];for(const k of ["channel_id","title","description","visibility"])f.elements[k].value=s[k]??"";f.elements.tags.value=(s.tags||[]).join(", ");f.elements.made_for_kids.value=s.made_for_kids==null?"":String(s.made_for_kids);f.elements.thumbnail_image_id.value=rows.find(i=>i.object_key===s.thumbnail_key)?.id||"";const d=new Date(s.scheduled_at);f.elements.scheduled_at.value=new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16);$("schedule-heading").textContent="Edit schedule";$("schedule-reset").hidden=false}
function form(id,fn){$(id).onsubmit=e=>{e.preventDefault();run(()=>fn(new FormData(e.currentTarget)),e.submitter)}}
form("login-form",()=>authenticate(false));$("signup").onclick=()=>run(()=>authenticate(true),$("signup"));
$("logout").onclick=()=>run(async()=>{signingOut=true;try{if(refreshing)await refreshing.catch(()=>{});const result=await request("/api/auth/logout",{method:"POST"});clearSession();if(!result.remote_revoked)notify("Signed out locally; remote session revocation could not be confirmed.",true);else notify("Signed out.")}finally{signingOut=false}},$("logout"));
document.querySelectorAll("[data-page],[data-go]").forEach(b=>b.onclick=()=>go(b.dataset.page||b.dataset.go));
$("refresh").onclick=()=>run(refresh,$("refresh"));$("product-reset").onclick=resetProduct;$("schedule-reset").onclick=resetSchedule;
form("product-form",async d=>{const v=Object.fromEntries(d);v.brand_id=Number(v.brand_id);v.price=v.price||null;await request("/api/products"+(editingProduct?"/"+editingProduct:""),{method:editingProduct?"PUT":"POST",body:v});resetProduct();await refresh();notify("Product saved.")});
form("image-form",async d=>{const id=d.get("product_id");for(const file of d.getAll("files")){const body=new FormData();body.append("file",file);body.append("angle",d.get("angle"));await request("/api/products/"+id+"/images",{method:"POST",body})}await loadImages(id);notify("Images uploaded.")});
$("image-form").elements.product_id.onchange=e=>run(()=>loadImages(e.target.value));
form("video-form",async d=>{const id=d.get("product_id");d.delete("product_id");await request("/api/products/"+id+"/videos",{method:"POST",body:d});$("video-form").reset();await refresh();notify("Video uploaded.")});
$("video-select").onchange=()=>run(selectVideo);
form("schedule-form",async d=>{const v=Object.fromEntries(d);v.tags=v.tags.split(",").map(s=>s.trim()).filter(Boolean);v.scheduled_at=new Date(v.scheduled_at).toISOString();v.made_for_kids=v.made_for_kids==="true";v.thumbnail_image_id=v.thumbnail_image_id||null;if(v.visibility==="public"&&!confirm("Authorize automatic public publication at this time?"))return;await request("/api/schedules"+(editingSchedule?"/"+editingSchedule:""),{method:editingSchedule?"PUT":"POST",body:v});resetSchedule();await refresh();notify("Schedule saved.")});
$("connect").onclick=()=>run(async()=>{const d=await request("/api/youtube/connect",{method:"POST"});location.assign(d.url)},$("connect"));
$("timezone").textContent="Timezone: "+Intl.DateTimeFormat().resolvedOptions().timeZone;
(async()=>{sessionStorage.removeItem("jp_session");try{await refreshSession();await enter();if(new URLSearchParams(location.search).has("connected")){go("channels");history.replaceState(null,"","/");notify("YouTube channel connected.")}}catch(e){if(session)notify(e.message,true)}})();
