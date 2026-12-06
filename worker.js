/**
 * Dregthorpe Town Council — Main Cloudflare Worker
 *
 * Serves static site assets via env.ASSETS and hosts the hidden Private Lore Explorer
 * at /clerk (and /clerk/api/*), gated by Cloudflare Access (Zero Trust).
 *
 * Auth:
 *   Cloudflare Access injects the verified `Cf-Access-Authenticated-User-Email` header
 *   after authenticating the user. Requests without a matching ALLOWED_EMAIL are denied.
 *
 * Optional Secret (required for saving edits back to GitHub):
 *   GITHUB_TOKEN — Fine-grained PAT with Contents: Read & Write on robgrant7/dregthorpe-tc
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

async function githubRequest(env, method, apiPath, body = null) {
  const owner = env.GITHUB_OWNER || "robgrant7";
  const repo = env.GITHUB_REPO || "dregthorpe-tc";
  const url = `https://api.github.com/repos/${owner}/${repo}${apiPath}`;
  const headers = {
    Accept: "application/vnd.github+json",
    "User-Agent": "Dregthorpe-Lore-Explorer/1.0",
    "X-GitHub-Api-Version": "2022-11-28",
  };
  if (env.GITHUB_TOKEN) {
    headers.Authorization = `Bearer ${env.GITHUB_TOKEN}`;
  }
  if (body) headers["Content-Type"] = "application/json";
  const res = await fetch(url, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  return { ok: res.ok, status: res.status, data };
}

function jsonResponse(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Robots-Tag": "noindex, nofollow",
    },
  });
}

function htmlResponse(htmlStr, status = 200) {
  return new Response(htmlStr, {
    status,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
      "X-Frame-Options": "DENY",
      "X-Content-Type-Options": "nosniff",
      "X-Robots-Tag": "noindex, nofollow",
    },
  });
}

function getAccessEmail(request, env) {
  const email = (request.headers.get("Cf-Access-Authenticated-User-Email") || "").trim().toLowerCase();
  const allowed = (env.ALLOWED_EMAIL || "robgrant7@gmail.com").trim().toLowerCase();
  if (!email || email !== allowed) return null;
  return email;
}

function deniedPage() {
  return `<!DOCTYPE html>
<html lang="en-GB">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="robots" content="noindex, nofollow">
  <title>Restricted — Dregthorpe Town Clerk</title>
  <style>
    body { margin:0; font-family: Georgia, serif; background:#d8d4ca; color:#1b1a18; display:flex; align-items:center; justify-content:center; min-height:100vh; }
    .card { max-width:440px; width:92%; background:#faf8f3; border:1px solid #b5afa2; border-top:4px solid #6e261d; padding:1.85rem; box-shadow:0 4px 16px rgba(0,0,0,0.12); }
    h1 { margin:0 0 0.4rem; font-size:1.25rem; }
    p { font-family: system-ui, sans-serif; font-size:0.88rem; color:#474540; line-height:1.5; }
  </style>
</head>
<body>
  <div class="card">
    <h1>Restricted Parish Vault</h1>
    <p>This route requires Cloudflare Access authentication for the authorised clerk account.</p>
  </div>
</body>
</html>`;
}

function appPage(email, canSave) {
  const safeEmail = email.replace(/</g, "&lt;");
  const saveHint = canSave ? "" : " (read-only until GITHUB_TOKEN secret is set)";
  return `<!DOCTYPE html>
<html lang="en-GB">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="robots" content="noindex, nofollow">
  <title>Dregthorpe Private Lore Explorer</title>
  <style>
    :root { --soot:#1b1a18; --slate:#2a2926; --parchment:#f4f1ea; --paper:#faf8f3; --border:#c9c2b2; --oxblood:#6e261d; --brass:#9e8249; }
    * { box-sizing:border-box; }
    body { margin:0; font-family: system-ui, -apple-system, sans-serif; background:var(--parchment); color:var(--soot); height:100vh; display:flex; flex-direction:column; }
    header { background:var(--slate); color:#faf8f3; border-bottom:3px solid var(--brass); padding:0.7rem 1.2rem; display:flex; align-items:center; justify-content:space-between; gap:1rem; flex-wrap:wrap; }
    header h1 { margin:0; font-family:Georgia, serif; font-size:1.05rem; letter-spacing:0.02em; }
    .user-bar { display:flex; align-items:center; gap:0.75rem; font-size:0.8rem; color:#dedad0; }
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
    .controls input { width:200px; }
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
    @media (max-width: 820px) { .shell { grid-template-columns:1fr; } aside { max-height:175px; border-right:none; border-bottom:1px solid var(--border); } .workspace { grid-template-columns:1fr; } .workspace.mode-split #editor-pane { display:none; } }
  </style>
</head>
<body>
  <header>
    <h1>Dregthorpe Private Lore Explorer</h1>
    <div class="user-bar">
      <span><strong>${safeEmail}</strong>${saveHint}</span>
      <a href="/">Site</a>
      <a href="/cdn-cgi/access/logout">Sign out</a>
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
    const API_BASE = "/clerk/api";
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
      const res = await fetch(API_BASE + "/file?path=" + encodeURIComponent(path));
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
      const res = await fetch(API_BASE + "/file", {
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
      const res = await fetch(API_BASE + "/files");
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
    const path = url.pathname;

    // Only intercept /clerk and /clerk/*; everything else serves static site assets
    if (path === "/clerk" || path.startsWith("/clerk/")) {
      const email = getAccessEmail(request, env);
      if (!email) {
        if (path.startsWith("/clerk/api/")) {
          return jsonResponse({ error: "Unauthorized" }, 403);
        }
        return htmlResponse(deniedPage(), 403);
      }

      if (path === "/clerk/api/files" && request.method === "GET") {
        return jsonResponse({ files: ALLOWED_FILES });
      }

      if (path === "/clerk/api/file" && request.method === "GET") {
        const filePath = url.searchParams.get("path") || "";
        if (!ALLOWED_PATHS.has(filePath)) {
          return jsonResponse({ error: "File not allowed" }, 403);
        }
        const branch = env.GITHUB_BRANCH || "main";
        const gh = await githubRequest(env, "GET", `/contents/${filePath}?ref=${encodeURIComponent(branch)}`);
        if (!gh.ok) {
          return jsonResponse({ error: gh.data.message || "GitHub read failed" }, gh.status);
        }
        return jsonResponse({
          path: filePath,
          sha: gh.data.sha,
          content: base64ToUtf8(gh.data.content || ""),
        });
      }

      if (path === "/clerk/api/file" && request.method === "PUT") {
        if (!env.GITHUB_TOKEN) {
          return jsonResponse({ error: "GITHUB_TOKEN secret is not set on dregthorpe-tc Worker yet." }, 503);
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

      if (path === "/clerk" || path === "/clerk/") {
        return htmlResponse(appPage(email, Boolean(env.GITHUB_TOKEN)), 200);
      }

      return new Response("Not Found", { status: 404 });
    }

    return env.ASSETS.fetch(request);
  },
};
