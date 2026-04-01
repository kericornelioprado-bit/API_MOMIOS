# Arquitectura Técnica: API de Momios Mexicanos (MVP)

---

## 1. Decisiones Arquitectónicas

Estas son las decisiones de diseño que tomamos y por qué. Sirven como registro para no re-debatirlas.

| # | Decisión | Alternativa descartada | Razón |
|---|---|---|---|
| D1 | **Monolito en Cloud Run Job** — scrape, validación, volumen check, email, todo en un solo proceso. | Desacoplar: scraper en Cloud Run + Cloud Function para validación post-ingesta. | Con 1 snapshot diario y 1 developer, un proceso lineal es más simple de monitorear y debuggear. Un solo email al final del proceso da visibilidad completa. Desacoplar introduce puntos de falla entre componentes sin beneficio proporcional. |
| D2 | **Módulo de Calidad centralizado** — los adapters solo extraen, no validan. | Cada adapter valida sus propios datos antes de entregarlos. | Las reglas de validación (rangos de odds, campos obligatorios) son agnósticas a la casa. Centralizarlas evita duplicación y garantiza que agregar una casa nueva no requiere reimplementar validación. |
| D3 | **Anti-bloqueo centralizado** — un módulo compartido configura el browser context (proxy, UA, stealth) y los adapters lo reciben ya configurado. | Cada adapter maneja su propia evasión. | Misma lógica que D2. El anti-bloqueo es ortogonal a la extracción. Un adapter solo debe saber navegar su sitio, no cómo evadir fingerprinting. |
| D4 | **Validación de volumen dentro del mismo proceso** — el check contra APIs de stats (BALLDONTLIE, MLB-StatsAPI) ocurre dentro del Cloud Run Job. | Cloud Function separada que evalúa BigQuery después de la ingesta. | La llamada al schedule API tarda < 1 segundo. No justifica infraestructura adicional. Mantener todo en un proceso = un email, una ejecución, un log. |
| D5 | **Datos crudos primero, normalización después** — BigQuery almacena raw exactamente como viene del sitio. Normalización de nombres (equipos, jugadores) se hace en una fase posterior. | Normalizar dentro del scraper antes de insertar. | Si la normalización tiene un bug, pierdes el dato original. Insertando raw, siempre puedes re-normalizar retroactivamente. Los datos crudos son el activo más valioso. |

---

## 2. Topología del Sistema

```
Cloud Scheduler (cron: 10:00 AM CT ± 15 min jitter)
        │
        ▼
Cloud Run Job (Docker: Playwright + Python 3.11)
        │
        ▼
┌─────────────────────────────────────────────────────────────┐
│  main.py (Orquestador)                                      │
│                                                             │
│  1. Inicializar ──► stealth.py (Browser Context)            │
│     │                 • Proxy residencial rotativo           │
│     │                 • User-Agent del pool                  │
│     │                 • playwright-stealth patches           │
│     │                 • Delay config (3-8s random)           │
│     │                                                       │
│  2. Scrape ──► adapters/caliente.py                         │
│     │           • Recibe browser context ya configurado      │
│     │           • Devuelve list[RawRecord]                   │
│     │           • Fallo en evento N no mata evento N+1       │
│     │                                                       │
│  3. Validar ──► quality/validator.py                        │
│     │           • Recibe list[RawRecord]                     │
│     │           • Devuelve (valid: list, quarantine: list)   │
│     │                                                       │
│  4. Verificar volumen ──► verifier/schedule_check.py        │
│     │           • Consulta juegos programados hoy            │
│     │           • Compara vs eventos scrapeados              │
│     │           • Devuelve status: OK | DEGRADED             │
│     │                                                       │
│  5. Persistir ──► loader/bigquery.py                        │
│     │           • valid → odds.raw_snapshots                 │
│     │           • quarantine → odds.quarantine               │
│     │                                                       │
│  6. Notificar ──► notifier/email_service.py                 │
│                   • Compone email con resultados de 2-5      │
│                   • SUCCESS / WARNING / ERROR                │
│                                                             │
│  try/except global: cualquier excepción no manejada         │
│  → email de error + sys.exit(1)                             │
└─────────────────────────────────────────────────────────────┘
        │                        │
        ▼                        ▼
   ┌─────────┐          ┌──────────────────┐
   │ BigQuery │          │ APIs Externas    │
   │          │          │ • BALLDONTLIE    │
   │ • odds.raw_snapshots│ • MLB-StatsAPI   │
   │ • odds.quarantine   │                  │
   └─────────┘          └──────────────────┘
```

