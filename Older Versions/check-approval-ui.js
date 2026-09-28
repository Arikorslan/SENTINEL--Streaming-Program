'use strict';
const $=s=>document.querySelector(s);
let currentUser=null,cameras=[],activeTab='live',generation=0,refreshBusy=false;
let sessionToken='',videoBlobUrl=null;
const tokenStorageKey='sentinel.tab-session';
try{const saved=JSON.parse(sessionStorage.getItem(tokenStorageKey)||'null');if(saved&&typeof saved.token==='string'&&saved.expires>Date.now())sessionToken=saved.token;else sessionStorage.removeItem(tokenStorageKey)}catch{}
function clearSession(){sessionToken='';try{sessionStorage.removeItem(tokenStorageKey)}catch{}if(videoBlobUrl){URL.revokeObjectURL(videoBlobUrl);videoBlobUrl=null}}
function authenticatedFetch(url,options={}){return fetch(url,{credentials:'same-origin',...options,headers:{...options.headers,...(sessionToken?{'Authorization':'Bearer '+sessionToken}:{})}})}
async function rememberSession(result){sessionToken=result.token;try{sessionStorage.removeItem(tokenStorageKey)}catch{}let cookieWorks=false;try{cookieWorks=(await fetch('/api/me',{credentials:'same-origin'})).ok}catch{}if(!cookieWorks){try{sessionStorage.setItem(tokenStorageKey,JSON.stringify({token:sessionToken,expires:Date.now()+result.expires_in*1000}))}catch{}}}

async function api(path,options={}){const response=await authenticatedFetch('/api'+path,{...options,headers:{'Content-Type':'application/json','X-Sentinel-Client':'1',...options.headers}});if(!response.ok){let d;try{d=await response.json()}catch{d={detail:'Request failed'}}if(response.status===401&&path!='/login')showLogin();throw new Error(typeof d.detail==='string'?d.detail:Array.isArray(d.detail)?d.detail.map(e=>e.msg).join('; '):d.detail?.message||'Please check the supplied values.')}return response.status===204?null:response.json()}
function notice(message){$('#notice').textContent=message;$('#notice').hidden=false}
function element(tag,text,cls){const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e}
function showLogin(){clearSession();currentUser=null;cameras=[];generation++;activeTab='live';$('#shell').hidden=true;$('#login').hidden=false;$('#player').pause();$('#player').removeAttribute('src');for(const id of ['cameraGrid','recordingList','eventList','auditList','sessionList','logList','targetList'])$('#'+id).replaceChildren();document.querySelectorAll('.panel').forEach(p=>p.hidden=p.id!=='live');document.querySelectorAll('[data-tab]').forEach(b=>b.classList.toggle('active',b.dataset.tab==='live'));$('#pageTitle').textContent='Live overview';$('#notice').hidden=true}
async function enter(user){currentUser=user;$('#login').hidden=true;$('#shell').hidden=false;$('#identity').textContent=user.username+' · '+user.role;$('#add').hidden=user.role!=='admin';$('#firstCamera').hidden=user.role!=='admin';$('#auditNav').hidden=user.role!=='admin';$('#logsNav').hidden=user.role!=='admin';$('#targetsNav').hidden=user.role!=='admin';$('#allSessionsLabel').hidden=user.role!=='admin';$('#allSessions').checked=false;await refresh(true)}
$('#loginForm').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target);try{const result=await api('/login',{method:'POST',body:JSON.stringify(Object.fromEntries(f))});await rememberSession(result);await enter(result);e.target.reset()}catch(error){$('#loginError').textContent=error.message}};
$('#logout').onclick=async()=>{try{await api('/logout',{method:'POST'})}finally{showLogin()}};
function openCamera(){$('#cameraError').textContent='';$('#showRtspUrl').checked=false;$('#rtspUrl').type='password';$('#cameraDialog').showModal()}
$('#showRtspUrl').onchange=()=>{$('#rtspUrl').type=$('#showRtspUrl').checked?'text':'password'};
$('#add').onclick=openCamera;$('#firstCamera').onclick=openCamera;$('#closeDialog').onclick=()=>$('#cameraDialog').close();
$('#cameraForm').onsubmit=async e=>{
 e.preventDefault();const f=new FormData(e.target),data=Object.fromEntries(f);
 for(const n of ['port','onvif_port','usb_index'])data[n]=Number(data[n]);
 for(const n of ['recording','motion','ai'])data[n]=f.has(n);
 $('#saveCamera').disabled=true;$('#cameraError').textContent='';
 try{
  const check=await api('/camera-targets/check',{method:'POST',body:JSON.stringify(data)});
  if(check.approval_required){
   const accepted=confirm('Approve camera destination '+check.target+' on RTSP port '+check.port+'?\n\nOnly approve cameras/providers you trust and are authorized to access. This exact host/IP and port will be saved across restarts. Passwords and URL tokens are not included in the approval list. Approval does not bypass provider authentication.');
   if(!accepted){$('#cameraError').textContent='Cancelled. No new destination was approved and no camera was added.';return}
   await api('/camera-targets/approve',{method:'POST',body:JSON.stringify({target:check.target,port:check.port,confirmed:true})});
  }
  await api('/cameras',{method:'POST',body:JSON.stringify(data)});
  $('#cameraDialog').close();e.target.reset();await refresh(true);
 }catch(error){$('#cameraError').textContent=error.message}finally{$('#saveCamera').disabled=false}
};

