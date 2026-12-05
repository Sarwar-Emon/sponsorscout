# Deploy SponsorScout (free)

- **Database:** Neon (free, 1 GB, never expires, sleeps when idle)
- **Website + API:** Render (free web service, one Docker container: `serve.py`)

## 1. Create the Neon database
1. Sign up at neon.com and create a project named `sponsorscout` (Postgres 16 or 17, region **AWS US East 2 (Ohio)**).
2. Copy the **connection string**. It looks like
   `postgresql://neondb_owner:xxxx@ep-xxxx.us-east-2.aws.neon.tech/neondb?sslmode=require`
   Keep it secret, like a password.

## 2. Load the data into Neon (from your Mac)
```bash
cd ~/Desktop/sponsorscout
source .venv/bin/activate
python -m pipeline.load --db "PASTE-NEON-CONNECTION-STRING"
```
This uploads ~1.5 million rows. It takes a few minutes.

## 3. Create the Render service
1. Push the code to GitHub.
2. On render.com: **New -> Blueprint**, pick the `sponsorscout` repo. Render reads `render.yaml`.
3. Fill in the two secret values:
   - `DATABASE_URL` = the Neon connection string
   - `GEMINI_API_KEY` = your Gemini key
4. Click **Deploy Blueprint** and wait for **Live**.

## Updating
- **Code:** `git push` -> Render redeploys by itself.
- **Data** (new DOL quarter): run `pipeline.ingest`, then step 2 again.

## Free-plan notes
- Render's free service sleeps after ~15 minutes without visitors; the first visit after that takes ~1 minute.
- Neon's free compute sleeps after 5 minutes; waking takes about a second.