---

## 3. Componentes

### 3.1 Orquestador (`main.py`)

Punto de entrada único. Ejecuta el flujo lineal descrito en la topología. Su lógica es exclusivamente de coordinación — no contiene lógica de scraping, validación, ni notificación.

Responsabilidades:
- Leer configuración (casas activas, deportes activos, mercados por deporte).
- Iterar adapters activos, recolectar resultados.
- Agregar métricas de ejecución (duración, conteos, errores parciales).
- `try/except` global como última línea de defensa.

```python
# Pseudocódigo simplificado
async def main():
    config = load_config()
    context = await create_stealth_context(config.proxy, config.user_agents)
    
    all_valid, all_quarantine, errors = [], [], []
    
    for adapter in get_active_adapters(config):
        raw_records, adapter_errors = await adapter.scrape(context)
        errors.extend(adapter_errors)
        
        valid, quarantine = validate(raw_records)
        all_valid.extend(valid)
        all_quarantine.extend(quarantine)
    
    volume_status = check_schedule_volume(config.sports, all_valid)
    
    load_to_bigquery(all_valid, all_quarantine)
    
    send_report(all_valid, all_quarantine, errors, volume_status)
```

### 3.2 Anti-Bloqueo (`stealth/`)

Módulo centralizado que construye el browser context de Playwright con todas las medidas de evasión. Los adapters nunca configuran esto — reciben el context listo.

**`stealth/context_factory.py`** — Crea el browser context:
- Proxy residencial rotativo (BrightData o similar, ~$10/mes).
- User-Agent aleatorio de un pool de 15+ strings reales.
- `playwright-stealth` para parchear: `navigator.webdriver`, `chrome.runtime`, `plugins`, `languages`.
- Viewport y locale configurados para parecer navegador mexicano real.

**`stealth/rate_limiter.py`** — Controla ritmo de navegación:
- Delay aleatorio entre requests: uniforme(3s, 8s).
- Delay adicional antes de navegar a la página de props de un evento.
- Jitter de ±15 minutos en la hora de ejecución (configurado en Cloud Scheduler).

**`stealth/user_agents.py`** — Pool estático de User-Agent strings:
- Chrome 120-125 en Windows 10/11.
- Chrome 120-125 en macOS Ventura/Sonoma.
- Firefox 121-125 en Windows/macOS.
- Rotación por sesión (no por request).

### 3.3 Adapters (`adapters/`)

Cada adapter implementa el contrato definido por `BaseAdapter`. Su única responsabilidad es hablar con su casa de apuestas y devolver datos crudos en el formato `RawRecord`.

**Contrato:**

```python
@dataclass
class RawRecord:
    """Contrato entre adapters y el resto del sistema.
    Todos los campos *_raw se almacenan tal cual vienen del sitio."""
    
    sportsbook: str            # 'caliente', 'betway'
    sport: str                 # 'nba', 'mlb', 'nfl'
    event_name_raw: str        # "Lakers vs Warriors"
    market_type: str           # 'moneyline', 'spread', 'over_under', 'prop'
    selection_raw: str         # "Lakers ML", "LeBron James Over 25.5"
    odds_american: int | None  # -110, +250
    odds_decimal: float | None # 1.91, 3.50
    line: float | None         # -3.5, 220.5, 25.5
    player_name_raw: str | None  # "LeBron James" (NULL para mercados de equipo)
    stat_type_raw: str | None    # "points", "rebounds" (NULL para mercados de equipo)
    metadata: dict             # {period, is_live, prop_category, ...}


class BaseAdapter(ABC):
    """Contrato que cada casa de apuestas implementa."""
    
    @abstractmethod
    async def scrape(self, context: BrowserContext) -> tuple[list[RawRecord], list[str]]:
        """
        Retorna:
          - list[RawRecord]: registros extraídos exitosamente.
          - list[str]: errores no fatales (eventos que fallaron individualmente).
        
        Invariantes:
          - Si el evento N falla, el adapter continúa con N+1.
          - El adapter NUNCA lanza excepciones por fallos de eventos individuales.
          - Excepciones solo para fallos catastróficos (site down, CAPTCHA, etc.)
        """
        pass
```

