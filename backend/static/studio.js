const $=id=>document.getElementById(id);
let session=null,brands=[],products=[],videos=[],channels=[],schedules=[],images=[],editingProduct=null,editingSchedule=null,editingVideo=null,config=null;
const pages={overview:["Overview","Your content pipeline at a glance."],intelligence:["Market intelligence","Research-backed creative direction and illustrative budget scenarios."],products:["Product studio","Manage products and upload images from different angles."],media:["Media library","Upload and preview finished promotional videos."],render:["Video creator","Turn your product images into a branded promotional MP4."],content:["Content assistant","Create and review campaign copy before scheduling."],calendar:["Publishing calendar","Schedule content and monitor automation."],channels:["YouTube channels","Manage your authorized publishing destinations."]};
function notify(message,error=false){$("notice").textContent=message;$("notice").className=error?"error":"";$("notice").hidden=false;clearTimeout(notify.timer);notify.timer=setTimeout(()=>$("notice").hidden=true,7000)}
function node(tag,text,cls){const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e}
function action(label,fn){const b=node("button",label);b.type="button";b.onclick=()=>run(fn,b);return b}
async function run(fn,b){if(b)b.disabled=true;try{await fn()}catch(e){notify(e.message,true)}finally{if(b)b.disabled=false}}
let refreshing=null, signingOut=false;
function clearSession(){session=null;activeBrief=null;$("intelligence-results").hidden=true;$("intelligence-product").replaceChildren();$("intelligence-use").disabled=true;$("voiceover-settings").hidden=true;$("narration-text").disabled=true;renderEnabled=false;$("render-submit").disabled=true;$("render-form").reset();updateMusicControls();$("render-images").replaceChildren();$("render-preview").pause();$("render-preview").removeAttribute("src");$("render-preview").load();$("render-preview").hidden=true;$("render-open-media").hidden=true;$("render-result").textContent="Your finished video will appear here and in the media library.";contentDraft=null;$("draft-panel").hidden=true;$("content-form").reset();$("content-form").elements.consent.required=false;$("content-consent").hidden=true;$("ai-option").disabled=true;$("draft-source").textContent="Generate a draft to begin.";sessionStorage.removeItem("jp_session");showAuth()}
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
async function enter(){$("auth").hidden=true;$("workspace").hidden=false;$("user-email").textContent=session.user?.email||"";await refresh();try{const r=await request("/api/render/capabilities");renderEnabled=r.enabled;$("voiceover-settings").hidden=!r.voiceover_enabled;$("voiceover-note").textContent=r.voiceover_enabled?"AI narration available. Optional; review voice quality before publishing.":"AI voiceover is not configured; music and silent export remain available.";$("narration-text").disabled=!r.voiceover_enabled;$("isolate-product").disabled=!r.isolation_enabled;$("isolation-note").textContent=r.isolation_enabled?"AI removes the background locally. Select up to two images; review edges before use.":"AI isolation is unavailable. Original-image rendering is still available.";$("render-submit").disabled=!renderEnabled;$("render-status").textContent=renderEnabled?"Pilot ready. Select up to four images.":"Rendering is not enabled for this account."}catch(e){renderEnabled=false;$("render-submit").disabled=true;$("render-status").textContent="Renderer unavailable."}try{const c=await request("/api/content/capabilities");$("ai-option").disabled=!c.ai_enabled}catch(e){$("ai-option").disabled=true}}
async function authenticate(signup){const f=$("login-form");if(!f.reportValidity())return;const data=Object.fromEntries(new FormData(f));const s=await request(signup?"/api/auth/signup":"/api/auth/login",{method:"POST",body:data});f.elements.password.value="";if(s.access_token){saveSession(s);await enter()}else notify("Check your email to confirm registration. Then sign in.")}
function go(page){
 const target=$(page),meta=pages[page];
 if(!meta||!target||!target.classList.contains("page")){notify("This page is unavailable. Refresh Studio to load the latest version.",true);return}
 document.querySelectorAll("main section.page").forEach(section=>section.hidden=section!==target);
 document.querySelectorAll("[data-page]").forEach(b=>{const active=b.dataset.page===page;b.classList.toggle("active",active);if(active)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current")});
 $("page-title").textContent=meta[0];$("page-subtitle").textContent=meta[1];
}
function fill(select,rows,label){const prev=select.value;select.replaceChildren(new Option("Select…",""));for(const row of rows)select.add(new Option(label(row),row.id));if([...select.options].some(o=>o.value===prev))select.value=prev}
function list(id,rows,render,empty){const root=$(id);root.replaceChildren();if(!rows.length)root.append(node("p",empty,"muted"));for(const row of rows)root.append(render(row))}
function item(title,detail){const e=node("div",null,"item");e.append(node("h3",title),node("p",detail));return e}
function actions(e,...buttons){const a=node("div",null,"actions");a.append(...buttons);e.append(a)}
function date(value){return new Date(value).toLocaleString()}
function brandName(id){return brands.find(b=>b.id===id)?.name||"Brand"}
async function refresh(){
 [brands,products,videos,channels,schedules]=await Promise.all(["brands","products","videos","channels","schedules"].map(p=>request("/api/"+p)));
 fill($("brand-select"),brands,b=>b.name);fill($("intelligence-brand"),brands,b=>b.name);document.querySelectorAll(".product-select").forEach(s=>fill(s,products,p=>p.name+" · "+brandName(p.brand_id)));
 if(contentDraft)fill($("draft-video"),videos.filter(v=>v.product_id===contentDraft.product_id),v=>v.title);
 fill($("video-select"),videos,v=>v.title);fill($("channel-select"),channels.filter(c=>c.is_active),c=>c.channel_name);
 $("metrics").replaceChildren(...[["Products",products.length],["Videos",videos.length],["Scheduled",schedules.filter(s=>s.status==="scheduled").length],["Published",schedules.filter(s=>s.status==="published").length]].map(([label,n])=>{const e=node("div",null,"metric");e.append(node("strong",n),node("span",label));return e}));
 list("product-list",products,p=>{const e=item(p.name,brandName(p.brand_id)+" · "+(p.category||"Product")+(p.price!=null?" · PKR "+p.price:""));actions(e,action("Edit",async()=>{editingProduct=p.id;const f=$("product-form");for(const k of ["brand_id","name","category","description","price"])f.elements[k].value=p[k]??"";$("product-form-heading").textContent="Edit product";$("product-reset").hidden=false}),action("View images",async()=>{$("image-form").elements.product_id.value=p.id;await loadImages(p.id)}));return e},"No products yet.");
 fill($("media-filter"),products,p=>p.name+" · "+brandName(p.brand_id));$("media-filter").options[0].text="All products";renderVideos();
 list("channel-list",channels,c=>item(c.channel_name,c.is_active?"Connected":"Inactive"),"Connect a YouTube channel to start publishing.");
 const renderSchedule=s=>{const e=item(s.title,date(s.scheduled_at)+" · "+s.visibility);e.append(node("span",s.status,"pill "+s.status));const buttons=[action("Activity",async()=>{const rows=await request("/api/schedules/"+s.id+"/logs");$("logs-panel").hidden=false;list("logs-list",rows,l=>item(l.event,date(l.created_at)+" · "+(l.message||"")),"No activity yet.");go("calendar")})];if(["draft","scheduled"].includes(s.status)){buttons.push(action("Edit",async()=>{await editSchedule(s)}),action("Cancel",async()=>{if(confirm("Cancel this scheduled publication?")){await request("/api/schedules/"+s.id,{method:"DELETE"});await refresh()}}))}if(s.youtube_video_id){const a=node("a","Open on YouTube");a.href="https://www.youtube.com/watch?v="+encodeURIComponent(s.youtube_video_id);a.target="_blank";a.rel="noopener";buttons.push(a)}if(s.last_error)e.append(node("p",s.last_error));actions(e,...buttons);return e};
 const filter=$("schedule-filter");
 const showQueue=()=>list("schedule-list",schedules.filter(s=>!filter.value||s.status===filter.value),renderSchedule,"No publications match this filter.");
 filter.onchange=showQueue;showQueue();
 const upcoming=schedules.filter(s=>s.status==="scheduled").sort((a,b)=>new Date(a.scheduled_at)-new Date(b.scheduled_at));
 list("upcoming",upcoming.slice(0,5),renderSchedule,"Nothing scheduled yet.");
 $("next-title").textContent=upcoming[0]?.title||"No upcoming posts";
 $("next-time").textContent=upcoming[0]?date(upcoming[0].scheduled_at)+" · "+upcoming[0].visibility:"Schedule a video to get started.";
 renderPipeline(schedules);
 if($("image-form").elements.product_id.value)await loadImages($("image-form").elements.product_id.value)
}
function renderPipeline(rows){
 const groups=[["Scheduled",["scheduled"]],["In progress",["uploading","processing"]],["Published",["published"]],["Needs attention",["failed","needs_review"]],["Other",["draft","cancelled"]]];
 $("pipeline-summary").textContent=rows.length?rows.length+" total publication records":"No publications yet.";
 $("pipeline").replaceChildren(...groups.map(([label,statuses])=>{
  const count=rows.filter(r=>statuses.includes(r.status)).length;
  const line=node("div",null,"pipeline-row"),head=node("div",null,"pipeline-label"),bar=node("progress");
  head.append(node("span",label),node("strong",count));
  bar.max=Math.max(rows.length,1);bar.value=count;bar.setAttribute("aria-label",label+": "+count+" of "+rows.length);
  line.append(head,bar);return line;
 }));
}
function renderVideos(){
 const query=$("media-search").value.trim().toLowerCase(),product=$("media-filter").value;
 const rows=videos.filter(v=>{const p=products.find(p=>p.id===v.product_id);return (!product||v.product_id===product)&&[v.title,v.file_name,v.description,p?.name,brandName(p?.brand_id),...(v.tags||[])].join(" ").toLowerCase().includes(query)});
 const bytes=videos.reduce((n,v)=>n+Number(v.file_size||0),0);
 $("library-summary").textContent=rows.length+" of "+videos.length+" videos · "+(bytes/1048576).toFixed(1)+" MB total";
 list("video-list",rows,v=>{
  const p=products.find(p=>p.id===v.product_id);
  const e=item(v.title,(p?.name||"Product")+" · "+brandName(p?.brand_id)+" · "+(Number(v.file_size)/1048576).toFixed(1)+" MB");
  e.append(node("p",v.file_name));if(v.tags?.length)e.append(node("p",v.tags.join(" · ")));
  actions(e,action("Preview",async()=>{const d=await request("/api/media/videos/"+v.id+"/preview");$("video-preview").src=d.url;$("preview-panel").hidden=false}),action("Edit details",async()=>editVideo(v)),action("Schedule",async()=>{go("calendar");$("video-select").value=v.id;await selectVideo()}));
  return e
 },"No matching videos.");
}
function editVideo(v){
 editingVideo=v.id;const f=$("video-form");f.elements.product_id.value=v.product_id;f.elements.product_id.disabled=true;f.elements.title.value=v.title;f.elements.description.value=v.description||"";f.elements.tags.value=(v.tags||[]).join(", ");
 f.elements.file.required=false;f.elements.file.disabled=true;$("video-file-label").hidden=true;$("video-tags-label").hidden=false;$("video-form-heading").textContent="Edit video details";$("video-submit").textContent="Save changes";$("video-reset").hidden=false;
}
function resetVideo(){
 editingVideo=null;const f=$("video-form");f.reset();f.elements.product_id.disabled=false;f.elements.file.disabled=false;f.elements.file.required=true;$("video-file-label").hidden=false;$("video-tags-label").hidden=true;$("video-form-heading").textContent="Upload finished video";$("video-submit").textContent="Upload video";$("video-reset").hidden=true;
}
async function loadImages(id){
 const rows=id?await request("/api/products/"+id+"/images"):[];
 if($("image-form").elements.product_id.value!==id)return;
 images=rows;
 list("image-list",images,i=>{
  const e=node("div"),label=node("small",i.angle||i.file_name);
  e.append(label,action("Preview",async()=>{const d=await request("/api/media/images/"+i.id+"/preview");let img=e.querySelector("img");if(!img){img=node("img");e.append(img)}img.src=d.url;img.alt=i.angle||i.file_name}),action("Edit label",async()=>{const angle=prompt("Image angle or label",i.angle||"");if(angle===null)return;if(angle.length>100)throw Error("Maximum 100 characters.");await request("/api/media/images/"+i.id,{method:"PATCH",body:{angle}});await loadImages(id);notify("Image label saved.")}));
  return e
 },"No images yet.")
}
async function selectVideo(prefill=true){const v=videos.find(v=>v.id===$("video-select").value);if(!v)return;const f=$("schedule-form");if(prefill){f.elements.title.value=v.title;f.elements.description.value=v.description||"";f.elements.tags.value=(v.tags||[]).join(", ")}const rows=await request("/api/products/"+v.product_id+"/images");fill($("thumb-select"),rows.filter(i=>["image/jpeg","image/png"].includes(i.mime_type)&&i.file_size<=2097152),i=>i.angle||i.file_name);$("thumb-select").options[0].text="YouTube default";return rows}
function resetProduct(){editingProduct=null;$("product-form").reset();$("product-form-heading").textContent="New product";$("product-reset").hidden=true}
function resetSchedule(){editingSchedule=null;$("schedule-form").reset();$("schedule-heading").textContent="Schedule a video";$("schedule-reset").hidden=true}
async function editSchedule(s){go("calendar");editingSchedule=s.id;const f=$("schedule-form");f.elements.video_id.value=s.video_id;const rows=await selectVideo(false)||[];for(const k of ["channel_id","title","description","visibility"])f.elements[k].value=s[k]??"";f.elements.tags.value=(s.tags||[]).join(", ");f.elements.made_for_kids.value=s.made_for_kids==null?"":String(s.made_for_kids);f.elements.thumbnail_image_id.value=rows.find(i=>i.object_key===s.thumbnail_key)?.id||"";const d=new Date(s.scheduled_at);f.elements.scheduled_at.value=new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16);$("schedule-heading").textContent="Edit schedule";$("schedule-reset").hidden=false}
function form(id,fn){$(id).onsubmit=e=>{e.preventDefault();run(()=>fn(new FormData(e.currentTarget)),e.submitter)}}
let activeBrief=null,briefRequest=0;
function researchText(root,text){root.append(node("p",text,"muted"))}
function renderBrief(data){
 activeBrief=data;
 const sentiment=$("intelligence-sentiment"),allocation=$("intelligence-allocation"),audience=$("intelligence-audience"),creative=$("intelligence-creative");
 for(const e of [sentiment,allocation,audience,creative])e.replaceChildren();
 if(data.sentiment){const v=data.sentiment;sentiment.append(item(v.positive_pct+"% positive · "+v.negative_pct+"% negative",v.reviews+" historical records"));researchText(sentiment,v.method)}else researchText(sentiment,"No Project 1 brand-specific sentiment dataset.");
 if(data.budget){const b=data.budget;const nf=new Intl.NumberFormat("en-PK");for(const row of b.allocation){const e=item(row.platform,"PKR "+nf.format(row.amount_pkr)+" · source share "+row.source_share_pct+"%");allocation.append(e)}researchText(allocation,b.method)}else researchText(allocation,"No Project 2 simulated allocation for this brand.");
 const a=data.audience;audience.append(item(a.answered+" of "+a.buying_questions_on_brand_videos+" buying questions answered","Across the original research sample"),item(String(a.buying_questions_on_creator_videos)+" buying questions on creator videos",a.snapshot));researchText(audience,a.action);researchText(audience,a.limitations);
 if(data.creative){creative.append(node("h3",data.creative.angle));researchText(creative,data.creative.evidence)}else researchText(creative,"No documented brand-specific creative brief. Use the audience research as a general hypothesis.");
 fill($("intelligence-product"),products.filter(p=>brandName(p.brand_id)===data.brand),p=>p.name);
 $("intelligence-use").disabled=!data.creative||!$("intelligence-product").value;
 const links=$("intelligence-sources");links.replaceChildren();
 for(const [key,label] of [["sentiment","Sentiment research"],["budget","Budget simulation"],["audience","Audience research"],["live_audience","Open weekly audience dashboard"]]){const a=node("a",label);a.href=data.sources[key];a.target="_blank";a.rel="noopener noreferrer";links.append(a)}
 $("intelligence-results").hidden=false;
}
$("intelligence-brand").onchange=()=>{briefRequest++;activeBrief=null;$("intelligence-results").hidden=true};
$("intelligence-product").onchange=()=>{$("intelligence-use").disabled=!activeBrief?.creative||!$("intelligence-product").value};
form("intelligence-form",async()=>{
 const seq=++briefRequest,b=brands.find(b=>String(b.id)===$("intelligence-brand").value);
 if(!b)throw Error("Select a brand.");
 const data=await request("/api/intelligence/brief?brand="+encodeURIComponent(b.name)+"&budget="+encodeURIComponent($("intelligence-budget").value));
 if(seq===briefRequest&&session)renderBrief(data)
});
$("intelligence-use").onclick=()=>run(async()=>{
 const p=products.find(p=>p.id===$("intelligence-product").value);
 if(!p||!activeBrief?.creative||brandName(p.brand_id)!==activeBrief.brand)throw Error("Select a matching product.");
 go("render");$("render-product").value=p.id;$("render-form").elements.caption.value=activeBrief.creative.caption;await loadRenderImages();notify("Creative direction applied. Review the caption and choose images.")
},$("intelligence-use"));
let renderEnabled=false;
$("narration-suggest").onclick=()=>run(async()=>{
 const p=products.find(p=>p.id===$("render-product").value);
 if(!p)throw Error("Choose a product first.");
 const name=p.name.slice(0,100),brand=brandName(p.brand_id).slice(0,50);
 $("narration-text").value=$("narration-language").value==="Urdu"?"پیش ہے "+name+"، "+brand+" کی جانب سے۔ مزید جاننے کے لیے کلیکشن دیکھیں۔":"Discover "+name+" from "+brand+". Explore the collection.";
},$("narration-suggest"));

function updateMusicControls(){const slider=$("music-volume");slider.disabled=$("render-music").value==="silent";$("music-volume-label").textContent=slider.value+"%"}
$("render-music").onchange=updateMusicControls;$("music-volume").oninput=updateMusicControls;
function showRenderDuration(){const n=$("render-images").querySelectorAll("input:checked").length;const seconds=Number($("render-form").elements.seconds_per_image.value);$("render-duration").textContent=n?n*seconds+" seconds · "+n+" image(s)":"Select images to calculate video length."}
$("render-form").elements.seconds_per_image.onchange=showRenderDuration;
async function loadRenderImages(){
 const id=$("render-product").value,root=$("render-images");
 root.replaceChildren(node("p",id?"Loading images…":"Choose a product to load its images.","muted"));
 showRenderDuration();if(!id)return;
 const rows=await request("/api/products/"+id+"/images");
 if($("render-product").value!==id)return;
 root.replaceChildren();
 if(!rows.length){root.append(node("p","Upload product images first.","muted"));return}
 for(const row of rows){
  const label=node("label",null,"render-check"),check=node("input");check.type="checkbox";check.name="image_ids";check.value=row.id;
  check.onchange=()=>{if(root.querySelectorAll("input:checked").length>4){check.checked=false;notify("Select at most four images.",true)}showRenderDuration()};
  label.append(check,node("span",row.angle||row.file_name));root.append(label);
 }
 root.prepend(node("p","Select up to four images in displayed order.","muted"));
}
$("render-product").onchange=()=>run(loadRenderImages);
$("render-open-media").onclick=()=>go("media");
form("render-form",async d=>{
 if(!renderEnabled)throw Error("Rendering is not enabled.");
 const ids=d.getAll("image_ids");if(ids.length<1||ids.length>4)throw Error("Choose one to four images.");if(d.has("isolate_product")&&ids.length>2)throw Error("AI product isolation supports up to two images in this pilot.");
 $("render-status").textContent="Rendering and saving your MP4…";
 try{
  const v=await request("/api/render/video",{method:"POST",body:{product_id:d.get("product_id"),image_ids:ids,layout:d.get("layout"),theme:d.get("theme"),composition:d.get("composition"),closing_cta:d.get("closing_cta"),music:d.get("music"),music_volume:Number(d.get("music_volume")??35),narration:d.get("narration")||"",narration_language:d.get("narration_language"),narration_voice:d.get("narration_voice"),narration_consent:d.has("narration_consent"),motion:d.get("motion"),seconds_per_image:Number(d.get("seconds_per_image")),caption:d.get("caption"),isolate_product:d.has("isolate_product"),authorized:d.has("authorized")}});
  $("render-result").textContent=v.title+" · "+v.duration_seconds+" seconds · Saved to media library";
  $("render-open-media").hidden=false;
  $("render-status").textContent="Video saved.";
  await refresh();
  const p=await request("/api/media/videos/"+v.id+"/preview");$("render-preview").src=p.url;$("render-preview").hidden=false;
 }catch(e){$("render-status").textContent="Request ended. Check the media library before retrying.";throw e}
});
let contentDraft=null;
$("content-mode").onchange=()=>{$("content-consent").hidden=$("content-mode").value!=="ai";$("content-form").elements.consent.required=$("content-mode").value==="ai"};
form("content-form",async d=>{
 const v=Object.fromEntries(d);v.consent=d.has("consent");const result=await request("/api/content/draft",{method:"POST",body:v});
 contentDraft=result;$("draft-source").textContent=result.source==="gemini"?"Gemini AI draft · Review before use":"Local template · No AI service used";
 $("draft-title").value=result.draft.title;$("draft-description").value=result.draft.description;$("draft-tags").value=result.draft.tags.join(", ");$("draft-script").value=result.draft.script;
 fill($("draft-video"),videos.filter(v=>v.product_id===result.product_id),v=>v.title);$("draft-panel").hidden=false;
});
$("draft-apply").onclick=()=>run(async()=>{
 if(!contentDraft)throw Error("Generate a draft first.");
 const video=videos.find(v=>v.id===$("draft-video").value&&v.product_id===contentDraft.product_id);
 if(!video)throw Error("Select an uploaded video from this product.");
 const title=$("draft-title").value.trim(),description=$("draft-description").value,tags=$("draft-tags").value;
 if(!title||title.length>100||description.length>5000||tags.length>500)throw Error("Review title, description and tags.");
 resetSchedule();go("calendar");$("video-select").value=video.id;await selectVideo(false);
 const f=$("schedule-form");f.elements.title.value=title;f.elements.description.value=description;f.elements.tags.value=tags;notify("Draft copied. Choose channel, time, audience and visibility before saving.");
},$("draft-apply"));
form("login-form",()=>authenticate(false));$("signup").onclick=()=>run(()=>authenticate(true),$("signup"));
$("logout").onclick=()=>run(async()=>{signingOut=true;try{if(refreshing)await refreshing.catch(()=>{});const result=await request("/api/auth/logout",{method:"POST"});clearSession();if(!result.remote_revoked)notify("Signed out locally; remote session revocation could not be confirmed.",true);else notify("Signed out.")}finally{signingOut=false}},$("logout"));
document.querySelectorAll("[data-page],[data-go]").forEach(b=>b.onclick=()=>go(b.dataset.page||b.dataset.go));
$("refresh").onclick=()=>run(refresh,$("refresh"));$("product-reset").onclick=resetProduct;$("schedule-reset").onclick=resetSchedule;
form("product-form",async d=>{const v=Object.fromEntries(d);v.brand_id=Number(v.brand_id);v.price=v.price||null;await request("/api/products"+(editingProduct?"/"+editingProduct:""),{method:editingProduct?"PUT":"POST",body:v});resetProduct();await refresh();notify("Product saved.")});
form("image-form",async d=>{const id=d.get("product_id");for(const file of d.getAll("files")){const body=new FormData();body.append("file",file);body.append("angle",d.get("angle"));await request("/api/products/"+id+"/images",{method:"POST",body})}await loadImages(id);notify("Images uploaded.")});
$("image-form").elements.product_id.onchange=e=>run(()=>loadImages(e.target.value));
$("media-search").oninput=renderVideos;$("media-filter").onchange=renderVideos;$("video-reset").onclick=resetVideo;
form("video-form",async d=>{
 if(editingVideo){await request("/api/media/videos/"+editingVideo,{method:"PATCH",body:{title:d.get("title"),description:d.get("description"),tags:d.get("tags").split(",").map(t=>t.trim()).filter(Boolean)}});resetVideo();await refresh();notify("Video details saved.");return}
 const id=d.get("product_id");d.delete("product_id");d.delete("tags");await request("/api/products/"+id+"/videos",{method:"POST",body:d});resetVideo();await refresh();notify("Video uploaded.")
});
$("video-select").onchange=()=>run(selectVideo);
form("schedule-form",async d=>{const v=Object.fromEntries(d);v.tags=v.tags.split(",").map(s=>s.trim()).filter(Boolean);v.scheduled_at=new Date(v.scheduled_at).toISOString();v.made_for_kids=v.made_for_kids==="true";v.thumbnail_image_id=v.thumbnail_image_id||null;if(v.visibility==="public"&&!confirm("Authorize automatic public publication at this time?"))return;await request("/api/schedules"+(editingSchedule?"/"+editingSchedule:""),{method:editingSchedule?"PUT":"POST",body:v});resetSchedule();await refresh();notify("Schedule saved.")});
$("connect").onclick=()=>run(async()=>{const d=await request("/api/youtube/connect",{method:"POST"});location.assign(d.url)},$("connect"));
$("timezone").textContent="Timezone: "+Intl.DateTimeFormat().resolvedOptions().timeZone;
(async()=>{sessionStorage.removeItem("jp_session");try{await refreshSession();await enter();if(new URLSearchParams(location.search).has("connected")){go("channels");history.replaceState(null,"","/");notify("YouTube channel connected.")}}catch(e){if(session)notify(e.message,true)}})();
