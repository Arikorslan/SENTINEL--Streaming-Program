Sentinel Windows launcher fix (for v0.1.8)

1. Close the failed launcher.
2. Extract this ZIP.
3. Copy scripts/manage.py over scripts/manage.py in your EXISTING Sentinel folder.
   For example: C:\Users\JOHN\Downloads\SVR\sentinel\scripts\manage.py
4. Run start-server.bat again. Keep its window open.
5. Wait for "Uvicorn running on http://127.0.0.1:8000", then open that URL.

This patch changes only the launcher. It preserves installation settings, the
virtual environment, camera records, passwords and the encryption key.
It uses subprocess with shell=False and Windows argument quoting instead of
os.execve on Windows. Linux retains its exec-based launcher.
Backend, desktop and administrator launch commands share the fix.

The fix has automated argument/exit-status tests. Native Windows verification
must still be performed on your machine.
