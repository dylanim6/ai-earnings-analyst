# Setup (about 15 minutes, $0)

Do these in order. You don't need to touch any code.

## 1. Get the three free keys

**A. Gemini (the AI)**
1. Go to **aistudio.google.com** and sign in with a Google account.
2. Click **Get API key → Create API key**.
3. Copy the key (it starts with `AIza…`) into a notes app for now.

**B. Finnhub (consensus estimates + actual results)**
1. Go to **finnhub.io** and click **Get free API key**. Register with your email.
2. Your key is shown on the dashboard. Copy it.

**C. SEC contact line (no signup)**
The SEC asks automated tools to identify themselves. Your "key" is just your name and email, e.g.
`Dylan Im dylan.im@example.com`. Use a real email.

## 2. Add the keys to GitHub (they stay private)
In the repository: **Settings → Secrets and variables → Actions → New repository secret**. Add three secrets with these exact names:

| Name | Value |
|---|---|
| `GEMINI_API_KEY` | your Gemini key |
| `FINNHUB_API_KEY` | your Finnhub key |
| `SEC_USER_AGENT` | `Your Name your@email.com` |

## 3. Let the bot save its predictions
**Settings → Actions → General → Workflow permissions →** select **Read and write permissions → Save**.

## 4. Turn on the public scorecard website
**Settings → Pages → Build and deployment → Source: Deploy from a branch → Branch: `main`, folder `/docs` → Save.**
After a minute or two, your site is live at `https://<username>.github.io/ai-earnings-analyst/`.

## 5. Run it once by hand
**Actions tab → "Daily analyst run" → Run workflow.**
- Green check: it works. From now on it runs every morning by itself.
- Red X: open the run, copy the error, and send it to Claude.

## Notes
- The repository must be **public**. That keeps GitHub Actions free, and the public commit history is your proof that predictions were made before the results came out.
- GitHub pauses scheduled jobs on public repos after 60 days with no activity. The bot's own commits count as activity, but if it ever stops, press **Run workflow** once.
- Never paste your keys into a file in the repo. Only put them in Secrets.
