/**
 * Dregthorpe Private Lore Explorer — Cloudflare Worker
 *
 * Strictly gated by Google OAuth 2.0 (only ALLOWED_EMAIL, default robgrant7@gmail.com).
 * Reads and commits lore/*.md and guide markdown files directly to GitHub.
 *
 * Required Wrangler Secrets:
 *   GOOGLE_CLIENT_ID
 *   GOOGLE_CLIENT_SECRET
 *   SESSION_SECRET        (random 32+ char string for HMAC-SHA256 cookie signing)
 *   GITHUB_TOKEN          (Fine-grained PAT with Contents: Read & Write on robgrant7/dregthorpe-tc)
 */

const ALLOWED_FILES = [
  { path: "lore/TONE.md", group: "Lore & Canon", label: "TONE.md — Voice & Rules" },
  { path: "lore/THREADS.md", group: "Lore & Canon", label: "THREADS.md — Ongoing Stories" },
  { path: "lore/PEOPLE.md", group: "Lore & Canon", label: "PEOPLE.md — Character Arcs" },
  { path: "lore/TIMELINE.md", group: "Lore & Canon", label: "TIMELINE.md — Historical Dates" },
  { path: "lore/PLACES.md", group: "Lore & Canon", label: "PLACES.md — Locations & Streets" },
  { path: "lore/IDEAS.md", group: "Lore & Canon", label: "IDEAS.md — Approved Queue & Scratchpad" },
  { path: "USER_GUIDE.md", group: "Operations", label: "USER_GUIDE.md — Curator Handbook" },
  { path: "AGENTS.md", group: "Operations", label: "AGENTS.md — Agent Instructions" },
  { path: "README.md", group: "Operations", label: "README.md — Project Overview" },
];

const ALLOWED_PATHS = new Set(ALLOWED_FILES.map((f) => f.path));
const SESSION_COOKIE = "dregthorpe_lore_session";
const STATE_COOKIE = "dregthorpe_oauth_state";
const SESSION_TTL_SECONDS = 60 * 60 * 24 * 7; // 7 days

function base64UrlEncode(bytes) {
  let binary = "";
  const arr = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  for (let i = 0; i < arr.length; i++) binary += String.fromCharCode(arr[i]);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function base64UrlDecodeToString(str) {
  const padded = str.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((str.length + 3) % 4);
  const bin = atob(padded);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new TextDecoder().decode(bytes);
}

function utf8ToBase64(text) {
  const bytes = new TextEncoder().encode(text);
  let binary = "";
  for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
  return btoa(binary);
}

function base64ToUtf8(b64) {
  const clean = b64.replace(/\s+/g, "");
  const bin = atob(clean);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return new TextDecoder().decode(bytes);
}

async function hmacSign(secret, data) {
  const key = await crypto.subtle.importKey(
    "raw",
    new TextEncoder().encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"]
  );
  const sig = await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(data));
  return base64UrlEncode(new Uint8Array(sig));
}

function timingSafeEqual(a, b) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

function parseCookies(request) {
  const header = request.headers.get("Cookie") || "";
  const map = {};
  for (const part of header.split(";")) {
    const idx = part.indexOf("=");
    if (idx === -1) continue;
    map[part.slice(0, idx).trim()] = decodeURIComponent(part.slice(idx + 1).trim());
  }
  return map;
}

function cookieHeader(name, value, maxAge, isSecure) {
  const attrs = [
    `${name}=${encodeURIComponent(value)}`,
    "Path=/",
    "HttpOnly",
    "SameSite=Lax",
    `Max-Age=${maxAge}`,
  ];
  if (isSecure) attrs.push("Secure");
  return attrs.join("; ");
}

async function createSessionToken(email, name, secret) {
  const payload = {
    email,
    name,
    exp: Math.floor(Date.now() / 1000) + SESSION_TTL_SECONDS,
  };
  const encoded = base64UrlEncode(new TextEncoder().encode(JSON.stringify(payload)));
  const sig = await hmacSign(secret, encoded);
  return `${encoded}.${sig}`;
}

