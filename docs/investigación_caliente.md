# Investigación Caliente.mx — Documento Final

## Fecha: Abril 1, 2026
## Estado: ✅ COMPLETA — Lista para implementación del adapter

---

## 1. Resumen Ejecutivo

Caliente.mx es un sitio server-side rendered con jQuery 3.6. No es una SPA moderna.
Las odds se renderizan directamente en el HTML inicial, lo cual hace viable el DOM
parsing con Playwright como estrategia de scraping.

La estructura HTML es semántica y consistente: los mercados principales y los props
de jugador comparten el mismo patrón de botón para las odds. Los nombres de jugadores
y equipos tienen selectores CSS dedicados (`div.players-name`, `div.players-team`),
lo cual elimina la necesidad de parsing heurístico de texto.

**Estrategia del adapter: DOM Parsing con Playwright.**

---

## 2. URLs Confirmadas

| Deporte | URL | Estado |
|---|---|---|
| NBA | `https://sports.caliente.mx/es_MX/NBA` | ✅ Confirmada |
| MLB | `https://sports.caliente.mx/es_MX/MLB` | Pendiente confirmar — misma convención probable |
| NFL | `https://sports.caliente.mx/es_MX/NFL` | Pendiente confirmar |

Las páginas de detalle de evento siguen el patrón:
`https://sports.caliente.mx/es_MX/t/.../[nombre-del-evento]`

---

## 3. Arquitectura del Sitio

| Aspecto | Hallazgo |
|---|---|
| Renderizado | Server-side con jQuery 3.6. Odds en el HTML inicial. |
| Actualización en vivo | Endpoint `update_server` hace polling. Devuelve JSON con odds codificadas por índice numérico: `[1]` = decimal, `[4]` = fraccionaria, `[9]` = americana. No necesario para el MVP de 1 snapshot/día. |
| Datos en vivo | Integración con Sportradar (`lmt.fn.sportradar.com`) para scores y stats. |
| Formato de odds | Triple formato siempre presente en HTML: americano, decimal y fraccionario. La visibilidad se controla por CSS según preferencia del usuario. |
| Autenticación | No requerida para ver odds. La clase `logged-out` en el HTML confirma que los datos son públicos. |

---

## 4. Estructura HTML — Mercados Principales

### Jerarquía del DOM

```
html.prices-US.logged-out[lang="es-MX"]
└── body.site-CAL.layout-3_col[data-view_id="1017"]
    └── div#main-area
        └── div.us-coupon-for-type.coupon-for-type
            └── div.pager-page
                └── table.coupon.us-layout.coupon-scoreboard
                    └── tbody.pager-item
                        └── tr  ← UNA FILA POR EQUIPO (van en pares: away/home)
```

### Estructura de una fila de evento

```html
<tr>
  <td class="event-favourite" rowspan="2">...</td>
  <td class="time coupon-scoreboard" rowspan="2">17:00 01 Abr</td>
  <td class="event-scoreboard" rowspan="2">...</td>
  <td class="stream" rowspan="2">...</td>
  <td class="favourite">...</td>
  <td class="event-name">Atlanta Ha...</td>
  
  <!-- Mercado: Spread -->
  <td class="mkt-sort mkt-sort-FHOT">
    <div class="mkt mkt_content mkt-{MARKET_ID}" data-mkt_id="{MARKET_ID}">
      <div class="seln price">
        <button type="button" name="add-to-slip" title="-2.5"
                class="price price-{SEL_ID}-LP seln-{SEL_ID} mkt-{MKT_ID} ev-{EV_ID}">
          <span>
            <span class="seln-label">
              <span class="seln-sort"></span>
              <span class="seln-hcap">-2.5</span>
            </span>
            <span class="price frac">10/11</span>
            <span class="price dec">1.909</span>
            <span class="price us">-110</span>
          </span>
        </button>
      </div>
    </div>
  </td>
  
  <!-- Mercado: Totales O/U -->
  <td class="mkt-sort mkt-sort-FTPO">...</td>
  
  <!-- Mercado: Moneyline -->
  <td class="mkt-sort mkt-sort-H2HT">...</td>
  
  <!-- Columna de "A Ganar" (payout) -->
  <td class="event-info">412 ></td>
</tr>
```

