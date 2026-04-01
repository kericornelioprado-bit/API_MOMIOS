import asyncio
import uuid
import time
from datetime import datetime
import yaml
import os
import traceback
import sys

from stealth.context_factory import create_stealth_context
from playwright.async_api import async_playwright
from adapters.caliente import CalienteAdapter
from quality.validator import validate_records
from verifier.schedule_check import check_volume
from loader.bigquery import BigQueryLoader
from notifier.email_service import EmailService

# Configuración de variables de entorno (cargar de .env si existe)
from dotenv import load_dotenv
load_dotenv()

async def run_scraper():
    print(f"--- Iniciando Ejecución API MOMIOS ---")
    start_time = time.time()
    snapshot_id = str(uuid.uuid4())
    scraped_at = datetime.utcnow().isoformat() + "Z"
    
    # 1. Configuración (GCP Project y Dataset)
    PROJECT_ID = os.getenv("GCP_PROJECT_ID", "oracle-nba")
    DATASET_ID = os.getenv("BQ_DATASET_ID", "odds")
    
    # Configuración de Proxy (BrightData / Residential Proxy)
    proxy_server = os.getenv("PROXY_SERVER")
    proxy_config = None
    if proxy_server:
        proxy_config = {
            "server": proxy_server,
            "username": os.getenv("PROXY_USERNAME"),
            "password": os.getenv("PROXY_PASSWORD")
        }

    config = {
        "sports": ["nba", "mlb"],
        "proxy": proxy_config,
        "thresholds": {
            "volume": {"degraded_threshold_pct": 0.60}
        }
    }
    
    # 2. Inicializar Servicios
    loader = BigQueryLoader(project_id=PROJECT_ID, dataset_id=DATASET_ID)
    email_service = EmailService(
        smtp_server=os.getenv("SMTP_SERVER", "smtp.gmail.com"),
        smtp_port=int(os.getenv("SMTP_PORT", 587)),
        smtp_user=os.getenv("SMTP_USER", ""),
        smtp_pass=os.getenv("SMTP_PASS", ""),
        recipient=os.getenv("ALERT_RECIPIENT", "")
    )

    all_records = []
    all_errors = []

    try:
        async with async_playwright() as p:
            # Lanzar navegador (headless=True para Cloud Run)
            browser = await p.chromium.launch(headless=True)
            context = await create_stealth_context(browser, config)
            
            # --- FASE: ADAPTERS ---
            adapters = [
                CalienteAdapter(snapshot_id, scraped_at)
            ]
            
            for adapter in adapters:
                try:
                    records, errors = await adapter.scrape(context)
                    all_records.extend(records)
                    all_errors.extend(errors)
                except Exception as e:
                    all_errors.append(f"Fallo catastrófico en adapter: {str(e)}")
            
            # --- FASE: VALIDACIÓN ---
            print(f"Procesando {len(all_records)} registros extraídos...")
            validation_result = validate_records(all_records)
            
            # --- FASE: VOLUMEN ---
            volume_status = check_volume(config["sports"], validation_result.valid, config["thresholds"])
            
            # --- FASE: PERSISTENCIA ---
            print(f"Cargando a BigQuery: {len(validation_result.valid)} válidos, {len(validation_result.quarantine)} cuarentena.")
            try:
                loader.load_valid(validation_result.valid)
                loader.load_quarantine(validation_result.quarantine)
            except Exception as e:
                all_errors.append(f"Fallo en carga a BigQuery: {str(e)}")
            
            # --- FASE: NOTIFICACIÓN ---
            end_time = time.time()
            duration_val = end_time - start_time
            duration_str = f"{int(duration_val // 60)}m {int(duration_val % 60)}s"
            
            # Solo enviar reporte si hay datos o si hay errores
            # (Evitar spam en días sin juegos si no es warning)
            email_service.send_report(
                valid_count=len(validation_result.valid),
                quarantine_count=len(validation_result.quarantine),
                errors=all_errors,
                volume_status=volume_status,
                duration=duration_str
            )
            
            await browser.close()
            print(f"--- Ejecución Finalizada en {duration_str} ---")

    except Exception as e:
        print(f"Error fatal en orquestador: {e}")
        traceback.print_exc()
        # Enviar alerta crítica si falló todo el proceso
        try:
            email_service.send_critical_error(type(e).__name__, traceback.format_exc())
        except:
            pass
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(run_scraper())