const titles={live:'Live overview',recordings:'Recording library',events:'Activity & alerts',audit:'Audit log',sessions:'Active sessions',logs:'System logs',targets:'Allowed hosts'};
document.querySelectorAll('[data-tab]').forEach(b=>b.onclick=async()=>{activeTab=b.dataset.tab;document.querySelectorAll('.panel').forEach(p=>p.hidden=p.id!==activeTab);document.querySelectorAll('[data-tab]').forEach(n=>n.classList.toggle('active',n===b));$('#pageTitle').textContent=titles[activeTab];$('#player').pause();try{await refresh(true)}catch(e){notice(e.message)}});
function action(label,callback){const b=element('button',label);b.onclick=async()=>{b.disabled=true;try{await callback()}catch(e){notice(e.message)}finally{b.disabled=false}};return b}
async function pollImage(img,cameraId,version){while(currentUser&&generation===version&&img.isConnected){if(activeTab==='live'&&!document.hidden){try{const response=await authenticatedFetch('/api/cameras/'+cameraId+'/snapshot');if(response.status===401){showLogin();return}if(response.ok){const url=URL.createObjectURL(await response.blob());const old=img.dataset.url;img.src=url;img.dataset.url=url;img.hidden=false;if(old)URL.revokeObjectURL(old)}else{img.hidden=true}}catch{img.hidden=true}}await new Promise(r=>setTimeout(r,250))}if(img.dataset.url)URL.revokeObjectURL(img.dataset.url)}
function renderCameras(){generation++;const version=generation;const grid=$('#cameraGrid');grid.replaceChildren();$('#empty').hidden=cameras.length>0;for(const c of cameras){const card=element('article',undefined,'camera');const feed=element('div',undefined,'feed');feed.append(element('p','Waiting for camera · '+c.name));const img=element('img');img.alt=c.name+' live view';img.hidden=true;feed.append(img);feed.ondblclick=()=>{if(feed.requestFullscreen)feed.requestFullscreen().catch(()=>{})};const head=element('div',undefined,'cameraHead');head.append(element('strong',c.name),element('span',c.status,'status'));const meta=element('div',`Recording: ${c.recording_status} · AI: ${c.ai_status}`,'cameraMeta');const controls=element('div',undefined,'cameraFoot');if(currentUser.role!=='viewer'){for(const [key,label] of [['recording','Record'],['motion','Motion'],['ai','AI']])controls.append(action(label+': '+(c[key]?'on':'off'),async()=>{await api('/cameras/'+c.id+'/features',{method:'PATCH',body:JSON.stringify({[key]:!c[key]})});await refresh(true)}));if(c.kind==='ip'){for(const [label,command] of [['←',{x:-.4}],['↑',{y:.4}],['↓',{y:-.4}],['→',{x:.4}],['＋',{zoom:.3}],['−',{zoom:-.3}],['Stop',{x:0,y:0,zoom:0}]]){const b=action(label,()=>api('/cameras/'+c.id+'/ptz',{method:'POST',body:JSON.stringify(command)}));b.title='ONVIF PTZ '+label;controls.append(b)}}}if(currentUser.role==='admin')controls.append(action('Remove',async()=>{if(confirm('Remove '+c.name+'? Existing recordings stay until retention cleanup.')){await api('/cameras/'+c.id,{method:'DELETE'});await refresh(true)}}));card.append(feed,head,meta,controls);grid.append(card);pollImage(img,c.id,version)}}
function cameraName(id){return cameras.find(c=>c.id===id)?.name||'Removed camera · '+(id||'').slice(0,8)}
function listEmpty(container){container.append(element('p','Nothing here yet.','muted'))}
async function refresh(force=false){if(!currentUser||refreshBusy)return;refreshBusy=true;try{const next=await api('/cameras');if(!currentUser)return;const changed=JSON.stringify(next)!==JSON.stringify(cameras);cameras=next;$('#onlineCount').textContent=cameras.filter(c=>c.status==='online').length+' / '+cameras.length;$('#recordCount').textContent=cameras.filter(c=>c.recording).length;$('#motionCount').textContent=cameras.filter(c=>c.motion).length;if(changed||force)renderCameras();if(activeTab==='recordings'){const rows=await api('/recordings'),list=$('#recordingList');list.replaceChildren();if(!rows.length)listEmpty(list);for(const r of rows){const row=element('div',undefined,'row'),info=element('div');info.append(element('strong',cameraName(r.camera_id)),element('p',new Date(r.created*1000).toLocaleString()+' · '+(r.size/1e6).toFixed(1)+' MB','muted'));row.append(info,action('▶ Play segment',async()=>{await playRecording(r.id)}));list.append(row)}}if(activeTab==='sessions')await loadSessions();if(activeTab==='logs')await loadLogs();if(activeTab==='targets')await loadTargets();if(activeTab==='events'||activeTab==='audit'){const rows=await api('/'+activeTab),list=$(activeTab==='events'?'#eventList':'#auditList');list.replaceChildren();if(!rows.length)listEmpty(list);for(const r of rows){const row=element('div',undefined,'row');row.append(element('strong',r.kind?cameraName(r.camera_id)+' · '+r.kind:r.actor+' · '+r.action),element('span',r.details||r.target||''),element('small',new Date(r.created*1000).toLocaleString()));list.append(row)}}}catch(e){notice(e.message)}finally{refreshBusy=false}}
async function playRecording(id){
 const p=$('#player');p.pause();p.removeAttribute('src');
 if(videoBlobUrl){URL.revokeObjectURL(videoBlobUrl);videoBlobUrl=null}
 const url='/api/recordings/'+id+'/video';
 if(sessionToken){const usedToken=sessionToken;const response=await authenticatedFetch(url);if(response.status===401){showLogin();throw new Error('Session expired. Please sign in again.')}if(!response.ok)throw new Error('Recording unavailable');const blob=await response.blob();if(!currentUser||sessionToken!==usedToken)return;videoBlobUrl=URL.createObjectURL(blob);p.src=videoBlobUrl}else p.src=url;
 p.hidden=false;await p.play();
}
async function loadSessions(){
 const rows=await api('/sessions'+($('#allSessions').checked?'?all_users=true':''));if(!currentUser)return;
 const list=$('#sessionList');list.replaceChildren();if(!rows.length)listEmpty(list);
 for(const r of rows){const row=element('div',undefined,'row'),info=element('div');
 info.append(element('strong',r.username+(r.is_current?' · This session':'')),element('p',r.user_agent||'Older session / device unknown','muted'));
 info.append(element('small','Last active: '+(r.last_seen?new Date(r.last_seen*1000).toLocaleString():'Unknown')+' · Expires: '+new Date(r.expires*1000).toLocaleString()));
 row.append(info,action(r.is_current?'Sign out this session':'Revoke session',async()=>{await api('/sessions/'+r.session_id,{method:'DELETE'});if(r.is_current)showLogin();else await loadSessions()}));list.append(row)}
}
async function loadLogs(){const rows=await api('/logs');if(!currentUser)return;const list=$('#logList');list.replaceChildren();for(const r of rows){const row=element('div',undefined,'row'),info=element('div');info.append(element('strong',r.level+' · '+r.event),element('p',JSON.stringify(r),'logDetail'));row.append(info);list.append(row)}if(!rows.length)listEmpty(list)}
async function loadTargets(){
 const result=await api('/camera-targets');if(!currentUser)return;
 $('#configuredTargets').textContent='Configured hosts: '+(result.configured_hosts.join(', ')||'None')+' · Configured networks: '+result.configured_networks.join(', ');
 const list=$('#targetList');list.replaceChildren();if(!result.saved.length)listEmpty(list);
 for(const r of result.saved){const row=element('div',undefined,'row');row.append(element('strong',r.target+':'+r.port),element('small','Approved by '+r.approved_by),action('Forget approval',async()=>{if(confirm('Forget '+r.target+':'+r.port+' for future enrollment? Existing cameras are not stopped.')){await api('/camera-targets/'+r.id,{method:'DELETE'});await loadTargets()}}));list.append(row)}
}
$('#allSessions').onchange=()=>loadSessions().catch(e=>notice(e.message));
$('#revokeOthers').onclick=async()=>{try{const r=await api('/sessions/revoke-others',{method:'POST'});notice('Signed out '+r.revoked+' other session(s).');await loadSessions()}catch(e){notice(e.message)}};
setInterval(()=>{refresh();$('#clock').textContent=new Date().toLocaleString()},5000);
api('/me').then(enter).catch(()=>showLogin());