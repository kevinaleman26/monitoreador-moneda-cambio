# Monitoreador de moneda de cambio

Proyecto final: un **web scraper sobre el conversor de divisas de OANDA** que obtiene la tasa de cambio de cualquier par de monedas (por defecto USD → COP), la guarda, la muestra en un **dashboard en tiempo real** y envía **notificaciones web (PWA)** cuando el valor cumple las condiciones que configures.

```mermaid
flowchart LR
    G[(OANDA<br/>conversor 1 USD → COP)] -->|Playwright / Chromium| S[Scraper<br/>visible o headless]
    S -- lectura + captura --> Q[[RabbitMQ<br/>cola rates.raw]]
    Q --> W[Worker<br/>guarda · evalúa reglas]
    W --> DB[(PostgreSQL / SQLite)]
    W -- Web Push --> N((Notificación<br/>en el navegador))
    W -- eventos --> X{{exchange rates.events}}
    X --> API[API FastAPI<br/>REST + SSE]
    API --> F[Frontend PWA<br/>Next.js]
    F -- "Scrapear ahora" --> API -- cola scrape.commands --> S
    S -. lee pares configurados .-> API
```

| Componente | Tecnología | Carpeta |
|---|---|---|
| Web scraper | Python + Playwright (Chromium) | `scraper/` |
| Cola | RabbitMQ (cola con límite y *drop-head*, prefetch en el consumidor) | `docker-compose.yml` |
| Backend | FastAPI (API + SSE) y un worker que consume la cola | `backend/` |
| Base de datos | SQLite en local, PostgreSQL en Docker (SQLAlchemy) | — |
| Frontend | Next.js 15 + Recharts, PWA con service worker y Web Push | `frontend/` |

---

## El scraper (el corazón del proyecto)

Fuente: **conversor de divisas de OANDA**. Archivo principal: [`scraper/scraper/oanda.py`](scraper/scraper/oanda.py).

1. **Abre el conversor del par**: `https://www.oanda.com/currency-converter/en/?from=USD&to=COP&amount=1`
   (en inglés, para que los números vengan como `3,529.51`).
2. **Obstáculos**: si el aviso de cookies tiene «Rechazar», lo usa (nunca acepta cookies no esenciales). Si el sitio muestra
   un **reto anti-bots, no lo evade**: en modo visible espera a que tú lo resuelvas; en headless se detiene y aplica una pausa
   con *backoff* exponencial (5 min, 10 min, … hasta 1 h).
3. **Espera** a que el conversor (React + Material UI) calcule el valor.
4. **Extracción en cascada**:
   | # | Estrategia | Qué lee |
   |---|---|---|
   | a | `input[name=numberformat]` (2.º campo) | resultado del conversor para 1 unidad |
   | b | tabla «Convert USD to COP» | fila «1 USD  3,529.510 COP» |
   | c | tabla de compra/venta | primer valor de la fila «Avg» (promedio diario) |
5. **Parseo robusto** de números (`3,529.51`, `3529,51`, `3.529,51`) — ver [`parsing.py`](scraper/scraper/parsing.py) y sus pruebas.
6. **Se ve lo que hace**: panel con los pasos y el elemento leído resaltado en rojo. La captura viaja por la cola y se muestra
   en la pestaña **Scraper en vivo** (así se ve el trabajo aunque corra headless en Docker).
7. **Catálogo de monedas**: al arrancar y cada 24 h abre el desplegable de monedas de OANDA, lee todas las opciones
   (código y nombre, ~370 incluidas algunas criptomonedas) y las envía al backend. La pestaña Configuración solo permite
   elegir monedas de ese catálogo. Botón «Actualizar catálogo» para pedirlo en el momento.
8. **Ritmo controlado**: un solo navegador reutilizado, lectura cada 30 s por par (configurable), separación mínima entre
   consultas (`MIN_GAP_SECONDS`) y algo de azar (`JITTER_SECONDS`).

> **Nota**: el conversor gratuito de OANDA muestra la **tasa promedio diaria**, así que el valor cambia poco durante el día
> (y nada los fines de semana, con el mercado cerrado). Revisa los términos de uso de OANDA: el acceso automatizado puede
> estar restringido. El proyecto tiene fines académicos.

### Cómo se controla el flujo de datos (la cola)

- El scraper **no llama al backend para guardar**: publica en `rates.raw`. Si el backend está caído, los mensajes esperan en la cola (son persistentes).
- La cola tiene `x-max-length=5000` con `x-overflow=drop-head`: si se acumula demasiado, RabbitMQ descarta lo más viejo en lugar de crecer sin límite.
- El worker usa `prefetch_count=10` (no recibe más de 10 mensajes sin confirmar) y descarta lecturas del mismo par con menos de 5 s de diferencia (`MIN_SECONDS_BETWEEN_RATES`).
- El botón «Scrapear ahora» también va por cola (`scrape.commands`), así varios clics no disparan varias búsquedas a la vez.

### Retención de datos

El worker borra cada hora las lecturas y avisos con más de **7 días** (`RETENTION_DAYS`). La gráfica permite ver hasta 7 días.

### Reglas de aviso

Por cada par puedes crear varias condiciones: **dentro del rango**, **fuera del rango**, **mayor o igual** o **menor o igual**. Se avisa cuando el valor **entra** en la condición (no en cada lectura) y se respeta un tiempo de espera entre avisos (*cooldown*).

