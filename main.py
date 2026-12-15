# main.py (organized CRUD API)
from __future__ import annotations
from datetime import datetime, timedelta
from fastapi import FastAPI, Depends, APIRouter, Request, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from routers.v1 import api_v1
from sqlalchemy import func, text
from services.pdf_reconcile import reconcile_documents

# --- Local utils & DB ---
from utils.code_generator import next_code, next_code_yearly
from database import SessionLocal, engine, get_db


from apscheduler.schedulers.background import BackgroundScheduler
from services.pay_period_auto import ensure_next_pay_period
from services.traveler_close_auto import run_traveler_close
from databaseExport import code_backup, database_backup, excel_backup
from database_import import update_lot_shippment
import os

import threading
from services.pdf_monitor import start_monitor

# PDF Monitor
pdf_monitor_thread = None
pdf_monitor_stop_event = threading.Event()


# ------------------------------
# App bootstrap
# ------------------------------


app = FastAPI(title="MFG API", version="1.0")


# ------------------------------
# Scheduler Configuration
# ------------------------------

scheduler = BackgroundScheduler(
    timezone="America/Los_Angeles",
    job_defaults={
        "coalesce": True,
        "max_instances": 1,
        "misfire_grace_time": 3600
    }
)


# ------------------------------
# Scheduler Startup
# ------------------------------
@app.on_event("startup")
def start_scheduler():

    mode = os.getenv("ENABLE_SCHEDULER", "0")

    print("ENABLE_SCHEDULER:", mode)

    # -----------------------------------
    # MODE 2: TEST BACKUP ONLY
    # -----------------------------------
    if mode == "2":

        print("Scheduler TEST mode enabled.")

        scheduler.add_job(
            database_backup,
            "date",
            run_date=datetime.now(scheduler.timezone)
            + timedelta(seconds=30),
            id="test_database_backup",
            replace_existing=True
        )

        scheduler.start()

        print("Database backup will run in 30 seconds.")

        for job in scheduler.get_jobs():
            print(f"Job: {job.id} | Next run: {job.next_run_time}")

        return

    # -----------------------------------
    # MODE 0: DISABLED
    # -----------------------------------
    if mode != "1":
        print("Scheduler disabled.")
        return

    # -----------------------------------
    # MODE 1: PRODUCTION
    # -----------------------------------

    print("Scheduler PRODUCTION mode enabled.")

    # 1. Pay Period - Every day 00:01
    scheduler.add_job(
        ensure_next_pay_period,
        "cron",
        hour=0,
        minute=1,
        id="pay_period",
        replace_existing=True
    )

    # 2. Traveler Close - Disabled
    # scheduler.add_job(
    #     run_traveler_close,
    #     "cron",
    #     hour=1,
    #     minute=0,
    #     id="traveler_close",
    #     replace_existing=True
    # )

    # 3. Database Backup - Every day 01:00
    scheduler.add_job(
        database_backup,
        "cron",
        hour=1,
        minute=0,
        id="database_export",
        replace_existing=True
    )

    # 4. Source Code Backup - Every day 01:30
    scheduler.add_job(
        code_backup,
        "cron",
        hour=1,
        minute=30,
        id="code_backup",
        replace_existing=True
    )

    # 5. Excel Backup - Every day 02:00
    scheduler.add_job(
        excel_backup,
        "cron",
        hour=2,
        minute=0,
        id="excel_backup",
        replace_existing=True
    )

    # 6. PDF Reconciliation - Every day 03:00
    scheduler.add_job(
        reconcile_documents,
        "cron",
        hour=3,
        minute=0,
        id="pdf_reconcile",
        replace_existing=True,
        max_instances=1
    )

    scheduler.start()

    print("========== SCHEDULER ==========")

    for job in scheduler.get_jobs():
        print(f"Job: {job.id} | Next run: {job.next_run_time}")

    print("===============================")

    ensure_next_pay_period()


# ------------------------------
# PDF Monitor Startup
# ------------------------------

@app.on_event("startup")
def start_pdf_monitor():

    global pdf_monitor_thread

    mode = os.getenv("ENABLE_SCHEDULER", "0")

    enabled = os.getenv(
        "ENABLE_PDF_MONITOR",
        "1" if mode == "1" else "0"
    )

    print("ENABLE_PDF_MONITOR:", enabled)

    if enabled != "1":
        print("PDF Monitor disabled.")
        return

    if (
        pdf_monitor_thread is None
        or not pdf_monitor_thread.is_alive()
    ):

        pdf_monitor_stop_event.clear()

        pdf_monitor_thread = threading.Thread(
            target=start_monitor,
            args=(pdf_monitor_stop_event,),
            name="PDFMonitor",
            daemon=True
        )

        pdf_monitor_thread.start()

        print("PDF Monitor thread started.")
# ------------------------------
# Scheduler Shutdown
# ------------------------------
# ------------------------------
# Scheduler & PDF Monitor Shutdown
# ------------------------------

@app.on_event("shutdown")
def shutdown_scheduler():

    # Stop PDF Monitor
    pdf_monitor_stop_event.set()

    if pdf_monitor_thread and pdf_monitor_thread.is_alive():

        pdf_monitor_thread.join(timeout=10)

        if pdf_monitor_thread.is_alive():
            print("PDF Monitor is still stopping.")
        else:
            print("PDF Monitor stopped.")

    # Stop Scheduler
    if scheduler.running:

        scheduler.shutdown(wait=True)

        print("Scheduler stopped.")
        
origins = [
    "http://127.0.0.1:5500",
    "http://localhost:5500",
    "http://127.0.0.1:3000",
    "http://localhost:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static & templates (optional)
try:
    app.mount("/static", StaticFiles(directory="static"), name="static")
    templates = Jinja2Templates(directory="templates")
except Exception:  # pragma: no cover
    templates = None

from fastapi.responses import HTMLResponse, RedirectResponse
@app.get("/", include_in_schema=False)
def root():
    # เปิด / แล้วให้ไป login (ง่ายสุด)
    return RedirectResponse(url="/static/manage-lot-shipment-status.html")

@app.get("/index", include_in_schema=False)
def index():
    return RedirectResponse(url="/static/index.html")

@app.get("/login", include_in_schema=False)
def login_page():
    return RedirectResponse(url="/static/login.html")

@app.get("/time-clock", include_in_schema=False)
def time_clock_page():
    return RedirectResponse(url="/static/time_clock.html")

@app.get("/index", include_in_schema=False)
def time_clock_page():
    return RedirectResponse(url="/static/travelers.html")

@app.get("/index", include_in_schema=False)
def time_clock_page():
    return RedirectResponse(url="/static/traveler_steps.html")

ui_router = APIRouter(prefix="/ui", tags=["ui"])
templates = Jinja2Templates(directory="templates")

@ui_router.get("/travelers", response_class=HTMLResponse)
def ui_travelers(request: Request):
    # หน้า list ทั้งหมด
    return templates.TemplateResponse("travelers.html", {"request": request})

@ui_router.get("/travelers/{traveler_id}/steps", response_class=HTMLResponse)
def ui_traveler_steps(traveler_id: int, request: Request):
    # หน้า list steps ของ traveler_id
    return templates.TemplateResponse(
        "traveler_steps.html",
        {"request": request, "traveler_id": traveler_id}
    )

app.include_router(api_v1, prefix="/api/v1")