### Códigos de mercado confirmados

| Clase CSS | Mercado | Confirmado |
|---|---|---|
| `mkt-sort-FHOT` | Spread / Handicap | ✅ Columna "Hándicap" (-2.5, +4, etc.) |
| `mkt-sort-FTPO` | Totales Over/Under | ✅ Columna "Totales" (O 234.5, U 234.5) |
| `mkt-sort-H2HT` | Moneyline / Head to Head | ✅ Columna "A Ganar" (-143, +120, etc.) |

---

## 5. Estructura HTML — Props de Jugador

### Ubicación
Los props están en la **página de detalle del evento**, no en la página principal del deporte.
Se accede haciendo click en un evento específico desde la lista.

### Secciones de props encontradas

| Sección (header colapsable) | Tipo | Columnas de selección |
|---|---|---|
| Primer Anotador de Puntos | First scorer | 1 (`with-1-seln-columns`) |
| Total de Puntos del Jugador (Over/Under) | Player points O/U | 2 (`with-2-seln-columns`) |
| Ganador y Total de puntos (234.5) | Game combo | No es prop de jugador |
| Hándicap Alternativo | Alt spread | No es prop de jugador |
| Total de Puntos Alternativo | Alt total | No es prop de jugador |

### Estructura HTML de una sección de props

```html
<!-- Header colapsable -->
<div class="expander mkt-{MKT_ID} efav-section" data-mkt_id="{MKT_ID}">
  <h6 class="expander-GC(5700, None) expander-button">
    Total de Puntos del Jugador (Over/Under)
  </h6>
  
  <div class="expander-content">
    <div class="player-props with-2-seln-columns"> <!-- grid: 2 = O/U -->
      
      <!-- Jugador 1 -->
      <div class="players-column">
        <div class="players-name">Franz Wagner</div>
        <div class="players-team">Orlando Magic</div>
      </div>
      <div class="players-column">
        <!-- Botón OVER -->
        <div>
          <button type="button" name="add-to-slip" title="Over 12.5"
                  class="price price-{SEL_ID}-LP seln-{SEL_ID} mkt-{MKT_ID} ev-{EV_ID}">
            <span>
              <span class="seln-label">
                <span>...</span>
              </span>
              <span class="price frac">19/4</span>
              <span class="price dec">5.75</span>
              <span class="price us">+475</span>
            </span>
          </button>
        </div>
      </div>
      <div class="players-column">
        <!-- Botón UNDER (solo en with-2-seln-columns) -->
        ...
      </div>
      
      <!-- Jugador 2 -->
      <div class="players-column">
        <div class="players-name">Dyson Daniels</div>
        <div class="players-team">Atlanta Hawks</div>
      </div>
      <div class="players-column">...</div>
      <div class="players-column">...</div>
      
      <!-- ... más jugadores -->
    </div>
  </div>
</div>
```

### Props con 1 selección vs 2 selecciones

| Clase | Layout | Ejemplo | Columnas por jugador |
|---|---|---|---|
| `with-1-seln-columns` | Nombre + 1 botón | Primer Anotador (Sí: +700) | 2 divs: [nombre, botón] |
| `with-2-seln-columns` | Nombre + Over + Under | Total Puntos (Over 23.5: -112, Under 23.5: -125) | 3 divs: [nombre, over, under] |

---

## 6. Patrón Universal del Botón de Odds

**El mismo patrón de botón se usa en toda la página** — mercados principales y props.
Esto permite una sola función de extracción reutilizable.

```html
<button type="button" 
        name="add-to-slip" 
        title="Over 23.5"
        class="price 
               price-{SELECTION_ID}-LP 
               seln-{SELECTION_ID} 
               mkt-{MARKET_ID} 
               ev-{EVENT_ID}">
  <span>
    <span class="seln-label">
      <span class="seln-sort">O</span>          <!-- Over/Under indicator -->
      <span class="seln-hcap">23.5</span>        <!-- Línea -->
    </span>
    <span class="price frac">9/10</span>          <!-- Odds fraccionarias -->
    <span class="price dec">1.90</span>           <!-- Odds decimales -->
    <span class="price us">-112</span>            <!-- Odds americanas -->
  </span>
</button>
```