**`adapters/caliente.py`:**
- Approach primario: interceptar requests XHR/Fetch para obtener JSON de la API interna.
- Approach fallback: DOM parsing si no hay API interna o si los props requieren interacción.
- Navega por deporte → lista de eventos → por cada evento, extrae mercados principales → navega a props.
- Implementa manejo de fallos parciales: `try/except` por evento individual, acumula errores.

```python
# Manejo de fallos parciales dentro del adapter
async def scrape(self, context: BrowserContext) -> tuple[list[RawRecord], list[str]]:
    records, errors = [], []
    events = await self._get_event_list(context)
    
    for event in events:
        try:
            await rate_limiter.wait()  # Delay aleatorio
            event_records = await self._scrape_event(context, event)
            records.extend(event_records)
        except Exception as e:
            errors.append(f"Event {event['name']}: {str(e)}")
            continue  # Siguiente evento, no morir
    
    return records, errors
```

### 3.4 Módulo de Calidad (`quality/`)

Recibe la lista completa de `RawRecord` de todos los adapters. Aplica validaciones y separa registros válidos de cuarentena.

**`quality/validator.py`:**

```python
@dataclass
class ValidationResult:
    valid: list[RawRecord]
    quarantine: list[tuple[RawRecord, str]]  # (record, rejection_reason)
    stats: dict  # {"total": 500, "valid": 485, "quarantine": 15, "reasons": {...}}


def validate(records: list[RawRecord]) -> ValidationResult:
    """Aplica todas las reglas de sanidad. Nunca descarta datos."""
    ...
```

**Reglas de validación:**

| # | Regla | Campo | Condición inválida | `rejection_reason` |
|---|---|---|---|---|
| R1 | Odds americanas en rango | `odds_american` | `abs(value) < 100` o `value == 0` | `odds_american_out_of_range` |
| R2 | Odds decimales positivas | `odds_decimal` | `value <= 1.0` | `odds_decimal_invalid` |
| R3 | Evento tiene equipos | `event_name_raw` | Vacío o no parseable a 2 equipos | `missing_teams` |
| R4 | Props tienen jugador | `player_name_raw` | NULL o vacío cuando `market_type == 'prop'` | `prop_missing_player` |
| R5 | Props tienen stat type | `stat_type_raw` | NULL o vacío cuando `market_type == 'prop'` | `prop_missing_stat_type` |
| R6 | Línea numérica válida | `line` | NULL cuando `market_type` requiere línea (spread, o/u, prop) | `missing_line` |
| R7 | Sin duplicados exactos | todos los campos | Registro idéntico ya existe en este snapshot | `duplicate_in_snapshot` |

**Orden de aplicación:** R1-R6 se aplican en paralelo (un registro puede fallar múltiples reglas, se reporta la primera). R7 se aplica al final sobre los registros que pasaron R1-R6.

### 3.5 Schedule Verifier (`verifier/`)

Determina si el volumen scrapeado es coherente con la realidad deportiva del día.

**`verifier/schedule_check.py`:**

```python
@dataclass
class VolumeStatus:
    status: str          # 'OK', 'DEGRADED', 'NO_GAMES'
    details: dict        # Por deporte: {expected: 8, scraped: 3, pct: 37.5}

def check_volume(sports: list[str], valid_records: list[RawRecord]) -> VolumeStatus:
    """
    Para cada deporte activo:
      1. Consultar API de stats para juegos programados hoy.
      2. Contar eventos únicos scrapeados para ese deporte.
      3. Si scraped < 60% de expected → DEGRADED.
      4. Si no hay juegos programados → NO_GAMES (no es warning).
    """
    ...
```

**APIs consultadas:**

| Deporte | Endpoint | Campos usados |
|---|---|---|
| NBA | `api.balldontlie.io/v1/games?dates[]=YYYY-MM-DD` | Conteo de juegos |
| MLB | `statsapi.mlb.com/api/v1/schedule?sportId=1&date=MM/DD/YYYY` | `totalGames` |
| NFL | `site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard` | Conteo de eventos (futuro) |

**Umbral de degradación:** 60% del volumen esperado. Configurable en `config/thresholds.yaml`. Se ajustará durante el burn-in de 5 días post-deploy.

### 3.6 Loader (`loader/`)

Inserta datos en BigQuery. Operación idempotente por `snapshot_id`.

**`loader/bigquery.py`:**
- `load_valid(records, snapshot_id)` → inserta en `odds.raw_snapshots`.
- `load_quarantine(records, snapshot_id)` → inserta en `odds.quarantine`.
- Usa `bigquery.Client.insert_rows_json()` para inserción directa.
- Si la inserción falla, loguea el error pero no mata el proceso (el email de reporte incluirá el fallo de inserción).

