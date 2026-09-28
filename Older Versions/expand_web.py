from pathlib import Path
p=Path('server/index.html');s=p.read_text()
s=s.replace('<span id="clock"></span>', '<span id="clock"></span><button id="refreshTab">↻ Refresh tab</button>')
s=s.replace('<button id="saveSettings"', '<h3>Advanced settings</h3><div id="advancedSettings"></div><button id="saveSettings"',1)
s=s.replace('<h3>Deployment configuration</h3><p class="muted">Read-only here: configure these on the backend and restart it. Storage paths, trusted AI model, cookie security, allowed origins and network rules cannot be changed remotely through this form.</p>', '<h3>Active deployment &amp; restart status</h3><p class="muted">RESTART fields above are saved for the next backend restart. Listener changes apply through the supplied launcher; update allowed origins and the desktop server URL together. The data directory needs an offline migration to preserve the database/key; it cannot be relocated while running.</p>')
s=s.replace('<div id="deploymentSettings" class="list"></div>', '''<div id="deploymentSettings" class="list"></div><h3>Data maintenance</h3><p class="muted">Separate irreversible actions. Security audit history is not cleared. Running cameras continue creating new data.</p><button class="clearData" data-kind="logs">Clear application logs</button> <button class="clearData" data-kind="events">Clear activity / alerts</button> <button class="clearData" data-kind="recordings">Delete finalized recordings</button><p id="maintenanceMessage" role="status"></p>''')
s=s.replace('<section id="recordings" class="panel" hidden>', '''<section id="recordings" class="panel" hidden><div class="adminAction"><button id="diagnoseRecording">Refresh recording diagnostics</button> <button id="testRecording">Run synthetic recording self-test</button> <button class="clearData" data-kind="recordings">Delete finalized recordings</button></div><p id="recordingTestResult" role="status"></p><div id="recordingDiagnostics" class="list"></div>''')
s=s.replace('<section id="events" class="panel" hidden>', '<section id="events" class="panel" hidden><button class="clearData adminAction" data-kind="events">Clear activity / alerts</button>')
s=s.replace('<section id="logs" class="panel" hidden>', '<section id="logs" class="panel" hidden><button class="clearData adminAction" data-kind="logs">Clear application logs</button>')
s=s.replace('automatic refresh · rotated at 5 MiB with 5 backups.', 'automatic refresh · rotation size/backups are configurable in Settings.')
s=s.replace('60-second video segments','Finalized video segments')
s=s.replace("$('#settingsNav').hidden=user.role!=='admin';", "$('#settingsNav').hidden=user.role!=='admin';document.querySelectorAll('.adminAction').forEach(e=>e.hidden=user.role!=='admin');")
s=s.replace("for(const key of ['recording','motion','ai'])$('#cameraForm').elements[key].checked=defaults[key];", "for(const [key,value] of Object.entries(defaults)){const field=$('#cameraForm').elements[key];if(field){if(field.type==='checkbox')field.checked=value;else field.value=value}}")
s=s.replace("for(const n of ['port','onvif_port','usb_index'])", "for(const n of ['port','onvif_port','usb_index','fps','motion_threshold'])")
s=s.replace('<div class="checks"><label><input name="recording"', '<div class="two"><label>Processing / recording FPS<input name="fps" type="number" min="1" max="20" value="8"></label><label>Motion threshold (fraction)<input name="motion_threshold" type="number" min="0.001" max="1" step="0.001" value="0.025"></label></div><div class="checks"><label><input name="recording"',1)
s=s.replace("for(const [key,value] of Object.entries(result.values)){const field=$('#settingsForm').elements[key];if(field.type==='checkbox')field.checked=value;else field.value=value}", '''const extras=$('#advancedSettings');extras.replaceChildren();
 for(const [key,spec] of Object.entries(result.schema||{})){
  if($('#settingsForm').elements[key])continue;
  const label=element('label',key.replaceAll('_',' ')+(result.restart_fields.includes(key)?' · RESTART':''));
  const field=element(spec.type==='array'?'textarea':'input');field.name=key;
  if(spec.type==='array'){field.rows=3}else{field.type=spec.type==='boolean'?'checkbox':['integer','number'].includes(spec.type)?'number':'text';if(spec.minimum!==undefined)field.min=spec.minimum;if(spec.maximum!==undefined)field.max=spec.maximum;if(spec.type==='number')field.step='0.001';if(spec.maxLength)field.maxLength=spec.maxLength}
  label.append(field);extras.append(label);if(spec.description)extras.append(element('p',spec.description,'hint'));
 }
 for(const [key,value] of Object.entries(result.values)){const field=$('#settingsForm').elements[key];if(field.type==='checkbox')field.checked=value;else field.value=Array.isArray(value)?value.join('\\n'):value}
 $('#settingsForm').dataset.schema=JSON.stringify(result.schema||{});''')
