@echo off
REM Starts n8n with everything StudySmart needs.
REM Usage:  start_n8n.bat https://your-tunnel-link.trycloudflare.com/
if not "%~1"=="" set WEBHOOK_URL=%~1
REM allow the "Execute Command" box (runs daily.py)
set NODES_EXCLUDE=[]
REM allow n8n to read the finished videos
set N8N_RESTRICT_FILE_ACCESS_TO=%~dp0output
n8n
