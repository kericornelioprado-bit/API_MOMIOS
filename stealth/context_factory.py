import random
from typing import Dict, Any, List, Optional
from playwright.async_api import async_playwright, BrowserContext, Browser
import os

try:
    from playwright_stealth import stealth_async
except ImportError:
    stealth_async = None

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:121.0) Gecko/20100101 Firefox/121.0"
]

async def create_stealth_context(browser: Browser, config: Dict[str, Any]) -> BrowserContext:
    """
    Crea un BrowserContext con medidas de evasión.
    """
    # Selección de User-Agent
    ua = random.choice(USER_AGENTS)
    
    # Configuración de Proxy (opcional)
    proxy = config.get("proxy")
    # Formato esperado: {"server": "...", "username": "...", "password": "..."}
    
    context = await browser.new_context(
        user_agent=ua,
        viewport={"width": 1920, "height": 1080},
        locale="es-MX",
        timezone_id="America/Mexico_City",
        proxy=proxy
    )
    
    # Aplicar Stealth si está disponible
    # Nota: El stealth se aplica por página, pero aquí configuramos el contexto
    return context

async def init_page(context: BrowserContext):
    """Inicializa una página con stealth."""
    page = await context.new_page()
    if stealth_async:
        try:
            await stealth_async(page)
        except Exception as e:
            print(f"Advertencia: No se pudo aplicar stealth_async: {e}")
    return page