async function verifySession(request, env) {
  const cookies = parseCookies(request);
  const token = cookies[SESSION_COOKIE];
  if (!token || !env.SESSION_SECRET) return null;
  const parts = token.split(".");
  if (parts.length !== 2) return null;
  const [encoded, sig] = parts;
  const expected = await hmacSign(env.SESSION_SECRET, encoded);
  if (!timingSafeEqual(sig, expected)) return null;
  try {
    const payload = JSON.parse(base64UrlDecodeToString(encoded));
    if (!payload.exp || payload.exp < Math.floor(Date.now() / 1000)) return null;
    const allowed = (env.ALLOWED_EMAIL || "robgrant7@gmail.com").toLowerCase();
    if ((payload.email || "").toLowerCase() !== allowed) return null;
    return payload;
  } catch {
    return null;
  }
}

async function githubRequest(env, method, apiPath, body = null) {
  const url = `https://api.github.com/repos/${env.GITHUB_OWNER}/${env.GITHUB_REPO}${apiPath}`;
  const headers = {
    Authorization: `Bearer ${env.GITHUB_TOKEN}`,
    Accept: "application/vnd.github+json",
    "User-Agent": "Dregthorpe-Lore-Explorer/1.0",
    "X-GitHub-Api-Version": "2022-11-28",
  };
  if (body) headers["Content-Type"] = "application/json";
  const res = await fetch(url, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  return { ok: res.ok, status: res.status, data };
}

function jsonResponse(obj, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "Referrer-Policy": "no-referrer",
      "X-Robots-Tag": "noindex, nofollow",
      ...extraHeaders,
    },
  });
}

function htmlResponse(htmlStr, status = 200, extraHeaders = {}) {
  return new Response(htmlStr, {
    status,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
      "Content-Security-Policy":
        "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'",
      "Referrer-Policy": "no-referrer",
      "X-Frame-Options": "DENY",
      "X-Content-Type-Options": "nosniff",
      "X-Robots-Tag": "noindex, nofollow",
      ...extraHeaders,
    },
  });
}

