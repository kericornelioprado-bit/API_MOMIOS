# API de Momios Mexicanos — Plan Técnico
## Subproducto S1 de la Suite Predictiva Multi-Liga

---

## 1. Filosofía de Diseño

**Principio rector:** Construir para 1 snapshot diario, arquitectar para 15 minutos.

Esto significa que cada decisión de diseño contempla la frecuencia alta, pero la implementación inicial es deliberadamente simple. La diferencia entre "1 vez al día" y "cada 15 min" es solo un número en Cloud Scheduler — no un rediseño.

**Alcance tesis vs. comercial:**

| Aspecto | Tesis (ahora) | Comercial (futuro) |
|---|---|---|
| Frecuencia | 1 snapshot/día (~2 hrs antes del primer juego) | Cada 5-15 min |
| Casas | 2 (Caliente + Betway MX) | 4+ |
| Mercados | Moneyline, Spread, O/U, Props | Todos + live |
| Output | BigQuery interno | API REST pública |
| Usuarios | Solo tú | Terceros pagando |

---

## 2. Stack Tecnológico

### ¿Por qué Python + Playwright?

Las casas mexicanas son SPAs pesadas (React/Angular) — no puedes hacer `requests.get()` y parsear HTML estático. Necesitas un navegador headless que ejecute JavaScript.

| Opción | Veredicto |
|---|---|
| `requests` + BeautifulSoup | ❌ No sirve. Las páginas cargan datos vía JS/XHR después del render inicial. |
| Selenium | ⚠️ Funciona pero es lento, frágil, y el setup de drivers es molesto en Docker. |
| **Playwright (Python)** | ✅ Rápido, moderno, headless nativo, excelente en Docker, intercepta requests de red. |
| Puppeteer (Node) | ✅ Equivalente a Playwright pero en Node. Tu stack es Python → Playwright gana. |

**Stack definitivo:**

```
Scraper:        Python 3.11 + Playwright
Orquestación:   Cloud Scheduler → Cloud Run Job
Almacenamiento: BigQuery
Proxies:        Residential rotating (~$10/mes)
Contenedor:     Docker (Playwright tiene imagen oficial)
```

---

## 3. Arquitectura

```
Cloud Scheduler (cron: "0 10 * * *" = 10am CT diario)
        │
        ▼
Cloud Run Job (Docker + Playwright)
        │
        ├── adapters/
        │   ├── caliente.py      ← Adapter casa #1
        │   ├── betway.py        ← Adapter casa #2
        │   ├── codere.py        ← (futuro)
        │   └── bet365.py        ← (futuro)
        │
        ├── normalizer.py        ← Normaliza nombres, formatos de odds
        ├── matcher.py           ← Matchea mismo evento entre casas
        ├── loader.py            ← Inserta en BigQuery
        └── config.py            ← Casas activas, deportes, mercados
```

### Patrón Adapter

Cada casa de apuestas es un módulo independiente que implementa la misma interfaz:

```python
class SportsBookAdapter(ABC):
    """Contrato que cada casa debe implementar."""

    @abstractmethod
    async def scrape_events(self, sport: str, date: str) -> list[RawEvent]:
        """Obtiene todos los eventos disponibles para un deporte y fecha."""
        pass

    @abstractmethod
    async def scrape_props(self, event_id: str) -> list[RawProp]:
        """Obtiene props de jugador para un evento específico."""
        pass
```

**¿Por qué este patrón?** Agregar una nueva casa = agregar un archivo. No tocas nada más. El normalizador y el loader son agnósticos a la fuente.

---

## 4. Estrategia de Scraping por Casa

### 4.1 Caliente (P0 — Primera implementación)

**URL base:** `caliente.mx/apuestas-deportivas/`

**Approach recomendado: Interceptar API interna**

Antes de parsear HTML, hay que investigar si Caliente tiene una API interna que su frontend consume. La mayoría de las SPAs de apuestas hacen fetch a endpoints JSON para cargar las líneas. Si interceptamos esos requests, obtenemos datos estructurados sin parsear DOM.

