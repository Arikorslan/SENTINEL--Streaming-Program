"""Isolated Arena preview wrapper; does not change the shipped application."""
import os
from pathlib import Path
os.environ['SENTINEL_DATA'] = '/home/user/.sentinel-preview'
os.environ['SENTINEL_COOKIE_SECURE'] = '1'
sandbox = os.environ['E2B_SANDBOX_ID']
os.environ['SENTINEL_ORIGINS'] = f'https://8000-{sandbox}.e2b.app'
from server.app import app

@app.middleware('http')
async def preview_embedding(request, call_next):
    response = await call_next(request)
    # Preview-only: permit embedding in the Arena viewer. Production remains DENY.
    if 'x-frame-options' in response.headers:
        del response.headers['x-frame-options']
    if 'content-security-policy' in response.headers:
        response.headers['content-security-policy'] = response.headers['content-security-policy'].replace("frame-ancestors 'none'; ", '')
    cookie = response.headers.get('set-cookie')
    if cookie:
        response.headers['set-cookie'] = cookie.replace('SameSite=strict', 'SameSite=none') + '; Partitioned'
    return response