### IDs embebidos en las clases del botón

| Dato | Patrón en clase CSS | Regex de extracción | Ejemplo |
|---|---|---|---|
| Event ID | `ev-{ID}` | `ev-(\d+)` | `ev-30595915` |
| Market ID | `mkt-{ID}` | `mkt-(\d+)` | `mkt-839615552` |
| Selection ID | `seln-{ID}` | `seln-(\d+)` | `seln-2709707568` |

---

## 7. Tabla Completa de Selectores CSS

### Mercados principales (página de deporte)

| Dato | Selector CSS | Extracción |
|---|---|---|
| Contenedor de eventos | `table.coupon.us-layout` | Iterar tablas |
| Fila de equipo | `tbody.pager-item > tr` | Pares: away (primera), home (segunda) |
| Nombre de equipo | `td.event-name` | `.textContent.trim()` |
| Hora del juego | `td.time.coupon-scoreboard` | `.textContent.trim()` |
| Contenedor de mercado | `td.mkt-sort` | Clase indica tipo |
| Tipo de mercado | `td.mkt-sort` | Regex en clase: `mkt-sort-(\w+)` |
| Botón de odds | `button[name="add-to-slip"]` | Contiene todos los datos |
| Selección (O/U) | `span.seln-sort` | `.textContent` |
| Línea/Handicap | `span.seln-hcap` | `.textContent` → float |
| Odds americanas | `span.price.us` | `.textContent` → int |
| Odds decimales | `span.price.dec` | `.textContent` → float |
| Odds fraccionarias | `span.price.frac` | `.textContent` |
| Event ID | `button` clase | Regex: `ev-(\d+)` |
| Market ID | `div.mkt_content` attr | `data-mkt_id` |
| Selection ID | `button` clase | Regex: `seln-(\d+)` |

### Props de jugador (página de evento)

| Dato | Selector CSS | Extracción |
|---|---|---|
| Sección de props | `div.expander.efav-section` | Iterar secciones |
| Título de sección | `h6.expander-button` | `.textContent.trim()` → stat_type_raw |
| Contenedor de props | `div.player-props` | Clase indica layout (1 o 2 columnas) |
| Nombre del jugador | `div.players-name` | `.textContent.trim()` |
| Equipo del jugador | `div.players-team` | `.textContent.trim()` |
| Botón de odds | `button[name="add-to-slip"]` | Mismo patrón universal |
| Descripción del prop | `button` attr `title` | `"Over 23.5"`, `"Sí"` |
| Odds americanas | `span.price.us` | `.textContent` → int |
| Odds decimales | `span.price.dec` | `.textContent` → float |

---

## 8. Endpoints de Red (Solo Referencia)

| Endpoint | Propósito | Relevancia |
|---|---|---|
| `update_server` | Polling de odds en tiempo real. JSON con índices: `[1]`=decimal, `[4]`=fraccionaria, `[9]`=americana, `[5]`=event ID. | ⚠️ No necesario para MVP. Opción futura para frecuencia alta. |
| `lmt.fn.sportradar.com/.../stats_team_squad` | Stats de equipos via Sportradar. | ❌ Informativo. No necesario. |
| `web_nr` (39.9 kB) | Request grande del CMS. Contenido por investigar. | ⚠️ Podría contener datos útiles. Baja prioridad. |
| `es.json` (14.5 kB) | Posible internacionalización o datos de evento. | ⚠️ Baja prioridad. |
| `web_nr?key=CMS.web.logo_util...` | Carga de logos. | ❌ Irrelevante. |
| `list`, `batch`, `browser-settings` | Tracking (TikTok, webmssdk, GTM). | ❌ Ruido. |

---

## 9. Flujo de Scraping del Adapter