s=s.replace("$('#settingsMessage').textContent=result.notes;", "$('#settingsMessage').textContent=result.notes+' Pending restart: '+(result.restart_pending.join(', ')||'None');")
s=s.replace("Object.entries(result.deployment)", "Object.entries({...result.deployment,...Object.fromEntries(Object.entries(result.active_restart||{}).map(([k,v])=>['active_'+k,v]))})")
s=s.replace("const form=e.target,data={};for(const key of ['max_cameras','quota_gb','retention_days','session_hours'])data[key]=Number(form.elements[key].value);\n for(const key of ['default_recording','default_motion','default_ai'])data[key]=form.elements[key].checked;", '''const form=e.target,data={},schema=JSON.parse(form.dataset.schema||'{}');
 for(const [key,spec] of Object.entries(schema)){const field=form.elements[key];data[key]=spec.type==='boolean'?field.checked:spec.type==='array'?field.value.split('\\n').map(x=>x.trim()).filter(Boolean):['integer','number'].includes(spec.type)?Number(field.value):field.value}''')
s=s.replace("Existing sessions and camera feature settings stay unchanged.", "Network changes affect future enrollment. RESTART fields may change access or execute trusted local FFmpeg/model files after restart. Existing sessions/camera features stay unchanged.")
s=s.replace("try{await api('/settings',{method:'PUT',body:JSON.stringify(data)});if(!currentUser)return;$('#settingsMessage').textContent='Saved. Settings persist across backend restarts.'}", "try{const saved=await api('/settings',{method:'PUT',body:JSON.stringify(data)});if(!currentUser)return;$('#settingsMessage').textContent='Saved. Pending restart: '+(saved.restart_pending.join(', ')||'None')+'. Reload Settings to review active values.'}")
s=s.replace("'settingsHosts','deploymentSettings']", "'settingsHosts','deploymentSettings','recordingDiagnostics','advancedSettings']")
pos=s.index("$('#allSessions').onchange=")
s=s[:pos]+'''$('#refreshTab').onclick=async()=>{
 $('#refreshTab').disabled=true;
 try{if(activeTab==='settings'){if(confirm('Discard unsaved edits and reload Settings?'))await loadSettings()}else{await refresh(true);if(activeTab==='recordings'&&currentUser?.role==='admin')await loadRecordingDiagnostics()}}
 catch(error){notice(error.message)}finally{$('#refreshTab').disabled=false}
};
async function loadRecordingDiagnostics(){
 const version=generation;const r=await api('/recording-diagnostics');if(!currentUser||generation!==version)return;
 const list=$('#recordingDiagnostics');list.replaceChildren();
 list.append(element('p',r.encoder_message),element('p','Storage writable: '+r.storage_writable+' · Free: '+r.free_mb+' MiB · Required reserve: '+r.minimum_free_mb+' MiB · Segment: '+r.segment_seconds+' s'),element('p','FFmpeg: '+(r.ffmpeg_path||'not found')+' · Media: '+r.media_directory,'muted'),element('p',r.note,'muted'));
 for(const c of r.cameras){const row=element('div',undefined,'row');row.append(element('strong',c.name+' · '+c.stream_status+' · '+c.recording_status),element('span',c.hint));
 if(c.enabled)row.append(action('Finalize / reconnect',async()=>{if(confirm('Briefly interrupt this camera to finish its current segment and reconnect?')){const result=await api('/cameras/'+c.id+'/finalize',{method:'POST'});notice(result.message);await loadRecordingDiagnostics();await refresh(true)}}));list.append(row)}
}
$('#diagnoseRecording').onclick=async()=>{try{await loadRecordingDiagnostics()}catch(e){notice(e.message)}};
$('#testRecording').onclick=async()=>{
 $('#testRecording').disabled=true;$('#recordingTestResult').textContent='Testing temporary synthetic frames → H.264 encoding → decoding…';
 try{const r=await api('/recording-self-test',{method:'POST'});if(currentUser)$('#recordingTestResult').textContent=r.message}catch(e){$('#recordingTestResult').textContent=e.message}finally{$('#testRecording').disabled=false}
};
document.querySelectorAll('.clearData').forEach(button=>button.onclick=async()=>{
 const kind=button.dataset.kind,phrase={logs:'CLEAR LOGS',events:'CLEAR ACTIVITY',recordings:'DELETE RECORDINGS'}[kind];
 if(prompt('Permanently clear '+kind+'? Security audit history is retained. In-progress recordings are not deleted, and new data can appear. Type '+phrase+' to confirm:')!==phrase)return;
 button.disabled=true;
 try{const r=await api('/maintenance/'+kind,{method:'POST',body:JSON.stringify({confirmation:phrase})});const message=r.message+' Deleted: '+r.deleted+'; failed: '+r.failed;notice(message);$('#maintenanceMessage').textContent=message;await refresh(true)}catch(e){notice(e.message)}finally{button.disabled=false}
});
''' +s[pos:]
p.write_text(s)
Path('/home/user/settings-ui.js').write_text(s.split('<!--SCRIPT\n')[1].split('\nENDSCRIPT-->')[0])