```python
# Pseudocódigo: interceptar requests XHR en Playwright
async def scrape_caliente(page):
    api_responses = []

    # Interceptar todas las respuestas de red
    page.on("response", lambda resp: capture_if_odds(resp, api_responses))

    await page.goto("https://caliente.mx/apuestas-deportivas/basketball/nba/")
    await page.wait_for_load_state("networkidle")

    # api_responses ahora tiene los JSONs con las líneas
    return parse_caliente_responses(api_responses)
```

**Pasos de investigación (Semana 6):**
1. Abrir DevTools → Network → filtrar XHR/Fetch
2. Navegar a NBA/MLB → identificar endpoints que devuelven odds
3. Documentar: URL pattern, headers necesarios, formato de respuesta
4. Si hay API interna → usarla directamente (más estable que DOM parsing)
5. Si no → fallback a DOM parsing con selectores

**Mercados a capturar:**

| Mercado | Ubicación típica | Dificultad |
|---|---|---|
| Moneyline | Página principal del evento | Baja |
| Spread | Página principal del evento | Baja |
| Over/Under | Página principal del evento | Baja |
| Props de jugador | Subpágina/tab dentro del evento | Media-Alta |

**Nota sobre props:** Los props suelen estar en una sección colapsable o tab separado dentro de la página del evento. Requieren clicks adicionales para cargar. Esto agrega complejidad pero es esencial para tu suite.

### 4.2 Betway MX (P1 — Segunda implementación)

**URL base:** `betway.com.mx`

**Approach:** Mismo patrón — primero buscar API interna, luego DOM parsing.

Betway suele tener una API más limpia que Caliente (herencia de la plataforma global). Es probable que encuentres endpoints tipo:
```
/api/v1/events?sport=basketball&competition=nba
/api/v1/markets?event_id=12345
```

### 4.3 Codere y Bet365 (Futuro)

- **Codere:** Plataforma Playtech, API interna probable. Prioridad P1.
- **Bet365:** Anti-scraping agresivo (fingerprinting, CAPTCHAs). Prioridad P2. Solo intentar si las otras 3 no dan suficiente cobertura.

---

## 5. Modelo de Datos

### 5.1 Esquema BigQuery

**Tabla: `odds.raw_snapshots`** — Datos crudos tal como vienen del scraper

```sql
CREATE TABLE odds.raw_snapshots (
    snapshot_id       STRING,        -- UUID del snapshot
    scraped_at        TIMESTAMP,     -- Cuándo se scrapeó
    sportsbook        STRING,        -- 'caliente', 'betway', etc.
    sport             STRING,        -- 'nba', 'mlb', 'nfl'
    event_name_raw    STRING,        -- Nombre del evento tal cual viene
    market_type       STRING,        -- 'moneyline', 'spread', 'over_under', 'prop'
    selection_raw     STRING,        -- Lo que se apuesta ('Lakers ML', 'LeBron o25.5 pts')
    odds_american     INT64,         -- -110, +150, etc.
    odds_decimal      FLOAT64,       -- 1.91, 2.50, etc.
    line              FLOAT64,       -- Spread: -3.5, O/U: 220.5, Prop: 25.5
    metadata_json     STRING         -- JSON con datos adicionales (período, live, etc.)
);
```

**Tabla: `odds.normalized_events`** — Eventos matcheados entre casas

```sql
CREATE TABLE odds.normalized_events (
    event_id          STRING,        -- ID canónico del evento
    sport             STRING,
    home_team         STRING,        -- Nombre normalizado
    away_team         STRING,
    game_date         DATE,
    game_time         TIMESTAMP,
    created_at        TIMESTAMP
);
```

**Tabla: `odds.normalized_odds`** — Odds normalizadas y listas para consumo

```sql
CREATE TABLE odds.normalized_odds (
    id                STRING,
    event_id          STRING,        -- FK a normalized_events
    sportsbook        STRING,
    market_type       STRING,
    player_name       STRING,        -- NULL para mercados de equipo
    stat_type         STRING,        -- 'points', 'rebounds', 'strikeouts', etc.
    selection         STRING,        -- 'over', 'under', 'home', 'away'
    line              FLOAT64,
    odds_american     INT64,
    odds_decimal      FLOAT64,
    implied_prob      FLOAT64,       -- Calculada: 1/odds_decimal
    scraped_at        TIMESTAMP,
    snapshot_id       STRING         -- Trazabilidad al raw
);
```