```
PASO 1 — Página del deporte
│
│  Navegar: https://sports.caliente.mx/es_MX/NBA
│  Esperar: table.coupon.us-layout
│
│  Para cada tbody.pager-item:
│    Para cada par de tr (away + home):
│      ├── Extraer nombre de equipo (td.event-name)
│      ├── Extraer hora (td.time.coupon-scoreboard)
│      ├── Para cada td.mkt-sort:
│      │   ├── Clasificar mercado por clase (FHOT/FTPO/H2HT)
│      │   └── Extraer odds con _extract_odds_from_button()
│      └── Recolectar URL del evento (para paso 2)
│
│
PASO 2 — Página de detalle (props) — por cada evento
│
│  Esperar delay aleatorio (3-8 segundos)
│  Navegar: URL del evento
│  Esperar: div.player-props O timeout 10s
│
│  Si hay props:
│    Para cada div.expander.efav-section:
│      ├── Leer título (h6.expander-button) → stat_type_raw
│      ├── Si la sección está colapsada → click para expandir
│      ├── Detectar layout (with-1-seln-columns o with-2-seln-columns)
│      ├── Para cada grupo de jugador:
│      │   ├── Extraer nombre (div.players-name)
│      │   ├── Extraer equipo (div.players-team)
│      │   └── Extraer odds con _extract_odds_from_button()
│      └── Crear RawRecord por cada selección
│
│  Si no hay props: loguear y continuar
│
│
PASO 3 — Retornar (records, errors)
```

---

## 10. Mapeo de Datos a RawRecord

### Mercados principales

| Fuente HTML | Campo RawRecord |
|---|---|
| `"caliente"` (constante) | `sportsbook` |
| `"nba"` (según deporte scrapeado) | `sport` |
| `td.event-name` texto de ambas filas | `event_name_raw` → "Atlanta Hawks vs Orlando Magic" |
| Clase `mkt-sort-*` mapeada | `market_type` → "spread", "over_under", "moneyline" |
| `button title` | `selection_raw` → "-2.5", "O 234.5", "Atlanta Hawks" |
| `span.price.us` texto → int | `odds_american` → -110 |
| `span.price.dec` texto → float | `odds_decimal` → 1.909 |
| `span.seln-hcap` texto → float | `line` → -2.5, 234.5 |
| `None` (no aplica) | `player_name_raw` |
| `None` (no aplica) | `stat_type_raw` |
| `ev-*`, `mkt-*`, `seln-*` de clases | `metadata` → {event_id, market_id, selection_id} |

### Props de jugador

| Fuente HTML | Campo RawRecord |
|---|---|
| `"caliente"` (constante) | `sportsbook` |
| `"nba"` (según deporte scrapeado) | `sport` |
| Nombre del evento (de la página) | `event_name_raw` → "Atlanta Hawks vs Orlando Magic" |
| `"prop"` (constante) | `market_type` |
| `button title` | `selection_raw` → "Over 23.5", "Under 23.5", "Sí" |
| `span.price.us` texto → int | `odds_american` → -112 |
| `span.price.dec` texto → float | `odds_decimal` → 1.90 |
| Extraída del title | `line` → 23.5 |
| `div.players-name` texto | `player_name_raw` → "Franz Wagner" |
| `h6.expander-button` texto | `stat_type_raw` → "Total de Puntos del Jugador (Over/Under)" |
| `div.players-team` + IDs de clases | `metadata` → {team, event_id, market_id, selection_id} |

---

## 11. Datos Reales Capturados (Muestra de Validación)

### Mercados principales — NBA, Abril 1, 2026

| Evento | Mercado | Selección | Línea | Odds US | Odds Dec |
|---|---|---|---|---|---|
| Atlanta Hawks vs Orlando Magic | Spread | Atlanta Hawks | -2.5 | -110 | 1.909 |
| Atlanta Hawks vs Orlando Magic | Totales | Over | 234.5 | -110 | 1.909 |
| Atlanta Hawks vs Orlando Magic | Moneyline | Atlanta Hawks | — | -143 | — |
| Atlanta Hawks vs Orlando Magic | Moneyline | Orlando Magic | — | +120 | — |
| Philadelphia vs Washington | Spread | Philadelphia | -14 | -110 | — |
| Philadelphia vs Washington | Moneyline | Philadelphia | — | -1100 | — |
| Philadelphia vs Washington | Moneyline | Washington | — | +700 | — |
| Boston Celtics vs Miami Heat | Spread | Boston | -4.5 | -110 | — |
| Indiana Pacers vs Chicago Bulls | Spread | Indiana | +3 | -110 | — |
| Milwaukee vs Houston | Moneyline | Milwaukee | — | +1000 | — |
| Milwaukee vs Houston | Moneyline | Houston | — | -2000 | — |