### 3.7 Notifier (`notifier/`)

Compone y envía un email de reporte. Reutiliza la infraestructura SMTP del Oráculo NBA.

**`notifier/email_service.py`:**

| Tipo | Subject | Contenido |
|---|---|---|
| **SUCCESS** | `[MOMIOS] ✅ Snapshot OK — {fecha}` | Registros por deporte y mercado. Duración. Quarantine count (si > 0). |
| **WARNING** | `[MOMIOS] ⚠️ Scrape Degradado — {fecha}` | Volumen esperado vs obtenido por deporte. Errores parciales de adapters. |
| **ERROR** | `[MOMIOS] 🔴 Fallo Crítico — {fecha}` | Excepción con stacktrace. Último paso exitoso. Datos parciales insertados (si los hubo). |

Lógica de selección de tipo:
```
Si hubo excepción no manejada     → ERROR
Si volume_status == 'DEGRADED'    → WARNING
Si quarantine > 20% de total      → WARNING
Else                              → SUCCESS
```

---

## 4. Modelo de Datos (BigQuery)

### `odds.raw_snapshots` — Particionada por `scraped_at`, clustered por `sportsbook, sport`

```sql
CREATE TABLE odds.raw_snapshots (
    snapshot_id       STRING NOT NULL,
    scraped_at        TIMESTAMP NOT NULL,
    sportsbook        STRING NOT NULL,
    sport             STRING NOT NULL,
    event_name_raw    STRING NOT NULL,
    market_type       STRING NOT NULL,
    selection_raw     STRING NOT NULL,
    odds_american     INT64,
    odds_decimal      FLOAT64,
    line              FLOAT64,
    player_name_raw   STRING,
    stat_type_raw     STRING,
    metadata_json     STRING
)
PARTITION BY DATE(scraped_at)
CLUSTER BY sportsbook, sport;
```

### `odds.quarantine`

```sql
CREATE TABLE odds.quarantine (
    quarantine_id     STRING NOT NULL,
    snapshot_id       STRING NOT NULL,
    scraped_at        TIMESTAMP NOT NULL,
    sportsbook        STRING NOT NULL,
    raw_data_json     STRING NOT NULL,
    rejection_reason  STRING NOT NULL
)
PARTITION BY DATE(scraped_at);
```

---

## 5. Estructura de Directorios

```
momios-api/
├── Dockerfile                  # Base: mcr.microsoft.com/playwright/python:v1.40.0-jammy
├── requirements.txt
├── main.py                     # Orquestador — punto de entrada
│
├── config/
│   ├── sportsbooks.yaml        # Casas activas, URLs base, flags
│   ├── sports.yaml             # Deportes activos, mercados por deporte
│   └── thresholds.yaml         # Umbrales de validación y volumen
│
├── stealth/
│   ├── __init__.py
│   ├── context_factory.py      # Crea BrowserContext con proxy + stealth
│   ├── rate_limiter.py         # Delays aleatorios entre requests
│   └── user_agents.py          # Pool de User-Agent strings
│
├── adapters/
│   ├── __init__.py
│   ├── base.py                 # BaseAdapter ABC + RawRecord dataclass
│   ├── caliente.py             # Adapter Caliente (Fase 1)
│   └── betway.py               # Adapter Betway MX (Fase 2)
│
├── quality/
│   ├── __init__.py
│   └── validator.py            # Reglas de sanidad + de-dup
│
├── verifier/
│   ├── __init__.py
│   └── schedule_check.py       # Check de volumen vs APIs de stats
│
├── loader/
│   ├── __init__.py
│   └── bigquery.py             # Insert a BigQuery (raw + quarantine)
│
├── notifier/
│   ├── __init__.py
│   └── email_service.py        # Compone y envía reportes SMTP
│
└── tests/
    ├── test_validator.py       # Unit tests para reglas de validación
    ├── test_caliente.py        # Tests del adapter (con mocks)
    └── test_schedule_check.py  # Tests del verifier
```

---

## 6. Estrategia Anti-Bloqueo