### 5.2 Normalización de Nombres

Este es el problema más subestimado del scraping de odds. Cada casa nombra diferente:

```
Caliente:  "L.A. Lakers vs Golden State Warriors"
Betway:    "Los Angeles Lakers @ Golden State Warriors"
Bet365:    "LA Lakers v GS Warriors"
```

**Solución: tabla de mapeo + fuzzy matching**

```sql
CREATE TABLE odds.team_mappings (
    canonical_name    STRING,   -- "Los Angeles Lakers"
    sportsbook        STRING,   -- "caliente"
    sportsbook_name   STRING    -- "L.A. Lakers"
);
```

Se construye manualmente al principio (son ~30 equipos NBA, ~30 MLB, ~32 NFL) y se usa fuzzy matching como fallback para nombres nuevos.

Para **nombres de jugadores** en props, mismo approach:
```
Caliente:  "LeBron James - Más de 25.5 Puntos"
Betway:    "L. James Over 25.5 Points"
```

---

## 6. Anti-Bloqueo

| Estrategia | Implementación | Prioridad |
|---|---|---|
| **Proxies residenciales rotativos** | BrightData Residential o similar (~$10/mes) | P0 |
| **Rate limiting respetuoso** | 3-5 seg entre requests, randomizado | P0 |
| **User-Agent rotation** | Pool de 20+ UAs reales de navegadores comunes | P0 |
| **Horario de scraping consistente** | Siempre a la misma hora, como un usuario real | P1 |
| **Fingerprint evasion** | `playwright-stealth` plugin | P1 |
| **Múltiples casas como redundancia** | Si bloquean una, las otras siguen | Arquitectural |

**Presupuesto de proxies:** $10 USD/mes te da ~2-5 GB de tráfico residencial en la mayoría de providers, que es más que suficiente para 1 snapshot diario de 2 casas.

---

## 7. Integración con la Suite Predictiva

### Flujo de datos diario

```
10:00 AM CT  →  Cloud Scheduler dispara scraper
10:05 AM     →  Caliente scrapeada → datos en BigQuery
10:10 AM     →  Betway scrapeada → datos en BigQuery
10:15 AM     →  Normalización + matching ejecutado
                    │
                    ▼
12:00 PM     →  Oráculo/Diamante/Pigskin corren sus modelos
                    │
                    ▼
              El modelo genera predicciones (ej: "LeBron 27.3 rebounds")
                    │
                    ▼
              EV Calculator compara predicción vs odds normalizadas
                    │
                    ▼
              Si EV > threshold → Alerta por email con:
              - Predicción del modelo
              - Línea de cada casa
              - EV estimado por casa
              - Recomendación de dónde apostar (mejor línea)
```

### Query de ejemplo: encontrar la mejor línea

```sql
SELECT
    sportsbook,
    player_name,
    stat_type,
    line,
    odds_american,
    implied_prob
FROM odds.normalized_odds
WHERE event_id = @event_id
  AND player_name = 'LeBron James'
  AND stat_type = 'rebounds'
  AND selection = 'over'
ORDER BY implied_prob ASC  -- Menor implied_prob = mejor pago
```

---

## 8. Plan de Implementación (Alineado al Timeline General)

### Semana 6: Investigación + Caliente MVP (10 hrs)

| Día | Horas | Tarea |
|---|---|---|
| 1-2 | 4 | Investigar API interna de Caliente (DevTools). Documentar endpoints, headers, formatos. |
| 3-4 | 4 | Implementar adapter de Caliente: Moneyline + Spread + O/U para NBA. Sin props aún. |
| 5 | 2 | Deploy en Cloud Run (Docker + Playwright). Probar ejecución manual. BigQuery tables creadas. |

**Entregable:** Caliente scrapeando mercados principales de NBA, datos en BigQuery.

### Semana 7: Props + Normalización (dentro de las 10 hrs semanales, compartido con otras tareas)