function escapeHtmlAttr(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function loginPage(errorMsg = "") {
  const errHtml = errorMsg
    ? `<div class="alert">${escapeHtmlAttr(errorMsg)}</div>`
    : "";
  return `<!DOCTYPE html>
<html lang="en-GB">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Dregthorpe Private Lore Explorer — Sign In</title>
  <style>
    body { margin:0; font-family: Georgia, serif; background:#d8d4ca; color:#1b1a18; display:flex; align-items:center; justify-content:center; min-height:100vh; }
    .card { max-width:440px; width:92%; background:#faf8f3; border:1px solid #b5afa2; border-top:4px solid #6e261d; padding:2rem; box-shadow:0 4px 18px rgba(0,0,0,0.12); }
    h1 { margin:0 0 0.4rem 0; font-size:1.35rem; }
    p { font-family: system-ui, sans-serif; font-size:0.9rem; color:#474540; line-height:1.5; }
    .btn { display:inline-block; margin-top:1rem; background:#2a2926; color:#faf8f3; text-decoration:none; padding:0.75rem 1.25rem; font-family: system-ui, sans-serif; font-size:0.9rem; font-weight:600; border:1px solid #1b1a18; }
    .btn:hover { background:#6e261d; }
    .alert { background:#f3e0dc; border:1px solid #b67067; color:#5f1c14; padding:0.75rem; margin:1rem 0; font-family: system-ui, sans-serif; font-size:0.85rem; }
    .meta { margin-top:1.5rem; font-family: Consolas, monospace; font-size:0.75rem; color:#66635c; }
  </style>
</head>
<body>
  <div class="card">
    <h1>Dregthorpe Lore Explorer</h1>
    <p>Private curator portal for reading and updating Dregthorpe's canonical lore files. Restricted strictly to the authorised Google account.</p>
    ${errHtml}
    <a class="btn" href="/auth/login">Sign in with Google</a>
    <div class="meta">Town Clerk's Vault &middot; North Daleshire</div>
  </div>
</body>
</html>`;
}

function appPage(session) {
  const email = (session.email || "").replace(/</g, "&lt;");
  return `<!DOCTYPE html>
<html lang="en-GB">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Dregthorpe Private Lore Explorer</title>
  <style>
    :root { --soot:#1b1a18; --slate:#2a2926; --parchment:#f4f1ea; --paper:#faf8f3; --border:#c9c2b2; --oxblood:#6e261d; --brass:#9e8249; }
    * { box-sizing:border-box; }
    body { margin:0; font-family: system-ui, -apple-system, sans-serif; background:var(--parchment); color:var(--soot); height:100vh; display:flex; flex-direction:column; }
    header { background:var(--slate); color:#faf8f3; border-bottom:3px solid var(--brass); padding:0.7rem 1.2rem; display:flex; align-items:center; justify-content:space-between; gap:1rem; }
    header h1 { margin:0; font-family:Georgia, serif; font-size:1.05rem; letter-spacing:0.02em; }
    .user-bar { display:flex; align-items:center; gap:0.85rem; font-size:0.8rem; color:#dedad0; }
    .user-bar a { color:#faf8f3; text-decoration:none; border:1px solid #57534b; padding:0.28rem 0.6rem; }
    .user-bar a:hover { background:var(--oxblood); }
    .shell { flex:1; display:grid; grid-template-columns:260px 1fr; min-height:0; }
    aside { background:#ebe6da; border-right:1px solid var(--border); overflow-y:auto; padding:0.9rem 0.7rem; }
    .group-title { font-family:Consolas, monospace; font-size:0.7rem; text-transform:uppercase; letter-spacing:0.06em; color:#5c584f; margin:0.9rem 0 0.35rem 0.4rem; }
    .group-title:first-child { margin-top:0.2rem; }
    .file-btn { display:block; width:100%; text-align:left; background:transparent; border:1px solid transparent; padding:0.5rem 0.6rem; font-size:0.83rem; color:var(--soot); cursor:pointer; margin-bottom:0.2rem; }
    .file-btn:hover { background:#e1dacb; }
    .file-btn.active { background:var(--paper); border-color:var(--border); border-left:3px solid var(--oxblood); font-weight:600; }
    main { display:flex; flex-direction:column; min-height:0; background:var(--paper); }
    .toolbar { padding:0.65rem 1rem; background:var(--parchment); border-bottom:1px solid var(--border); display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:0.6rem; }
    .file-path { font-family:Consolas, monospace; font-size:0.85rem; font-weight:700; }
    .dirty-dot { color:var(--oxblood); font-size:0.78rem; margin-left:0.5rem; display:none; }
    .dirty-dot.show { display:inline; }
    .controls { display:flex; flex-wrap:wrap; align-items:center; gap:0.45rem; }
    .controls button, .controls input { font-family:inherit; font-size:0.82rem; padding:0.38rem 0.7rem; border:1px solid #9f9888; background:var(--paper); color:var(--soot); }
    .controls button { cursor:pointer; }
    .controls button.active { background:var(--slate); color:#faf8f3; border-color:var(--slate); }
    .controls button.save-btn { background:var(--oxblood); color:#faf8f3; border-color:#4f1a13; font-weight:600; }
    .controls button.save-btn:disabled { opacity:0.5; cursor:not-allowed; }
    .controls input { width:220px; }
    .workspace { flex:1; display:grid; grid-template-columns:1fr 1fr; min-height:0; }
    .workspace.mode-read { grid-template-columns:1fr; }
    .workspace.mode-read #editor-pane { display:none; }
    .workspace.mode-edit { grid-template-columns:1fr; }
    .workspace.mode-edit #preview-pane { display:none; }
    #editor-pane { display:flex; flex-direction:column; border-right:1px solid var(--border); min-height:0; }
    textarea { flex:1; width:100%; border:none; outline:none; resize:none; padding:1rem 1.2rem; font-family:Consolas, "Courier New", monospace; font-size:0.86rem; line-height:1.55; background:#fcfbf7; color:var(--soot); }
    #preview-pane { overflow-y:auto; padding:1.25rem 1.6rem; font-family:Georgia, serif; line-height:1.65; }
    #preview-pane h1, #preview-pane h2, #preview-pane h3 { color:var(--soot); border-bottom:1px solid #e2dccf; padding-bottom:0.25rem; }
    #preview-pane code { font-family:Consolas, monospace; background:#efebe0; padding:0.1rem 0.3rem; font-size:0.85em; }
    #preview-pane pre { background:#efebe0; padding:0.85rem; overflow-x:auto; border:1px solid var(--border); }
    #preview-pane blockquote { border-left:3px solid var(--oxblood); margin:0.8rem 0; padding:0.2rem 0.9rem; color:#474540; background:#f4f1ea; }
    .toast { position:fixed; bottom:1rem; right:1rem; background:var(--slate); color:#faf8f3; padding:0.7rem 1rem; font-size:0.84rem; border-left:4px solid var(--brass); display:none; max-width:420px; box-shadow:0 4px 12px rgba(0,0,0,0.2); }
    .toast.show { display:block; }
    .toast a { color:#f3d28f; }
    @media (max-width: 820px) { .shell { grid-template-columns:1fr; } aside { max-height:180px; border-right:none; border-bottom:1px solid var(--border); } .workspace { grid-template-columns:1fr; } }
  </style>
</head>
<body>
  <header>
    <h1>Dregthorpe Private Lore Explorer</h1>
    <div class="user-bar">
      <span>Signed in as <strong>${email}</strong></span>
      <a href="/auth/logout">Sign out</a>
    </div>
  </header>
  <div class="shell">
    <aside id="file-list">Loading files...</aside>
    <main>
      <div class="toolbar">
        <div>
          <span class="file-path" id="current-path">Select a file</span>
          <span class="dirty-dot" id="dirty-dot">&bull; Unsaved changes</span>
        </div>
        <div class="controls">
          <button type="button" data-mode="read">Read</button>
          <button type="button" data-mode="split" class="active">Split</button>
          <button type="button" data-mode="edit">Edit</button>
          <input type="text" id="commit-msg" placeholder="Commit message (optional)">
          <button type="button" class="save-btn" id="save-btn" disabled>Save &amp; Commit</button>
        </div>
      </div>
      <div class="workspace mode-split" id="workspace">
        <div id="editor-pane"><textarea id="editor" spellcheck="true"></textarea></div>
        <div id="preview-pane"></div>
      </div>
    </main>
  </div>
  <div class="toast" id="toast"></div>

  <script>
    let files = [];
    let currentPath = null;
    let currentSha = null;
    let savedContent = "";

    const editor = document.getElementById("editor");
    const preview = document.getElementById("preview-pane");
    const pathEl = document.getElementById("current-path");
    const dirtyEl = document.getElementById("dirty-dot");
    const saveBtn = document.getElementById("save-btn");
    const commitInput = document.getElementById("commit-msg");
    const toastEl = document.getElementById("toast");

    function showToast(htmlMsg, ms = 4500) {
      toastEl.innerHTML = htmlMsg;
      toastEl.classList.add("show");
      clearTimeout(toastEl._t);
      toastEl._t = setTimeout(() => toastEl.classList.remove("show"), ms);
    }

    function escHtml(s) {
      return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    }

    function renderMarkdown(md) {
      let out = escHtml(md);
      out = out.replace(/\`\`\`([\\s\\S]*?)\`\`\`/g, (_, c) => "<pre><code>" + c.trim() + "</code></pre>");
      out = out.replace(/^### (.*)$/gm, "<h3>$1</h3>");
      out = out.replace(/^## (.*)$/gm, "<h2>$1</h2>");
      out = out.replace(/^# (.*)$/gm, "<h1>$1</h1>");
      out = out.replace(/^---$/gm, "<hr>");
      out = out.replace(/^&gt; (.*)$/gm, "<blockquote>$1</blockquote>");
      out = out.replace(/\\*\\*(.+?)\\*\\*/g, "<strong>$1</strong>");
      out = out.replace(/\\*(.+?)\\*/g, "<em>$1</em>");
      out = out.replace(/\`([^\`]+)\`/g, "<code>$1</code>");
      out = out.replace(/^- \\[x\\] (.*)$/gm, "<li>&#9745; $1</li>");
      out = out.replace(/^- \\[ \\] (.*)$/gm, "<li>&#9744; $1</li>");
      out = out.replace(/^- (.*)$/gm, "<li>$1</li>");
      out = out.replace(/(<li>.*<\\/li>\\n?)+/g, (m) => "<ul>" + m + "</ul>");
      out = out.replace(/\\n{2,}/g, "</p><p>");
      return "<p>" + out + "</p>";
    }

    function updateDirty() {
      const dirty = currentPath && editor.value !== savedContent;
      dirtyEl.classList.toggle("show", !!dirty);
      saveBtn.disabled = !dirty;
      preview.innerHTML = renderMarkdown(editor.value);
    }

    async function loadFile(path) {
      if (currentPath && editor.value !== savedContent) {
        if (!confirm("You have unsaved changes. Discard them?")) return;
      }
      pathEl.textContent = "Loading " + path + "...";
      const res = await fetch("/api/file?path=" + encodeURIComponent(path));
      if (!res.ok) {
        showToast("Failed to load " + escHtml(path));
        return;
      }
      const data = await res.json();
      currentPath = data.path;
      currentSha = data.sha;
      savedContent = data.content;
      editor.value = data.content;
      pathEl.textContent = data.path;
      commitInput.value = "";
      document.querySelectorAll(".file-btn").forEach((b) => b.classList.toggle("active", b.dataset.path === path));
      updateDirty();
    }

    async function saveFile() {
      if (!currentPath || editor.value === savedContent) return;
      saveBtn.disabled = true;
      saveBtn.textContent = "Saving...";
      const message = commitInput.value.trim() || ("lore: update " + currentPath + " via Lore Explorer");
      const res = await fetch("/api/file", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: currentPath, content: editor.value, sha: currentSha, message })
      });
      saveBtn.textContent = "Save & Commit";
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        showToast("Save failed: " + escHtml(err.error || res.statusText), 6000);
        updateDirty();
        return;
      }
      const data = await res.json();
      currentSha = data.sha;
      savedContent = editor.value;
      commitInput.value = "";
      updateDirty();
      const link = data.commitUrl ? ' <a href="' + data.commitUrl + '" target="_blank">View commit &rarr;</a>' : "";
      showToast("Saved &amp; committed <strong>" + escHtml(currentPath) + "</strong>." + link, 6000);
    }

    document.querySelectorAll("[data-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-mode]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        const ws = document.getElementById("workspace");
        ws.className = "workspace mode-" + btn.dataset.mode;
      });
    });

    editor.addEventListener("input", updateDirty);
    saveBtn.addEventListener("click", saveFile);
    window.addEventListener("keydown", (e) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        saveFile();
      }
    });

    (async () => {
      const res = await fetch("/api/files");
      const data = await res.json();
      files = data.files || [];
      const aside = document.getElementById("file-list");
      aside.innerHTML = "";
      const groups = {};
      for (const f of files) (groups[f.group] ||= []).push(f);
      for (const [grp, list] of Object.entries(groups)) {
        const h = document.createElement("div");
        h.className = "group-title";
        h.textContent = grp;
        aside.appendChild(h);
        for (const f of list) {
          const b = document.createElement("button");
          b.type = "button";
          b.className = "file-btn";
          b.dataset.path = f.path;
          b.textContent = f.label;
          b.addEventListener("click", () => loadFile(f.path));
          aside.appendChild(b);
        }
      }
      if (files.length) loadFile(files[0].path);
    })();
  </script>
</body>
</html>`;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const isSecure = url.protocol === "https:";
    const redirectUri = `${url.origin}/auth/callback`;

    // 1. OAuth login start
    if (url.pathname === "/auth/login") {
      if (!env.GOOGLE_CLIENT_ID || !env.GOOGLE_CLIENT_SECRET || !env.SESSION_SECRET) {
        return htmlResponse(loginPage("Worker secrets (GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, SESSION_SECRET) are not configured yet."), 500);
      }
      const stateBytes = crypto.getRandomValues(new Uint8Array(24));
      const state = base64UrlEncode(stateBytes);
      const authUrl = new URL("https://accounts.google.com/o/oauth2/v2/auth");
      authUrl.searchParams.set("client_id", env.GOOGLE_CLIENT_ID);
      authUrl.searchParams.set("redirect_uri", redirectUri);
      authUrl.searchParams.set("response_type", "code");
      authUrl.searchParams.set("scope", "openid email profile");
      authUrl.searchParams.set("state", state);
      authUrl.searchParams.set("prompt", "select_account");

      return new Response(null, {
        status: 302,
        headers: {
          Location: authUrl.toString(),
          "Set-Cookie": cookieHeader(STATE_COOKIE, state, 600, isSecure),
        },
      });
    }

    // 2. OAuth callback
    if (url.pathname === "/auth/callback") {
      const code = url.searchParams.get("code");
      const state = url.searchParams.get("state");
      const cookies = parseCookies(request);
      if (!code || !state || !cookies[STATE_COOKIE] || !timingSafeEqual(state, cookies[STATE_COOKIE])) {
        return htmlResponse(loginPage("Invalid or expired OAuth state. Please try signing in again."), 400);
      }

      const tokenRes = await fetch("https://oauth2.googleapis.com/token", {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: new URLSearchParams({
          code,
          client_id: env.GOOGLE_CLIENT_ID,
          client_secret: env.GOOGLE_CLIENT_SECRET,
          redirect_uri: redirectUri,
          grant_type: "authorization_code",
        }),
      });
      const tokenData = await tokenRes.json().catch(() => ({}));
      if (!tokenRes.ok || !tokenData.access_token) {
        return htmlResponse(loginPage("Google token exchange failed. Check OAuth credentials and redirect URI."), 401);
      }

      const userRes = await fetch("https://openidconnect.googleapis.com/v1/userinfo", {
        headers: { Authorization: `Bearer ${tokenData.access_token}` },
      });
      const profile = await userRes.json().catch(() => ({}));
      const allowedEmail = (env.ALLOWED_EMAIL || "robgrant7@gmail.com").toLowerCase();

      if (!profile.email_verified || (profile.email || "").toLowerCase() !== allowedEmail) {
        return htmlResponse(
          loginPage("Access denied. This private portal is restricted to the authorised curator account."),
          403
        );
      }

      const sessionToken = await createSessionToken(profile.email, profile.name || "", env.SESSION_SECRET);
      const headers = new Headers({ Location: "/" });
      headers.append("Set-Cookie", cookieHeader(SESSION_COOKIE, sessionToken, SESSION_TTL_SECONDS, isSecure));
      headers.append("Set-Cookie", cookieHeader(STATE_COOKIE, "", 0, isSecure));
      return new Response(null, { status: 302, headers });
    }

    // 3. Logout
    if (url.pathname === "/auth/logout") {
      return new Response(null, {
        status: 302,
        headers: {
          Location: "/",
          "Set-Cookie": cookieHeader(SESSION_COOKIE, "", 0, isSecure),
        },
      });
    }

    // 4. All other routes require authenticated session for robgrant7@gmail.com
    const session = await verifySession(request, env);
    if (!session) {
      if (url.pathname.startsWith("/api/")) {
        return jsonResponse({ error: "Unauthorized" }, 401);
      }
      return htmlResponse(loginPage(), 200);
    }

    // 5. Protected API routes
    if (url.pathname === "/api/files" && request.method === "GET") {
      return jsonResponse({ files: ALLOWED_FILES });
    }

    if (url.pathname === "/api/file" && request.method === "GET") {
      const path = url.searchParams.get("path") || "";
      if (!ALLOWED_PATHS.has(path)) {
        return jsonResponse({ error: "File not allowed" }, 403);
      }
      const branch = env.GITHUB_BRANCH || "main";
      const gh = await githubRequest(env, "GET", `/contents/${path}?ref=${encodeURIComponent(branch)}`);
      if (!gh.ok) {
        return jsonResponse({ error: gh.data.message || "GitHub read failed" }, gh.status);
      }
      return jsonResponse({
        path,
        sha: gh.data.sha,
        content: base64ToUtf8(gh.data.content || ""),
      });
    }

    if (url.pathname === "/api/file" && request.method === "PUT") {
      const reqOrigin = request.headers.get("Origin");
      if (reqOrigin !== url.origin) {
        return jsonResponse({ error: "Invalid request origin" }, 403);
      }
      const body = await request.json().catch(() => null);
      if (!body || !ALLOWED_PATHS.has(body.path) || typeof body.content !== "string" || !body.sha) {
        return jsonResponse({ error: "Invalid request payload" }, 400);
      }
      const branch = env.GITHUB_BRANCH || "main";
      const gh = await githubRequest(env, "PUT", `/contents/${body.path}`, {
        message: (body.message || `lore: update ${body.path} via Lore Explorer`).slice(0, 140),
        content: utf8ToBase64(body.content),
        sha: body.sha,
        branch,
      });
      if (!gh.ok) {
        return jsonResponse({ error: gh.data.message || "GitHub commit failed" }, gh.status);
      }
      return jsonResponse({
        path: body.path,
        sha: gh.data.content?.sha,
        commitUrl: gh.data.commit?.html_url || "",
      });
    }

    // 6. Main Lore Explorer UI
    if (url.pathname === "/" || url.pathname === "") {
      return htmlResponse(appPage(session), 200);
    }

    return new Response("Not Found", { status: 404 });
  },
};
