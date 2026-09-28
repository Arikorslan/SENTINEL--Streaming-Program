// Execute the real device-token dialog handlers without storing credentials.
const fs=require('fs'),vm=require('vm'),assert=require('assert/strict');
const els={};const $=id=>els[id]??={value:'',textContent:'',opened:0,showModal(){this.opened++},close(){this.onclose?.()}};
const context=vm.createContext({$,currentUser:{role:'admin'},sessionGeneration:1});
vm.runInContext(fs.readFileSync('server/web/agents.js','utf8'),context);
vm.runInContext("showDeviceToken({name:'Test',id:'test-id',token:'TEST-ONLY'},1)",context);
assert.equal($('#agentToken').value,'TEST-ONLY');assert.equal($('#agentTokenDialog').opened,1);
$('#closeAgentToken').onclick();assert.equal($('#agentToken').value,'');
context.sessionGeneration=2;
vm.runInContext("showDeviceToken({name:'Late',id:'late-id',token:'LATE-TEST'},1)",context);
assert.equal($('#agentToken').value,'');assert.equal($('#agentTokenDialog').opened,1);
context.currentUser=null;
vm.runInContext("showDeviceToken({name:'Logged out',id:'late-id',token:'LATE-TEST'},2)",context);
assert.equal($('#agentToken').value,'');
console.log('Device dialog: immediate close clear, sessionGeneration guard, and logged-out response rejection passed.');
