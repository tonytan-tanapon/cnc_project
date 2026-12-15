@echo off

call venv\Scripts\activate

set ENABLE_SCHEDULER=0
set ENABLE_PDF_MONITOR=1

python -m uvicorn main:app --host 0.0.0.0 --port 9000 --reload