---

## Ejecución local (navegador visible)

Requisitos: Python 3.10+, Node 20+, y RabbitMQ (con Docker o con Homebrew).

```bash
make setup          # venvs, dependencias, Chromium de Playwright y npm install
make infra          # RabbitMQ en Docker (o: brew install rabbitmq && brew services start rabbitmq)
make dev            # backend + worker + scraper (ventana visible) + frontend
```

Si usas el RabbitMQ de Homebrew: `export RABBITMQ_URL=amqp://guest:guest@localhost:5672/` antes de `make dev`.

Abre <http://localhost:3000>. También puedes levantar cada proceso en su propia terminal: `make backend`, `make worker`, `make scraper`, `make frontend`.

**Demo rápida del scraper** (sin cola ni backend):

```bash
make scraper-once        # abre Chromium en OANDA (1 USD → COP), resalta el valor y guarda la captura en scraper/capturas/
# u otro par:
cd scraper && .venv/bin/python -m scraper.main --once EUR MXN --visible
```

Opciones útiles: `SLOW_MO_MS=300` (ralentiza cada acción para presentar), `HIGHLIGHT_PAUSE_MS=3000`.
Catálogo de monedas: `python -m scraper.main --currencies`.

## Ejecución en Docker (headless)

```bash
cp .env.example .env     # opcional
make docker-up           # = docker compose up --build -d
make docker-logs
```

| Servicio | URL |
|---|---|
| Dashboard (PWA) | <http://localhost:3000> |
| API + documentación | <http://localhost:8000/docs> |
| Panel de RabbitMQ | <http://localhost:15672> (monitor / monitor) |
| Dashboard por HTTPS | <https://localhost> · `https://<LAN_IP>` (ver «HTTPS local») |

---

## HTTPS local (Caddy)

El servicio `caddy` del `docker-compose.yml` sirve la app por **HTTPS** con certificados de su propia autoridad
certificadora local (`tls internal`). Hace falta para instalar la PWA y recibir notificaciones desde **otro dispositivo**
(en el Mac, `http://localhost:3000` ya sirve).

1. En `.env` pon la IP del Mac en la red: `LAN_IP=192.168.x.x` (`ipconfig getifaddr en0`) y levanta: `docker compose up -d`.
2. Exporta el certificado raíz: `docker compose cp caddy:/data/caddy/pki/authorities/local/root.crt ./caddy-root.crt`
3. Confía en él una vez por dispositivo:
   - **Mac**: doble clic → Acceso a Llaveros → abrir el certificado → «Confiar» → «Al utilizar este certificado: Confiar siempre».
   - **iPhone/iPad**: envíate el archivo, instala el perfil y actívalo en Ajustes → General → Información → Ajustes de confianza de certificados.
   - **Android**: Ajustes → Seguridad → Cifrado y credenciales → Instalar un certificado → Certificado de CA.
4. Abre `https://localhost` o `https://<LAN_IP>` y vuelve a pulsar **Activar notificaciones** (cada dirección es un origen distinto).

Si cambia la IP del Mac, actualiza `LAN_IP` y reinicia: `docker compose up -d caddy`.

## PWA y notificaciones

- Pulsa **Activar notificaciones** en el dashboard o en Configuración y acepta el permiso del navegador; **Probar** envía una notificación de prueba.
- Para instalarla: icono de instalar en la barra de direcciones de Chrome/Edge, o en iPhone «Compartir → Añadir a pantalla de inicio» (en iOS las notificaciones web sólo funcionan con la app instalada, iOS 16.4+).
- Las notificaciones web exigen **https** o `http://localhost`. Para probar desde el celular usa un túnel https (p. ej. `cloudflared tunnel --url http://localhost:3000` o `ngrok http 3000`).
- Las claves VAPID se generan solas la primera vez y se guardan en la base de datos. Si las fijas en `.env` (`VAPID_PRIVATE_KEY`), no cambian aunque borres la base.

## API principal

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/currencies` · POST `/api/currencies/refresh` | catálogo de monedas de OANDA · pedir que se vuelva a leer |
| GET | `/api/pairs` | pares con último valor y reglas |
| POST/PATCH/DELETE | `/api/pairs[/{id}]` | crear, pausar/cambiar intervalo, eliminar |
| GET | `/api/pairs/{id}/rates?minutes=60` | historial |
| POST | `/api/pairs/{id}/rules` · PATCH/DELETE `/api/rules/{id}` | reglas de aviso |
| GET | `/api/stream` | eventos en tiempo real (SSE) |
| GET | `/api/alerts` | avisos disparados |
| GET | `/api/scraper/status` · `/api/scraper/snapshot/{id}` | estado y última captura del scraper |
| POST | `/api/scrape-now` | pide una lectura inmediata (por la cola) |
| GET/POST | `/api/push/public-key` · `/subscribe` · `/unsubscribe` · `/test` | Web Push |

## Estructura

```
backend/   app/main.py (API+SSE) · app/worker.py · app/service.py · app/rules.py · app/push.py
scraper/   scraper/oanda.py (extracción y catálogo) · base.py · parsing.py · overlay.py · main.py (bucle y cola) · tests/
frontend/  app/page.tsx (dashboard) · app/configuracion · app/scraper · public/sw.js · public/manifest.webmanifest
```
