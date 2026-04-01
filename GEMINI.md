# GEMINI.md - Contexto del Proyecto: API de Momios Mexicanos

Este documento sirve como guía contextual para Gemini CLI y otros agentes que interactúen con este repositorio. Define la visión, arquitectura y estándares de operación.

## 1. Visión del Proyecto
**Objetivo:** Crear un repositorio histórico robusto de cuotas (odds) de casas de apuestas mexicanas (iniciando con Caliente.mx) para alimentar modelos predictivos y validar estrategias de inversión mediante Closing Line Value (CLV).

**Filosofía:** "Los datos no capturados hoy se pierden para siempre". Prioridad absoluta a la acumulación de datos crudos (Raw Data) sobre la lógica de procesamiento complejo.

---

## 2. Stack Tecnológico
- **Lenguaje:** Python 3.11+
- **Entorno:** `uv` (Virtualenv en `.venv/`)
- **Scraping:** Playwright (con `playwright-stealth` y proxies residenciales)
- **Base de Datos:** Google BigQuery (Dataset: `odds`)
- **Infraestructura:** GCP (Cloud Run Jobs + Cloud Scheduler)
- **Notificaciones:** SMTP (Gmail App Password)

---

## 3. Arquitectura (Monolito Lineal)
El sistema opera como un proceso único en Cloud Run:
1. **Orquestador (`main.py`)**: Coordina el flujo.
2. **Adapters (`adapters/`)**: Lógica específica por casa de apuestas (Patrón Adapter).
3. **Módulo de Calidad (`quality/`)**: Reglas de sanidad agnósticas (R1-R7).
4. **Verificador (`verifier/`)**: Compara volumen vs APIs reales (NBA/MLB).
5. **Loader (`loader/`)**: Persistencia idempotente en BigQuery.
6. **Notifier (`notifier/`)**: Reporte de ejecución vía Email.

---

## 4. Comandos Clave

### Configuración
- **Instalar dependencias:** `uv pip install -r requirements.txt`
- **Instalar navegadores:** `uv run playwright install chromium`
- **Inicializar BigQuery:** `uv run python3 scripts/init_bq.py` (Requiere `GCP_PROJECT_ID` en `.env`)

### Ejecución
- **Correr Scraper:** `uv run python3 main.py`

---

## 5. Convenciones de Desarrollo
- **Datos Crudos:** Siempre insertar el dato tal cual viene del sitio (`_raw`). La normalización ocurre en capas posteriores de BigQuery.
- **Resiliencia Parcial:** El fallo en el scraping de un evento específico NO debe detener el proceso completo.
- **Anti-Bloqueo:** No navegar sin el contexto de `stealth` y el uso de proxies residenciales configurados en `.env`.
- **Validación:** Los registros que fallan la sanidad básica van a la tabla `odds.quarantine`, nunca se descartan.

---

## 6. Estructura de Datos (BigQuery)
- **`odds.raw_snapshots`**: Tabla principal particionada por `scraped_at`.
- **`odds.quarantine`**: Registros rechazados con motivo (`rejection_reason`).

## 7. Próximos Pasos (Roadmap)
- [ ] Fase 1: Estabilización de Caliente (Burn-in de 5 días).
- [ ] Fase 2: Implementación de `adapters/betway.py`.
- [ ] Fase 3: Integración de matching de eventos entre casas.
