import asyncio
import re
from datetime import datetime
from typing import List, Tuple, Optional
from playwright.async_api import BrowserContext, Page, ElementHandle
from adapters.base import BaseAdapter, RawRecord
import random

class CalienteAdapter(BaseAdapter):
    def __init__(self, snapshot_id: str, scraped_at: str):
        self.snapshot_id = snapshot_id
        self.scraped_at = scraped_at
        self.base_url = "https://sports.caliente.mx/es_MX"

    async def scrape(self, context: BrowserContext) -> Tuple[List[RawRecord], List[str]]:
        records: List[RawRecord] = []
        errors: List[str] = []
        
        # Deportes a scrapear (podrían venir de config)
        sports_to_scrape = [
            {"name": "nba", "url": f"{self.base_url}/NBA"},
            {"name": "mlb", "url": f"{self.base_url}/MLB"}
        ]

        for sport_cfg in sports_to_scrape:
            sport_name = sport_cfg["name"]
            sport_url = sport_cfg["url"]
            
            try:
                print(f"[{sport_name}] Iniciando scrape de lista de eventos: {sport_url}")
                page = await context.new_page()
                
                # Paso 1: Obtener lista de eventos
                await page.goto(sport_url, wait_until="domcontentloaded", timeout=60000)
                # Espera extra para Cloudflare y renderizado
                await asyncio.sleep(random.uniform(5, 10))
                
                # Intentar encontrar la tabla de eventos
                await page.wait_for_selector("table.coupon.us-layout", timeout=20000)
                
                event_links = await self._get_event_links(page)
                print(f"[{sport_name}] Se encontraron {len(event_links)} eventos.")
                
                # Extraer mercados principales de la lista (opcional, pero el PRD lo pide)
                # Por ahora nos enfocamos en el flujo completo por evento
                
                for event_url in event_links:
                    try:
                        # Delay aleatorio entre eventos (PRD: 3-8s)
                        await asyncio.sleep(random.uniform(3, 8))
                        
                        event_records = await self._scrape_event_details(context, event_url, sport_name)
                        records.extend(event_records)
                        print(f"  -> {event_url}: {len(event_records)} registros extraídos.")
                    except Exception as e:
                        err_msg = f"Error en evento {event_url}: {str(e)}"
                        print(f"  [ERROR] {err_msg}")
                        errors.append(err_msg)
                
                await page.close()
                
            except Exception as e:
                err_msg = f"Error fatal en deporte {sport_name}: {str(e)}"
                print(f"[CRITICAL] {err_msg}")
                errors.append(err_msg)

        return records, errors

    async def _get_event_links(self, page: Page) -> List[str]:
        """Extrae las URLs de detalle de cada evento desde la lista principal."""
        links = await page.evaluate("""() => {
            const anchors = Array.from(document.querySelectorAll('td.event-name a'));
            return anchors.map(a => a.href).filter(href => href.includes('/es_MX/t/'));
        }""")
        return list(set(links)) # De-duplicar

    async def _scrape_event_details(self, context: BrowserContext, url: str, sport: str) -> List[RawRecord]:
        """Navega al detalle del evento y extrae mercados principales y props."""
        page = await context.new_page()
        records = []
        
        try:
            await page.goto(url, wait_until="domcontentloaded", timeout=45000)
            await asyncio.sleep(random.uniform(2, 4))
            
            # 1. Nombre del evento (Título)
            event_name_raw = await page.title()
            # Limpiar título (Caliente suele poner "Evento | Apuestas | Caliente.mx")
            event_name_raw = event_name_raw.split('|')[0].strip()

            # 2. Extraer todos los botones de odds disponibles en la página
            # El documento de investigación dice que el patrón es universal
            buttons = await page.query_selector_all('button[name="add-to-slip"]')
            
            for btn in buttons:
                record = await self._extract_record_from_button(btn, event_name_raw, sport)
                if record:
                    records.append(record)
                    
        finally:
            await page.close()
            
        return records

    async def _extract_record_from_button(self, btn: ElementHandle, event_name: str, sport: str) -> Optional[RawRecord]:
        """Extrae la información de un botón de cuotas individual."""
        try:
            # Obtener clases para extraer IDs
            cls_attr = await btn.get_attribute("class") or ""
            
            # Regex para IDs (según sección 6 de investigación)
            ev_id = re.search(r'ev-(\d+)', cls_attr)
            mkt_id = re.search(r'mkt-(\d+)', cls_attr)
            seln_id = re.search(r'seln-(\d+)', cls_attr)
            
            # Metadata inicial
            metadata = {
                "event_id": ev_id.group(1) if ev_id else None,
                "market_id": mkt_id.group(1) if mkt_id else None,
                "selection_id": seln_id.group(1) if seln_id else None
            }

            # Título del botón contiene la selección y línea (ej: "Over 23.5")
            title = await btn.get_attribute("title") or ""
            
            # Extraer odds de los spans internos
            odds_us_text = await btn.inner_text(".price.us")
            odds_dec_text = await btn.inner_text(".price.dec")
            line_text = await btn.inner_text(".seln-hcap")
            
            # Determinar market_type y props (Heurística basada en el contexto del botón)
            # Para el MVP, intentamos identificar si es prop buscando el contenedor cercano
            parent_section = await btn.evaluate_handle("el => el.closest('.expander.efav-section')")
            is_prop = False
            stat_type_raw = None
            player_name_raw = None
            
            if parent_section:
                header = await parent_section.query_selector("h6.expander-button")
                if header:
                    stat_type_raw = await header.inner_text()
                    stat_type_raw = stat_type_raw.strip()
                    if "Jugador" in stat_type_raw or "Anotador" in stat_type_raw:
                        is_prop = True
                
                if is_prop:
                    # Buscar nombre del jugador en el mismo contenedor de prop
                    player_container = await btn.evaluate_handle("el => el.closest('.player-props')")
                    if player_container:
                        # Encontrar el div players-name asociado (esto es tricky en el DOM)
                        # Simplificación: buscar el players-name previo más cercano
                        player_name_raw = await btn.evaluate("""el => {
                            const col = el.closest('.players-column');
                            if (!col) return null;
                            const row = col.parentElement;
                            const nameDiv = row.querySelector('.players-name');
                            return nameDiv ? nameDiv.innerText.strip() : null;
                        }""")

            # Limpieza y conversión
            try:
                odds_american = int(odds_us_text.replace(',', '')) if odds_us_text else None
            except: odds_american = None
                
            try:
                odds_decimal = float(odds_dec_text) if odds_dec_text else None
            except: odds_decimal = None
            
            try:
                # La línea puede venir en el span hcap o en el title
                line = float(line_text) if line_text else None
                if line is None and title:
                    # Regex para extraer número del title (ej: "Over 23.5")
                    line_match = re.search(r'(\d+\.?\d*)', title)
                    if line_match:
                        line = float(line_match.group(1))
            except: line = None

            return RawRecord(
                snapshot_id=self.snapshot_id,
                scraped_at=self.scraped_at,
                sportsbook="caliente",
                sport=sport,
                event_name_raw=event_name,
                market_type="prop" if is_prop else "unknown", # El validador/normalizador lo arreglará
                selection_raw=title,
                odds_american=odds_american,
                odds_decimal=odds_decimal,
                line=line,
                player_name_raw=player_name_raw,
                stat_type_raw=stat_type_raw,
                metadata_json=None # Se puede serializar el dict metadata aquí
            )

        except Exception as e:
            # print(f"Error extrayendo botón: {e}")
            return None
