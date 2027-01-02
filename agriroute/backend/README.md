# AgriRoute

FastAPI serves both the API and the mobile web interface. No separate frontend
server or Node mailer is needed. Use Python 3.13. Run from agriroute/backend.

## Quick start

1. Install dependencies with `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`.
2. Try `.\.venv\Scripts\python.exe -m scripts.demo_insights` for an isolated
   demo. Open http://127.0.0.1:8000/app/signup.html, register with test details
   in Maharashtra, district Nashik, and take the six-digit code from the
   terminal. Stopping the demo removes its accounts and synthetic prices.
3. For a persistent setup, copy .env.example to .env only if .env is missing.
   Set the variables below. Do not paste them into frontend files or commits.

| Name | How to obtain it |
| --- | --- |
| DATABASE_URL | In Neon, create a Postgres project and choose Connect. Copy the connection URI with its TLS parameters. Use a direct connection for migration. |
| OTP_MODE | Set to email for Brevo. Use console only for local tests. |
| BREVO_API_KEY | Create an API key under Brevo Settings, SMTP & API, API Keys & MCP. |
| BREVO_SENDER_EMAIL | Verify this sender in Brevo. A Gmail app password is unnecessary. |
| ORS_API_KEY | Optional road distances. Manual trip costs work offline. |

### PostgreSQL and old accounts

Setting DATABASE_URL selects PostgreSQL. Development without a URL uses
SQLite. Production requires PostgreSQL and Brevo. The server creates tables
at startup. Use a dedicated database or schema accessible only by the backend.
A new database starts empty. To keep old data, stop writers, back up the
SQLite file and run these commands **before importing prices or signing up**.

```powershell
.\.venv\Scripts\python.exe -m scripts.migrate_sqlite
.\.venv\Scripts\python.exe -m scripts.migrate_sqlite --apply
```

The first command reads counts only. The second copies accounts, sales,
price history, mapping caches and alert preferences to an empty target.
It retains password hashes and IDs. Sign in again after migration. Sessions,
OTP codes and audio are excluded. The source is opened read-only.
Skip migration when starting fresh.

### Run the real app

```powershell
.\.venv\Scripts\python.exe -m scripts.fetch_mandis --all
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/ready and check for postgresql and email_ready.
This checks configuration and database connectivity. Verify actual delivery
from the signup screen. Visit the overview to choose a crop and district,
enter whole-trip costs, compare a trader offer and check planting windows.
The Mandis screen uses freight per quintal. Outlook and Sales use the same
crop and state selection. Example CSV markets are labelled separately.

### Deploy and refresh

The repository root has a Render Blueprint (render.yaml). Connect the repo
in Render, create a Blueprint and enter DATABASE_URL, BREVO_API_KEY and
BREVO_SENDER_EMAIL in its secrets. Set ORS_API_KEY if needed. Frontend and
backend share the generated origin. The free host can sleep when idle.
No deployment or message delivery is triggered by these local files.

For daily imports, place DATABASE_URL in GitHub Actions
repository secrets and enable the repository variable ENABLE_MANDI_IMPORT=true.
After the workflow reaches the default branch, run Import daily mandi prices
manually first. The scheduled run is at 19:07 IST and may be delayed.
It never sends messages. Import historical data separately for older prices.

### Model handoff

The integration point is app/services/forecaster.py, function predict(series,
as_of, horizon). The input is chronological (date, INR/kg) observations,
an India calendar date and a horizon in days. Filter observations to as_of
before inference, including in historical evaluation. Return a mapping
with numeric low, expected and high in INR/kg or None for insufficient data.
The existing baseline remains until the trained predictor is supplied.
No offline training job is part of deployment.

### Testing

Pytest ignores DATABASE_URL so it cannot write to your app database.
For PostgreSQL integration tests set TEST_POSTGRES_URL to a dedicated,
direct test connection with permission to create temporary schemas.
Without that variable the suite uses SQLite. The legacy migration test
always runs on SQLite.


## Kisaan Marg backend walkthrough

Run these PowerShell commands from `agriroute/backend`. Keep your existing .env.
Use the project virtual environment. For a fresh install, create the environment
as described below and install requirements.txt. Email OTP runs directly in Python over HTTPS.

### 1. Offline test with no keys

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.demo_insights --check
.\.venv\Scripts\python.exe -m scripts.demo_insights
```

Open http://127.0.0.1:8000/docs. The terminal prints two clickable URLs and
a JSON body for POST /insights/decision. Select Try it out, paste the JSON,
then Execute. Increase the second market's transport_rs to 5000 to see how
the ranking changes. Change trader_offer_per_kg to 30 to test farm pickup.
The demo generates synthetic tomato data for two Nashik markets in a temporary
database. Ctrl+C stops it. The automated tests use isolated data and mock voice
and SMS calls. No real messages are sent.

### 2. Real data

