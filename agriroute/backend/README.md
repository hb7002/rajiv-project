# AgriRoute backend

Needs Python 3.11 or newer. Run all commands inside the `backend` folder.

## Setup
    python -m venv .venv
    .venv\Scripts\activate          (Windows)
    source .venv/bin/activate       (Mac or Linux)
    pip install -r requirements.txt
    cd mailer
    npm install          (needs Node.js; installs nodemailer)
    cd ..
    copy .env.example .env      (Mac or Linux: cp), then fill it in

## Run
    python -m scripts.make_sample_data    (FAKE data; overwrites data/*.csv)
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
- Root directory: backend
- Build: pip install -r requirements.txt
- Start: uvicorn app.main:app --host 0.0.0.0 --port $PORT
- Environment: ENV=production, ALLOWED_HOSTS=<your-app>.onrender.com,
  ALLOWED_ORIGINS=<frontend address, with https://, no slash at end>,
  RATE_LIMIT_PER_MINUTE=600, PYTHON_VERSION=3.13.5

## Mandis by state
    python -m scripts.fetch_mandis --sample      (FAKE, no key needed)
    python -m scripts.fetch_mandis               (real; run once a day)

For real data: sign up at data.gov.in, copy your API key from My Account, then set it.
    $env:DATA_GOV_API_KEY="your-key"      (Windows PowerShell)
    export DATA_GOV_API_KEY="your-key"    (Mac or Linux)
Use your own key, not the public sample key, which returns very few rows.
A mandi appears after it has reported onion on a day you ran the script.
The live API has not been tested with this code; only a copy of its reply format.

## Settings and keys
See .env.example. Gmail needs 2-Step Verification and an App Password.
Distances need an openrouteservice key. The farmer's address, district and PIN code are
sent to that service (never name or phone).

## Where data is stored
| Data | Place |
|---|---|
| Farmers, logins, sales, OTPs, mandi prices, distances | agriroute.db (SQLite) |
| Demo prices, villages, charges | data/*.csv |
| Keys and passwords of services | .env |
| Login token | the farmer's browser, until the tab is closed |

## OTP
| OTP_MODE | What happens |
|---|---|
| console (default) | Code is printed in the server terminal |
| test | Code is also returned in the reply. Testing only; refused in production |
| email | Sent by nodemailer. Also set EMAIL_USER, EMAIL_PASS |
| twilio | Real SMS. Also set TWILIO_SID, TWILIO_TOKEN, TWILIO_FROM |

Check Twilio's current India rules and trial limits before relying on SMS.
In console mode on a host, codes appear in the server logs; farmers receive nothing.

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
Farmers and records are in agriroute.db. Many free hosts erase files on restart or redeploy.
Attach a persistent disk and set DB_PATH to a file on it.
