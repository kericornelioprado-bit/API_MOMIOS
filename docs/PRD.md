# PRD: API de Momios Mexicanos (MVP — Fase de Ingesta)

## 1. Visión del Producto

Crear un repositorio histórico robusto de cuotas (odds) de casas de apuestas mexicanas (empezando por Caliente) para alimentar modelos predictivos y validar estrategias de inversión mediante Closing Line Value (CLV).

**Filosofía:** "Los datos no capturados hoy se pierden para siempre". Prioridad absoluta a la acumulación de datos crudos sobre la lógica de procesamiento.

---

## 2. Historias de Usuario (Épicas)

### Épica 1: Extracción Confiable (Snapshot Diario)

**Historia:** Como analista, quiero que el scraper extraiga todas las líneas disponibles de Caliente una vez al día para no perder el histórico de cuotas.

**Criterios de Aceptación:**
- Uso de Playwright para manejar el renderizado de JavaScript de Caliente.mx.
- Captura de mercados principales (Moneyline, Spread, Over/Under) para NBA y MLB.
- Captura de Props de jugador (puntos, rebotes, asistencias, strikeouts, etc.).
- Ejecución programada (Cron) vía Cloud Scheduler a las 10:00 AM CT.

---

### Épica 2: Persistencia en BigQuery (Raw Storage)

**Historia:** Como Data Scientist, quiero almacenar los datos en su formato original con un timestamp para poder auditarlos y procesarlos retroactivamente.

**Criterios de Aceptación:**
- Inserción directa en la tabla `odds.raw_snapshots`.
- Inclusión de `snapshot_id` (UUID) y `scraped_at` para trazabilidad.
- Almacenamiento de metadatos adicionales en formato JSON.

---

### Épica 3: Anti-Bloqueo (Supervivencia del Scraper)

**Historia:** Como operador del sistema, quiero que el scraper se comporte como un usuario orgánico para evitar ser bloqueado por Caliente y perder la fuente de datos.

**Criterios de Aceptación:**
- Proxy residencial rotativo configurado por request (presupuesto: ~$10 USD/mes).
- Delay aleatorio entre requests: mínimo 3 segundos, máximo 8 segundos (distribución uniforme).
- Pool de al menos 15 User-Agent strings de navegadores reales (Chrome, Firefox, Safari en Windows/Mac), rotados por sesión.
- Integración de `playwright-stealth` para evadir detección de headless browser (WebDriver flag, plugins, languages, etc.).
- Horario de ejecución consistente (±15 min de variación aleatoria sobre las 10:00 AM CT) para simular patrón humano.
- Si Caliente devuelve un CAPTCHA o status 403, el scraper aborta esa casa, loguea el evento, y lo reporta en la alerta de email. No intenta resolver CAPTCHAs.

---

### Épica 4: Validación de Datos (Anti-Basura)

**Historia:** Como Data Scientist, quiero que los datos insertados en BigQuery pasen validaciones básicas de sanidad para no contaminar mis modelos con registros corruptos o sin sentido.

**Criterios de Aceptación:**

**Validaciones a nivel de registro individual (pre-inserción):**
- Odds americanas dentro de rango razonable: ≤ -100 o ≥ +100 (nunca entre -99 y +99, nunca 0).
- Odds decimales > 1.0 (un momio de 1.0 o menos es imposible).
- Todo evento tiene exactamente 2 equipos con nombres no vacíos.
- Props tienen: nombre de jugador no vacío, stat_type reconocido, línea numérica > 0.
- No hay duplicados exactos (mismo evento + mismo mercado + misma selección + mismas odds) dentro del mismo snapshot.

**Acción sobre registros inválidos:**
- Los registros que fallen validación se insertan en una tabla separada `odds.quarantine` con el motivo del rechazo.
- No se descartan silenciosamente — se guardan para diagnóstico.
- El conteo de registros en cuarentena se incluye en la alerta de email.

---

### Épica 5: Monitoreo Activo (Anti-Silencio)

**Historia:** Como operador del sistema, quiero recibir una notificación inmediata si el proceso falla, extrae datos incompletos, o ingesta datos sospechosos, para intervenir manualmente antes de perder el snapshot del día.

**Criterios de Aceptación:**

**Escenario Éxito (email de resumen):**
- Conteo de registros insertados por deporte y mercado (ej: "NBA: 12 eventos, 48 mercados principales, 186 props").
- Conteo de registros en cuarentena (si > 0, listar motivos agregados).
- Duración total del scrape.

**Escenario Degradado (email de warning):**
- Se activa cuando el scraper completa sin excepciones pero los registros obtenidos están por debajo de umbrales mínimos esperados.
- Umbrales mínimos por deporte (configurables, ajustados con la experiencia):
  - NBA regular season: ≥ 3 eventos si hay juegos programados ese día.
  - MLB regular season: ≥ 5 eventos si hay juegos programados ese día.
  - Si hay 0 juegos programados, 0 registros es válido (no es warning).
