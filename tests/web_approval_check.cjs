// Run with node tests/web_approval_check.cjs; isolates the actual browser form handler.
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const html=fs.readFileSync('server/web/app.js','utf8');
const code=html.slice(html.indexOf("$('#cameraForm').onsubmit="),html.indexOf('\nconst titles='));
(async()=>{for(const [needed,accepted] of [[true,false],[true,true],[false,false]]){
 const calls=[],prompts=[],els={}; const $=key=>els[key]??=(key==='#cameraDialog'?{close(){}}:{});
 class FormData extends Map{constructor(){super(Object.entries({name:'Cloud',rtsp_url:'rtsp://camera.example:8554/live?token=PRIVATE',port:'8554',onvif_port:'80',usb_index:'0'}))}}
 const api=async(path,options)=>{calls.push([path,JSON.parse(options.body)]);return path.endsWith('/check')?{approval_required:needed,target:'camera.example',port:8554}:{approved:true}};
 vm.runInNewContext(code,{$,FormData,api,confirm:text=>{prompts.push(text);return accepted},refresh:async()=>{}});
 await $('#cameraForm').onsubmit({preventDefault(){},target:{reset(){}}});
 assert.equal(calls.length,needed?(accepted?3:1):2);
 assert.equal($('#saveCamera').disabled,false);
 assert.ok(prompts.every(text=>!text.includes('PRIVATE')));
 if(needed&&accepted)assert.deepEqual(calls[1],['/camera-targets/approve',{target:'camera.example',port:8554,confirmed:true}]);
}console.log('Browser form: cancel, confirm, and already-allowed flows passed.');})().catch(e=>{console.error(e);process.exit(1)});
