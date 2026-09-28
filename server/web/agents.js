// Device-management UI. The one-time credential is never placed in logs or localStorage.
function showDeviceToken(result,version=sessionGeneration){
 if(!currentUser||currentUser.role!=='admin'||sessionGeneration!==version)return;
 $('#agentToken').value=result.token;
 $('#agentTokenLabel').textContent='Device: '+result.name+' · '+result.id+'. Save this one-time token as device.token on that device. Do not reuse it on another device.';
 $('#agentTokenDialog').showModal();
}
function clearDeviceToken(){$('#agentToken').value='';$('#agentTokenLabel').textContent=''}
$('#closeAgentToken').onclick=()=>{clearDeviceToken();$('#agentTokenDialog').close()};
$('#agentTokenDialog').oncancel=clearDeviceToken;
$('#agentTokenDialog').onclose=clearDeviceToken;
$('#downloadAgentToken').onclick=()=>{
 const blob=new Blob([$('#agentToken').value+'\n'],{type:'application/octet-stream'}),url=URL.createObjectURL(blob);
 const link=document.createElement('a');link.href=url;link.download='device.token';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
$('#enrollDevice').onclick=async()=>{
 const name=prompt('Device name. Install/run the webcam agent only with the device owner’s authorization. Running it auto-captures the first available configured webcam.');
 if(!name?.trim())return;const version=sessionGeneration;
 try{const r=await api('/devices',{method:'POST',body:JSON.stringify({name:name.trim()})});showDeviceToken(r,version);await loadDevices()}catch(e){notice(e.message)}
};
async function loadDevices(){
 const version=sessionGeneration,rows=await api('/devices');if(!currentUser||sessionGeneration!==version)return;
 const list=$('#deviceList');list.replaceChildren();if(!rows.length)listEmpty(list);
 for(const d of rows){
  const row=element('div',undefined,'row'),info=element('div');
  info.append(element('strong',d.name),element('p',d.connection+' · '+d.status+' · Webcam index: '+(d.camera_index??'none'),'muted'),element('small',d.last_seen?'Last seen: '+new Date(d.last_seen*1000).toLocaleString():'Waiting for first connection'));
  row.append(info,action('Rotate / reactivate',async()=>{if(confirm('Replace this device token and reactivate it? Its old token immediately stops working. Update the device token file and restart the agent.')){showDeviceToken(await api('/devices/'+d.id+'/rotate',{method:'POST'}),version);await loadDevices()}}),action('Revoke',async()=>{if(confirm('Revoke this device credential? Further uploads are rejected; the camera remains in the library.')){await api('/devices/'+d.id+'/revoke',{method:'POST'});await loadDevices()}}),action('Remove',async()=>{if(confirm('Remove this device and its camera enrollment? Finalized recordings are retained. The old credential will stop working.')){await api('/devices/'+d.id,{method:'DELETE'});await loadDevices();await refresh(true)}}));list.append(row);
 }
}
