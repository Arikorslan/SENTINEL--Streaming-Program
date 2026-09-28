import json
from pathlib import Path
from playwright.sync_api import sync_playwright
p=Path('/home/user/.sentinel-qa20');password=json.loads((p/'qa.json').read_text())['password']
errors=[]
with sync_playwright() as pw:
 browser=pw.chromium.launch(headless=True,args=['--no-sandbox'])
 page=browser.new_page(viewport={'width':1440,'height':1050});page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:8767');page.locator('#loginForm [name=username]').fill('qa-admin');page.locator('#loginForm [name=password]').fill(password);page.locator('#loginForm button').click()
 page.locator('#shell').wait_for(state='visible');page.locator('#devicesNav').click()
 page.once('dialog',lambda d:d.accept('QA no-camera laptop'));page.locator('#enrollDevice').click()
 page.locator('#agentTokenDialog').wait_for(state='visible');token=page.locator('#agentToken').input_value();assert len(token)>32
 page.locator('#closeAgentToken').click();assert page.locator('#agentToken').input_value()==''
 page.get_by_text('QA no-camera laptop',exact=True).wait_for()
 import httpx
 h={'Authorization':'Bearer '+token,'X-Sentinel-Client':'1'}
 assert httpx.post('http://127.0.0.1:8767/api/agent/heartbeat',headers=h,json={'status':'no_camera'}).status_code==200
 page.locator('#refreshTab').click();page.get_by_text('connected · no_camera',exact=False).wait_for()
 page.screenshot(path='/home/user/sentinel/docs/reports/0.2.0/devices-browser.png',full_page=True)
 page.once('dialog',lambda d:d.accept());page.get_by_role('button',name='Rotate / reactivate',exact=True).click()
 page.locator('#agentTokenDialog').wait_for(state='visible');new=page.locator('#agentToken').input_value();assert new!=token
 page.locator('#closeAgentToken').click()
 assert httpx.post('http://127.0.0.1:8767/api/agent/heartbeat',headers=h,json={'status':'no_camera'}).status_code==401
 page.once('dialog',lambda d:d.accept());page.get_by_role('button',name='Revoke',exact=True).click();page.get_by_text('revoked · revoked',exact=False).wait_for()
 page.once('dialog',lambda d:d.accept());page.get_by_role('button',name='Remove',exact=True).click();page.get_by_text('QA no-camera laptop',exact=True).wait_for(state='detached')
 page.locator('#logout').click();page.locator('#login').wait_for(state='visible');assert page.locator('#agentToken').input_value()==''
 assert not errors,errors
 browser.close()
Path('/home/user/sentinel/docs/reports/0.2.0/browser.txt').write_text('Real Chromium + isolated running backend: login, Devices tab, enrollment, one-time token close/clear, actual authenticated no-camera heartbeat, status refresh, rotate rejects old credential, revoke, remove, logout clear. Zero page JavaScript exceptions. Screenshot contains no token. No physical webcam used.\n')
print('Browser lifecycle passed; zero JavaScript exceptions.')