| Horas | Tarea |
|---|---|
| 3 | Agregar scraping de props de jugador en Caliente. |
| 2 | Construir tabla de mapeo de equipos y jugadores (NBA primero). |
| 2 | Implementar normalizer básico. |
| 3 | Investigar API interna de Betway MX. |

**Entregable:** Props de NBA en BigQuery. Betway investigada.

### Semana 8-9: Betway + MLB (compartido con otras tareas)

| Horas | Tarea |
|---|---|
| 4 | Implementar adapter de Betway MX. |
| 3 | Agregar soporte de MLB a ambos adapters (equipos, mercados, props de pitchers). |
| 3 | Implementar matcher cross-sportsbook. Cloud Scheduler configurado para daily run. |

**Entregable:** 2 casas scrapeando NBA + MLB, ejecución automática diaria.

### Semana 11: Conectar a la Suite

| Horas | Tarea |
|---|---|
| 3 | EV Calculator consume datos de `normalized_odds`. |
| 2 | Alertas incluyen comparación de líneas entre casas. |

---

## 9. Estructura de Directorios

```
momios-api/
├── Dockerfile
├── requirements.txt
├── main.py                    # Entry point: orquesta scrape → normalize → load
│
├── adapters/
│   ├── __init__.py
│   ├── base.py                # SportsBookAdapter ABC
│   ├── caliente.py
│   └── betway.py
│
├── normalizer/
│   ├── __init__.py
│   ├── team_names.py          # Mapeo de nombres de equipos
│   ├── player_names.py        # Mapeo de nombres de jugadores
│   ├── odds_converter.py      # American ↔ Decimal ↔ Implied Prob
│   └── event_matcher.py       # Matchear mismo evento entre casas
│
├── loader/
│   ├── __init__.py
│   └── bigquery.py            # Insert a BigQuery
│
├── config/
│   ├── sportsbooks.yaml       # Casas activas y sus parámetros
│   └── sports.yaml            # Deportes activos y mercados por deporte
│
└── tests/
    ├── test_caliente.py
    └── test_normalizer.py
```

---

## 10. Riesgos Específicos y Mitigaciones

| Riesgo | Mitigación |
|---|---|
| Caliente cambia su DOM/API | Monitoreo de fallos. Si el scrape devuelve 0 resultados → alerta. Los adapters son independientes, arreglar uno no rompe otro. |
| Props no están en API interna, solo en DOM | Fallback: Playwright navega al tab de props, espera render, parsea DOM. Más lento pero funcional. |
| Bet365 es impenetrable | No es prioridad. 2 casas (Caliente + Betway) son suficientes para la tesis. Bet365 es un nice-to-have. |
| Nombres de jugadores inconsistentes en props | Tabla de mapeo manual + fuzzy matching con `thefuzz` library. Para ~50 jugadores activos por deporte, es manejable. |
| Cloud Run timeout en scraping lento | Timeout generoso (10 min). Si una casa falla, las demás siguen. Retry con backoff. |

---

## 11. Métricas de Éxito (Para la Tesis)

| Métrica | Target |
|---|---|
| Casas scrapeadas | ≥ 2 |
| Deportes cubiertos | NBA + MLB (NFL si hay tiempo) |
| Uptime del scraper diario | > 90% de los días |
| Mercados capturados | Moneyline, Spread, O/U, Props |
| Datos en BigQuery con histórico | ≥ 4 semanas de line snapshots |
| Suite consume odds para EV calc | Integrado y funcional |

---

## 12. Path a Monetización (Post-Tesis, No Urgente)

Cuando la tesis esté lista y el scraper sea estable:

1. **Subir frecuencia** a cada 15 min (solo cambiar cron en Cloud Scheduler).
2. **Agregar casas** (Codere, Bet365 si es viable).
3. **API REST** con FastAPI: endpoints por deporte, mercado, casa.
4. **Auth + Rate limiting** con API keys.
5. **Pricing:** Freemium (snapshots diarios gratis, real-time pagado).
6. **Valor diferencial:** Es la única API de momios enfocada en casas mexicanas.