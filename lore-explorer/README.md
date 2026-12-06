# Dregthorpe Private Lore Explorer

A private, Google-authenticated Cloudflare Worker for reading and editing Dregthorpe's `lore/*.md` files directly against `robgrant7/dregthorpe-tc` (`main`).

Access is strictly locked to **`robgrant7@gmail.com`** via server-side Google OAuth 2.0 + HMAC-SHA256 signed `HttpOnly` cookies.

---

## One-Time Deploy Guide (5 Minutes)

### 1. Create Google OAuth Credentials
1. Open [console.cloud.google.com/apis/credentials](https://console.cloud.google.com/apis/credentials).
2. Create (or select) a project, then configure **OAuth consent screen** (External, add `robgrant7@gmail.com` as a Test User).
3. Click **Create Credentials → OAuth client ID → Web application**.
4. Name it `Dregthorpe Lore Explorer`.
5. Under **Authorized redirect URIs**, add your Worker callback URL (you'll get the exact URL after Step 4, usually):
   `https://dregthorpe-lore-explorer.<your-subdomain>.workers.dev/auth/callback`
6. Copy the **Client ID** and **Client Secret**.

### 2. Create a Fine-Grained GitHub Personal Access Token
1. Go to [github.com/settings/tokens?type=beta](https://github.com/settings/tokens?type=beta) → **Generate new token**.
2. Repository access: **Only select repositories** → `robgrant7/dregthorpe-tc`.
3. Permissions → Repository permissions → **Contents: Read and write**.
4. Generate and copy the token.

### 3. Set Cloudflare Worker Secrets
From the `lore-explorer/` folder:
```bash
cd lore-explorer
npx wrangler login
npx wrangler secret put GOOGLE_CLIENT_ID
npx wrangler secret put GOOGLE_CLIENT_SECRET
npx wrangler secret put GITHUB_TOKEN
npx wrangler secret put SESSION_SECRET
```
*(For `SESSION_SECRET`, paste any random 32+ character string.)*

### 4. Deploy
```bash
npx wrangler deploy
```
Copy the `*.workers.dev` URL Wrangler prints, make sure `<url>/auth/callback` is listed in your Google OAuth Authorized redirect URIs, and open the URL in your browser to sign in with `robgrant7@gmail.com`.