### Props — Atlanta Hawks vs Orlando Magic

**Primer Anotador de Puntos (1 selección):**

| Jugador | Equipo | Selección | Odds US |
|---|---|---|---|
| Dyson Daniels | Atlanta Hawks | Sí | +700 |
| C.J. McCollum | Atlanta Hawks | Sí | +650 |
| Desmond Bane | Orlando Magic | Sí | +475 |
| Onyeka Okongwu | Atlanta Hawks | Sí | +650 |
| Jalen Johnson | Atlanta Hawks | Sí | +600 |
| Franz Wagner | Orlando Magic | Sí | +475 |
| Paolo Banchero | Orlando Magic | Sí | +525 |
| Jalen Suggs | Orlando Magic | Sí | +600 |

**Total de Puntos del Jugador Over/Under (2 selecciones):**

| Jugador | Equipo | Over | Odds Over | Under | Odds Under |
|---|---|---|---|---|---|
| Jalen Johnson | Atlanta Hawks | 23.5 | -112 | 23.5 | -125 |
| Paolo Banchero | Orlando Magic | 23.5 | -118 | 23.5 | -120 |
| Desmond Bane | Orlando Magic | 20.5 | -106 | 20.5 | -134 |
| Nickeil Alexander-W... | Atlanta Hawks | 18.5 | -112 | 18.5 | -125 |
| C.J. McCollum | Atlanta Hawks | 18.5 | -110 | 18.5 | -130 |
| Jalen Suggs | Orlando Magic | 14.5 | -112 | 14.5 | -125 |
| Dyson Daniels | Atlanta Hawks | 12.5 | +100 | 12.5 | -143 |
| Onyeka Okongwu | Atlanta Hawks | 12.5 | -130 | 12.5 | -108 |
| Franz Wagner | Orlando Magic | 12.5 | -138 | 12.5 | +100 |
| Wendell Carter Jr | Orlando Magic | 11.5 | -112 | 11.5 | -125 |

---

## 12. Riesgos y Mitigaciones

| # | Riesgo | Severidad | Mitigación |
|---|---|---|---|
| R1 | Caliente cambia clases CSS o estructura DOM | Media | Monitoreo: si el scrape devuelve 0 registros → alerta inmediata. Los selectores son semánticos (no auto-generados), lo que sugiere estabilidad. |
| R2 | Secciones de props colapsadas no cargan datos hasta hacer click | Media | Playwright hace click en `h6.expander-button` + `wait_for_selector("div.player-props")` con timeout. |
| R3 | Paginación de eventos (clase `pager-page` sugiere múltiples páginas) | Media | Verificar durante implementación. Si hay paginación, iterar con clicks en "siguiente" o cargando todas las páginas. |
| R4 | MLB/NFL tienen estructura diferente a NBA | Baja | Probar URLs equivalentes. La plataforma es la misma (site-CAL), probablemente la estructura es idéntica. |
| R5 | Bloqueo por detección de headless browser | Media | playwright-stealth + proxy residencial + delays + UA rotation (definido en ARCHITECTURE.md). |
| R6 | Props disponibles varían por evento (algunos eventos tienen más tipos de props que otros) | Baja | El adapter itera solo las secciones presentes. Si un tipo de prop no existe para un evento, simplemente no se captura. |

---

## 13. Pendientes Menores (Resolvibles Durante Implementación)

- [ ] Confirmar URL de MLB: `https://sports.caliente.mx/es_MX/MLB`
- [ ] Verificar si hay paginación en la lista de eventos y cómo funciona.
- [ ] Identificar cómo obtener la URL del detalle del evento desde la lista principal (probablemente un link en `td.event-name` o en el nombre del evento).
- [ ] Probar que las secciones colapsadas de props responden al click de Playwright.
- [ ] Verificar si MLB tiene tipos de props adicionales (strikeouts, hits, etc.) con sus propios headers.