- Para determinar juegos programados, consultar schedule del día vía API de stats (BALLDONTLIE para NBA, MLB-StatsAPI para MLB) antes de evaluar el umbral.
- El email de warning incluye: registros esperados (aproximados) vs. obtenidos, y un flag claro de `[WARNING] SCRAPE DEGRADADO`.

**Escenario Error (email de fallo):**
- Captura de excepción con stacktrace completo.
- Envío inmediato antes de terminar con `sys.exit(1)`.
- Incluye: casa que falló, último paso exitoso, y si hubo datos parciales que sí se insertaron.

---

## 3. Requisitos No Funcionales

| Categoría | Requisito | Criterio |
|---|---|---|
| **Confiabilidad** | Manejo de timeouts y reintentos | Máximo 2 reintentos por página con backoff exponencial (5s, 15s). Si falla después de reintentos, loguear y continuar con el siguiente evento. |
| **Resiliencia parcial** | Fallo de un evento no mata el scrape completo | Si el scraping del evento #14 falla, los 13 anteriores ya insertados se preservan. El reporte final indica "38/42 eventos exitosos". |
| **Simplicidad** | Arquitectura modular (Adapter Pattern) | Cada casa de apuestas es un módulo independiente. Agregar Betway en Fase 2 no requiere modificar código existente. |
| **Seguridad** | Gestión de credenciales | GCP Service Account, SMTP credentials, y proxy auth vía Secret Manager o variables de entorno en Cloud Run. Nunca hardcodeados. |
| **Costo** | Dentro de presupuesto | Cloud Run free tier (primeras 240,000 vCPU-seconds/mes), BigQuery free tier (1 TB queries/mes, 10 GB storage), proxies ~$10/mes. |
| **Observabilidad** | Logging estructurado | Logs en formato JSON con nivel (INFO/WARNING/ERROR), timestamp, casa, deporte, y evento. Visibles en Cloud Logging sin configuración extra. |

---

## 4. Modelo de Datos (BigQuery)

### Tabla principal: `odds.raw_snapshots`
```sql
CREATE TABLE odds.raw_snapshots (
    snapshot_id       STRING,        -- UUID del snapshot
    scraped_at        TIMESTAMP,     -- Cuándo se scrapeó
    sportsbook        STRING,        -- 'caliente', 'betway', etc.
    sport             STRING,        -- 'nba', 'mlb', 'nfl'
    event_name_raw    STRING,        -- Nombre tal cual viene del sitio
    market_type       STRING,        -- 'moneyline', 'spread', 'over_under', 'prop'
    selection_raw     STRING,        -- Selección tal cual ('Lakers ML', 'LeBron o25.5 pts')
    odds_american     INT64,
    odds_decimal      FLOAT64,
    line              FLOAT64,       -- Spread/O-U/Prop line
    player_name_raw   STRING,        -- NULL para mercados de equipo
    stat_type_raw     STRING,        -- NULL para mercados de equipo
    metadata_json     STRING         -- JSON con datos extra (período, live flag, etc.)
);
```

### Tabla de cuarentena: `odds.quarantine`
```sql
CREATE TABLE odds.quarantine (
    quarantine_id     STRING,        -- UUID
    snapshot_id       STRING,        -- Vinculado al snapshot que lo generó
    scraped_at        TIMESTAMP,
    sportsbook        STRING,
    raw_data_json     STRING,        -- El registro completo tal como se intentó insertar
    rejection_reason  STRING,        -- 'odds_out_of_range', 'missing_team', 'duplicate', etc.
    created_at        TIMESTAMP
);
```

---

## 5. Roadmap Inmediato (Fase MVP)

| Paso | Descripción | Dependencias |
|---|---|---|
| 1 | **Investigación de API interna de Caliente:** DevTools → Network → mapear endpoints JSON que el frontend consume. | Ninguna |
| 2 | **Script de ingesta:** Adapter de Caliente con Playwright. Mercados principales primero, props después. | Paso 1 |
| 3 | **Validación de datos:** Implementar checks de sanidad + tabla quarantine. | Paso 2 |
| 4 | **Sistema de alertas:** Email de éxito/warning/error reutilizando infraestructura existente del Oráculo. | Paso 2 |
| 5 | **Dockerización + Deploy:** Imagen con Playwright, deploy en Cloud Run Job, Cloud Scheduler configurado. | Pasos 2-4 |
| 6 | **Burn-in de 5 días:** Correr diario, revisar datos en BigQuery, ajustar umbrales de warning y validaciones. | Paso 5 |

---

## 6. Fuera de Alcance (MVP)

Estos elementos se posponen deliberadamente para mantener el MVP enfocado:

- Normalización de nombres de equipos/jugadores (se captura raw, se normaliza después).
- Matching de eventos entre casas (requiere ≥ 2 casas).
- Cálculo de EV o integración con modelos predictivos.
- Segundo adapter (Betway MX) — se construye en Fase 2 una vez que Caliente sea estable.
- API REST pública.
- Frecuencia mayor a 1 snapshot diario.