| Capa | Mecanismo | Implementación |
|---|---|---|
| **Red** | Proxy residencial rotativo | BrightData residential (~$10/mes, ~2-5 GB). Configurado en `context_factory.py`. |
| **Identidad** | User-Agent rotation | Pool de 15+ UAs reales. Rotación por sesión (1 UA por ejecución completa). |
| **Browser** | playwright-stealth | Parchea: `navigator.webdriver`, `chrome.runtime`, `plugins`, `languages`, `permissions`. |
| **Ritmo** | Delays aleatorios | 3-8 segundos entre páginas. Delay extra antes de props. |
| **Horario** | Jitter en ejecución | Cloud Scheduler a las 10:00 AM CT con ±15 min de variación. |
| **Comportamiento** | Viewport y locale | Resolución 1920x1080, locale `es-MX`, timezone `America/Mexico_City`. |
| **Defensa** | Detección de CAPTCHA/403 | Si se detecta → abortar casa, loguear, reportar en email. No resolver. |

---

## 7. Configuración

### `config/sportsbooks.yaml`
```yaml
sportsbooks:
  caliente:
    enabled: true
    base_url: "https://caliente.mx/apuestas-deportivas"
    sports:
      nba:
        path: "/basketball/nba/"
        markets: [moneyline, spread, over_under, prop]
      mlb:
        path: "/baseball/mlb/"
        markets: [moneyline, spread, over_under, prop]
  betway:
    enabled: false  # Fase 2
    base_url: "https://betway.com.mx"
```

### `config/thresholds.yaml`
```yaml
validation:
  min_odds_american_abs: 100
  min_odds_decimal: 1.01
  max_quarantine_pct: 0.20         # > 20% quarantine → WARNING

volume:
  degraded_threshold_pct: 0.60     # < 60% de juegos esperados → DEGRADED
  
rate_limiting:
  min_delay_seconds: 3
  max_delay_seconds: 8
  props_extra_delay_seconds: 2
```

---

## 8. Flujo de Ejecución Detallado

```
10:00 AM CT (± jitter)
│
├─ 1. Cargar config (sportsbooks.yaml, thresholds.yaml)
├─ 2. Crear browser context (stealth + proxy + UA)
│
├─ 3. Para cada adapter activo:
│     ├─ Navegar a lista de eventos del deporte
│     ├─ Para cada evento:
│     │   ├─ try:
│     │   │   ├─ Esperar delay aleatorio (3-8s)
│     │   │   ├─ Extraer mercados principales (ML, spread, O/U)
│     │   │   ├─ Navegar a props (+ delay extra)
│     │   │   ├─ Extraer props de jugador
│     │   │   └─ Agregar RawRecords a lista
│     │   └─ except:
│     │       └─ Loguear error, agregar a lista de errores, continuar
│     └─ Retornar (records, errors)
│
├─ 4. Pasar todos los records por quality/validator.py
│     ├─ Aplicar reglas R1-R6 por registro
│     ├─ Aplicar R7 (de-dup) sobre los válidos
│     └─ Retornar (valid, quarantine, stats)
│
├─ 5. Consultar schedule del día
│     ├─ NBA: BALLDONTLIE → N juegos programados
│     ├─ MLB: MLB-StatsAPI → M juegos programados
│     └─ Comparar vs eventos únicos en valid → status
│
├─ 6. Insertar en BigQuery
│     ├─ valid → odds.raw_snapshots
│     └─ quarantine → odds.quarantine
│
├─ 7. Componer y enviar email
│     └─ SUCCESS / WARNING / ERROR según reglas de selección
│
└─ 8. sys.exit(0) o sys.exit(1)
```

---

## 9. Dependencias Principales

```
# requirements.txt (core)
playwright==1.40.0
playwright-stealth==1.0.6
google-cloud-bigquery==3.x
google-cloud-secret-manager==2.x
pyyaml==6.x
```

---

## 10. Ruta de Escalamiento (Post-MVP)

Cuando se necesite subir frecuencia o agregar casas:

| Cambio | Qué se modifica | Qué NO se modifica |
|---|---|---|
| Agregar Betway | Nuevo archivo `adapters/betway.py` + habilitar en `sportsbooks.yaml` | Orquestador, quality, verifier, loader, notifier |
| Subir a cada 15 min | Cambiar cron en Cloud Scheduler | Todo el código (ya es stateless) |
| Agregar NFL | Nueva entrada en `sportsbooks.yaml` + paths en adapter | Orquestador, quality, loader |
| API REST pública | Capa FastAPI encima de BigQuery (proyecto separado) | Todo el scraper (son sistemas independientes) |