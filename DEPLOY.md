# Deploying to Railway

This gets you a real public URL (`https://your-app.up.railway.app`) that
anyone can reach — not just your own machine.

## 1. Get the code onto GitHub
Railway deploys from a GitHub repo. Create a new repo and push this project
to it (or use Railway's CLI to deploy the local folder directly — see the
"CLI" alternative at the bottom).

## 2. Create the Railway project
1. Go to https://railway.app and sign in.
2. **New Project → Deploy from GitHub repo** → pick the repo you just pushed.
3. Railway detects the `Dockerfile` automatically and builds the image —
   no extra config needed for the build itself.

## 3. Add a Postgres database (recommended)
SQLite works, but Railway's filesystem isn't guaranteed to persist across
redeploys, so your campaigns/contacts could vanish on the next deploy.
Instead:
1. In your Railway project, **New → Database → Add PostgreSQL**.
2. Railway automatically injects a `DATABASE_URL` variable into your app's
   environment — the app already knows how to use it (it rewrites
   `postgres://…` to the async driver it needs automatically).

## 4. Set environment variables
In your app service → **Variables** tab, add the same keys from
`.env.example`:

| Variable | Set to |
|---|---|
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | your real login |
| `SECRET_KEY` | any long random string |
| `API_KEY` | a random string, for external API access (optional) |
| `SMS_MODE` | `sandbox` until you're ready to send real SMS |
| `SMS_PROVIDER` | `sparrow` or `aakash` |
| `SPARROW_TOKEN` / `SPARROW_SENDER` | from your Sparrow SMS account (if using Sparrow) |
| `AAKASH_AUTH_TOKEN` | from your AakashSMS account (if using Aakash) |
| `SMS_CONCURRENCY` / `SMS_RATE_PER_SECOND` | tune to your provider's rate limit |

Leave `DATABASE_URL` alone if you added the Postgres plugin — Railway sets
it for you.

## 5. Deploy and open it
Railway builds and deploys automatically after you save variables (and on
every push to your repo after that). Once it's live, click the generated
domain under **Settings → Networking → Public Networking** — that's your
website's URL. Open it, sign in with the admin credentials you set above.

You can also attach a custom domain there instead of the `*.up.railway.app`
one.

## Alternative: deploy without GitHub, using the CLI
```
npm install -g @railway/cli
railway login
cd nepal_sms_platform
railway init
railway up
```
Then set the same environment variables with `railway variables set KEY=value`
or in the dashboard, and add the Postgres plugin from the dashboard as above.