Stop the server and back up agriroute.db before the first upgrade. Startup
migrates legacy market_prices rows as Onion. Use separate DB_PATH settings
for experiments and live use. The importer removes sample rows on the first
valid live import. No changes are needed to data/*.csv for /insights.

| Setting in .env | Purpose |
| --- | --- |
| ORS_API_KEY | [Openrouteservice](https://openrouteservice.org/) address geocoding and road distances |
| TWILIO_SID, TWILIO_TOKEN | Twilio Account SID and Auth Token for signed inbound requests, outbound messages and media |
| TWILIO_FROM | SMS-enabled sender for outbound SMS, including daily alerts |
| PUBLIC_BASE_URL | Public HTTPS origin without path, e.g. https://api.example.org |
| ALLOWED_HOSTS | Comma-separated hosts including the public hostname without scheme and localhost,127.0.0.1,testserver for local testing |
| SARVAM_API_KEY | [Sarvam](https://docs.sarvam.ai/) subscription key for translation and voice |
| OTP_MODE | email for Brevo, console or test for local development |
| BREVO_API_KEY | Brevo API key for transactional email |
| BREVO_SENDER_EMAIL | Verified Brevo sender address |

Email signup verifies the email only. Phone numbers remain account identifiers.
Enable only providers you intend to use.
Do not commit .env. No OpenAI, weather or credit data key is used.

```powershell
.\.venv\Scripts\python.exe -m scripts.fetch_mandis --all
.\.venv\Scripts\python.exe -m scripts.price_history --csv .\history.csv
.\.venv\Scripts\python.exe -m scripts.price_history --evaluate
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

The history CSV is optional and must be supplied separately. Use UTF-8 and
the following headers. The example illustrates the format only.

```csv
commodity,state,district,market,arrival_date,modal_price,variety,grade
Tomato,Maharashtra,Nashik,Example,01/01/2025,2100,Local,FAQ
```

Use DD/MM/YYYY and rupees per **quintal**. Variety and grade are optional.
Match market spellings to the daily feed. Each market, crop, day, variety and
grade combination is upserted. Daily prices use the median in Rs/kg. Run
fetch_mandis daily, or use --crop Tomato for one crop. It cannot backfill years
of history. Check accepted counts and coverage. Evaluation reports unique
real states and markets, and mean absolute percentage error per crop, market
and horizon on every seventh observation among the last 180 observations.
A missing score means no predictions were possible. Use representative held-out
data before evaluating the 15% target.

### 3. Test live routes in Swagger

- GET /insights/crops returns exact crop names. Use them with GET
  /state-mandis?state=Maharashtra&commodity=Tomato. Copy market_id.
- GET /insights/forecast accepts commodity, market_id and horizon 7 or 14.
  Predictions are Rs/kg. The ridge model learns relative changes from recent
  price lags and averages. The low/high range uses historical residuals and
  has no guaranteed coverage. Start with at least 90 recent daily observations.
  Gaps, insufficient history or a price older than three days can cause 422.
  The older /forecast and /recommend routes still use CSV mandi IDs.
- POST /insights/decision accepts the demo JSON with real market IDs as trips
  keys. Enter total trip costs, fees and hours for the entire load. Time is
  valued in Rs/hour. Storage loss is a fraction from 0 to 1. Omit the optional
  offer if no trader is involved. The range compares net farm pickup with
  gross mandi price. Stale markets are excluded. With incomplete forecasts,
  review each week_net_rs before acting.
- GET /insights/plan uses commodity, state, district and maturity_days.
  It ranks months with at least three market-day observations in each of
  the previous three calendar years. Two comparable months are required.
  The candidate window shifts the highest-price month back by the specified
  maturity period. It does not assess soil, weather, yields or agronomic suitability.

### 4. Test SMS and WhatsApp

1. Register via the existing /auth routes. Use Authorize in local Swagger
   with the returned bearer token. Call GET /mandi-distances with your
   profile state and commodity. Repeat until pending is zero. Review the
   matched location. Refresh after changing address or importing new markets.
2. GET /messages/preview?text=tomato&language=en checks the price reply
   without messaging a phone. Results use recent real prices in the profile
   state within 50 km by cached road distance. Approximate distances show ~.
   The highest gross price wins. Use /insights/decision for net comparison.
3. Configure a Twilio inbound SMS number and WhatsApp sandbox or approved
   sender. Point each incoming message webhook to PUBLIC_BASE_URL/messages/twilio
   using HTTP POST, no query string. Use the standard Auth Token signature.
   Unsigned requests receive 403 when configured. The reverse proxy must
   preserve form data. Check provider availability, consent, sender registration
   and delivery requirements for your destination before sending.
4. From the registered +91 number, send tomato for a one-off reply. Send
   LANG hi then a crop in Hindi. Supported codes are en, hi, mr, gu, pa, bn,
   ta, te, kn and ml. Text supports single-crop queries and explicit English
   commands. Translation and speech use Sarvam. Send a short WhatsApp voice
   note (up to 30 seconds and 2 MB) for an audio reply. Audio input goes to
   Sarvam. Replies are served by random URLs expiring in ten minutes. Avoid
   logging those URLs. Voice work runs in the API process after acknowledgement.
5. Send ALERT tomato **by SMS** to opt in for one daily crop. STOP cancels.
   The following first command counts eligible users. The second sends real,
   potentially billable SMS.

```powershell
.\.venv\Scripts\python.exe -m scripts.daily_alerts
.\.venv\Scripts\python.exe -m scripts.daily_alerts --send
```

In Windows Task Scheduler, create daily actions with the absolute path to
.venv\\Scripts\\python.exe and Start in set to the backend folder. Run
`-m scripts.fetch_mandis --all` before `-m scripts.daily_alerts --send`.
The sender reserves one submission per farmer per India calendar day. Inspect
sms_runs and the provider console for failed or pending attempts. Ambiguous
failures are not automatically retried. Submitted means accepted by the API.
Measure actual delivery, response latency and pilot participation separately.


Needs Python 3.11 or newer. Run all commands inside the `backend` folder.

## Setup
    python -m venv .venv
    .venv\Scripts\activate          (Windows)
    source .venv/bin/activate       (Mac or Linux)
    pip install -r requirements.txt
    copy .env.example .env      (Mac or Linux: cp), then fill it in

## Run
    uvicorn app.main:app --reload
    Open http://localhost:8000/docs

## Test
    python -m pytest

## Data files (in data/)
| File | Columns |
|---|---|
| prices.csv | date (YYYY-MM-DD), mandi_id, modal_price (Rs per kg) |
| mandis.csv | mandi_id, name |
| villages.csv | village_id, name |
| vehicles.csv | vehicle_type, capacity_kg, rate_per_km (per one-way km) |
| distances.csv | village_id, mandi_id, km |
| charges.csv | mandi_id, commission_rate (0.04 = 4%), loading_per_quintal, other |

IDs use only lowercase letters, digits and _. Restart the server after changing data.

## Deploy (Render web service)
- Root directory: agriroute/backend
- Build: pip install -r requirements.txt
- Start: uvicorn app.main:app --host 0.0.0.0 --port $PORT
- Environment: ENV=production, ALLOWED_HOSTS=<your-app>.onrender.com,
  ALLOWED_ORIGINS=<frontend address, with https://, no slash at end>,
  RATE_LIMIT_PER_MINUTE=600, PYTHON_VERSION=3.13.5

## Mandis by state
    python -m scripts.fetch_mandis --sample      (FAKE, no key needed)
    python -m scripts.fetch_mandis               (real; run once a day)

Daily reports come from the [India API Agmarknet mirror](https://api.dharun.dev/docs/mandi).
No government API key is used. Reports may lag or be missing for individual crops.
Run python -m scripts.fetch_mandis --all --timeout 20 for a manual refresh.
Only fresh successful imports trigger cleanup for that crop. Keep PRICE_RETENTION_DAYS=90
for recent trends and forecasts. Older district monthly medians are retained for
three complete prior calendar years plus the current year. Sales and accounts are
preserved. Old daily benchmarks can disappear from past sales after cleanup.
A failed feed keeps the last data, and storage is not a hard byte cap.

## Settings and keys
In Brevo, verify a sender in Settings > Senders, Domains & Dedicated IPs.
Generate an API key under Settings > SMTP & API > API Keys & MCP.
Set BREVO_API_KEY and BREVO_SENDER_EMAIL in .env or the host's secrets.
Restart the server. POST /auth/otp/request with phone and email, then use the
same values with the code in POST /auth/signup. Missing configuration returns
503 locally. A provider error returns 502. Check Brevo transactional logs
for delivery status. Production requires configured email mode.

| OTP_MODE | What happens |
|---|---|
| email (default) | Brevo transactional email |
| console | Local terminal only |
| test | Local automated tests return the code in the reply |

## Pages
Open http://localhost:8000 for login, signup, dashboard and profile.

## Postman
Start the server with OTP_MODE=test and load sample mandis (above).
Import postman/AgriRoute.postman_collection.json and run the collection in order.

## New price data
Replace data/prices.csv. The server reads the new file without a restart.
/compare rebuilds past predictions using only earlier prices. A model trained on those
dates would look better than it is, so judge accuracy on dates it was not trained on.

## Security: what is and is not covered
Covered: OTP check at signup, hashed passwords, 7 day login sessions, login attempt limit, each farmer sees only
their own records, input validation, request size and rate limits, allowed hosts and origins,
security headers, hidden error details, API docs off in production.
Not covered: there is no password reset, and the
database is not encrypted. Rate limits are kept in memory and may be shared behind a proxy.

## Database on a host
Keep production records in PostgreSQL. Local agriroute.db is only used in development without DATABASE_URL.
