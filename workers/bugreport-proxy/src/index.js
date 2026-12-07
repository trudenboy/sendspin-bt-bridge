/**
 * Cloudflare Worker: create-only GitHub Issue proxy for sendspin-bt-bridge.
 *
 * Keeps the GitHub App private key strictly server-side (never baked into
 * public Docker images), enforces per-IP and global rate limits, validates
 * payloads, and only permits creating new issues with a fixed label.
 */

const GITHUB_API = "https://api.github.com";
const FIXED_LABELS = ["submitted-via-bridge"];
const MAX_TITLE_LEN = 200;
const MAX_BODY_LEN = 65536;
const PER_IP_MAX = 3;
const PER_IP_WINDOW_S = 3600;
const GLOBAL_MAX = 20;
const GLOBAL_WINDOW_S = 86400;

// In-isolate fallback rate-limit state (supplemented by RATE_LIMIT_KV when bound).
const ipHits = new Map();
let globalHits = [];
let cachedToken = null;
let cachedTokenExpiresAt = 0;

function jsonResponse(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}

function base64UrlEncode(bytes) {
  let binary = "";
  for (let i = 0; i < bytes.length; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function decodePemToDer(rawKey) {
  let pem = rawKey.trim();
  if (!pem.startsWith("-----BEGIN")) {
    pem = atob(pem);
  }
  const b64 = pem
    .replace(/-----BEGIN [A-Z ]+-----/g, "")
    .replace(/-----END [A-Z ]+-----/g, "")
    .replace(/\s+/g, "");
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i += 1) {
    bytes[i] = bin.charCodeAt(i);
  }
  return bytes.buffer;
}

async function signAppJwt(appId, privateKeyRaw) {
  const now = Math.floor(Date.now() / 1000);
  const header = base64UrlEncode(new TextEncoder().encode(JSON.stringify({ alg: "RS256", typ: "JWT" })));
  const payload = base64UrlEncode(
    new TextEncoder().encode(JSON.stringify({ iat: now - 60, exp: now + 600, iss: String(appId) })),
  );
  const signingInput = `${header}.${payload}`;
  const key = await crypto.subtle.importKey(
    "pkcs8",
    decodePemToDer(privateKeyRaw),
    { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const sig = await crypto.subtle.sign(
    "RSASSA-PKCS1-v1_5",
    key,
    new TextEncoder().encode(signingInput),
  );
  return `${signingInput}.${base64UrlEncode(new Uint8Array(sig))}`;
}

async function getInstallationToken(env) {
  const now = Math.floor(Date.now() / 1000);
  if (cachedToken && now < cachedTokenExpiresAt - 60) {
    return cachedToken;
  }
  const jwt = await signAppJwt(env.GITHUB_APP_ID, env.GITHUB_APP_PRIVATE_KEY);
  const resp = await fetch(
    `${GITHUB_API}/app/installations/${env.GITHUB_INSTALLATION_ID}/access_tokens`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${jwt}`,
        Accept: "application/vnd.github+json",
        "User-Agent": "sendspin-bugreport-proxy",
      },
    },
  );
  if (!resp.ok) {
    throw new Error(`GitHub token exchange failed (${resp.status})`);
  }
  const data = await resp.json();
  cachedToken = data.token;
  cachedTokenExpiresAt = now + 3500;
  return cachedToken;
}

async function checkRateLimit(env, clientIp) {
  const now = Math.floor(Date.now() / 1000);

  if (env.RATE_LIMIT_KV) {
    const hourBucket = Math.floor(now / PER_IP_WINDOW_S);
    const dayBucket = Math.floor(now / GLOBAL_WINDOW_S);
    const ipKey = `ip:${clientIp}:${hourBucket}`;
    const globalKey = `global:${dayBucket}`;

    const [ipCountRaw, globalCountRaw] = await Promise.all([
      env.RATE_LIMIT_KV.get(ipKey),
      env.RATE_LIMIT_KV.get(globalKey),
    ]);
    const ipCount = Number.parseInt(ipCountRaw || "0", 10);
    const globalCount = Number.parseInt(globalCountRaw || "0", 10);

    if (globalCount >= GLOBAL_MAX) {
      return "Global rate limit reached. Please try again later.";
    }
    if (ipCount >= PER_IP_MAX) {
      return `Rate limit reached (${PER_IP_MAX} reports per hour). Please try again later.`;
    }
    await Promise.all([
      env.RATE_LIMIT_KV.put(ipKey, String(ipCount + 1), { expirationTtl: PER_IP_WINDOW_S + 60 }),
      env.RATE_LIMIT_KV.put(globalKey, String(globalCount + 1), { expirationTtl: GLOBAL_WINDOW_S + 60 }),
    ]);
    return null;
  }

  globalHits = globalHits.filter((t) => now - t < GLOBAL_WINDOW_S);
  if (globalHits.length >= GLOBAL_MAX) {
    return "Global rate limit reached. Please try again later.";
  }
  const hits = (ipHits.get(clientIp) || []).filter((t) => now - t < PER_IP_WINDOW_S);
  if (hits.length >= PER_IP_MAX) {
    ipHits.set(clientIp, hits);
    return `Rate limit reached (${PER_IP_MAX} reports per hour). Please try again later.`;
  }
  hits.push(now);
  ipHits.set(clientIp, hits);
  globalHits.push(now);
  return null;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/health" && request.method === "GET") {
      return jsonResponse({ ok: true });
    }
    if (url.pathname !== "/v1/issues" || request.method !== "POST") {
      return jsonResponse({ error: "Not found" }, 404);
    }
    if (!env.GITHUB_APP_PRIVATE_KEY || !env.GITHUB_APP_ID || !env.GITHUB_INSTALLATION_ID || !env.GITHUB_REPO) {
      return jsonResponse({ error: "Proxy is not configured" }, 503);
    }

    const clientIp = request.headers.get("CF-Connecting-IP") || "unknown";
    const rateLimitError = await checkRateLimit(env, clientIp);
    if (rateLimitError) {
      return jsonResponse({ error: rateLimitError }, 429);
    }

    let payload;
    try {
      payload = await request.json();
    } catch {
      return jsonResponse({ error: "Invalid JSON body" }, 400);
    }

    const title = typeof payload?.title === "string" ? payload.title.trim() : "";
    const body = typeof payload?.body === "string" ? payload.body.trim() : "";
    if (title.length < 3 || title.length > MAX_TITLE_LEN) {
      return jsonResponse({ error: `title must be between 3 and ${MAX_TITLE_LEN} characters` }, 400);
    }
    if (!body || body.length > MAX_BODY_LEN) {
      return jsonResponse({ error: `body must be between 1 and ${MAX_BODY_LEN} characters` }, 400);
    }

    try {
      const token = await getInstallationToken(env);
      const ghResp = await fetch(`${GITHUB_API}/repos/${env.GITHUB_REPO}/issues`, {
        method: "POST",
        headers: {
          Authorization: `token ${token}`,
          Accept: "application/vnd.github+json",
          "Content-Type": "application/json",
          "User-Agent": "sendspin-bugreport-proxy",
        },
        body: JSON.stringify({ title, body, labels: FIXED_LABELS }),
      });
      if (!ghResp.ok) {
        return jsonResponse({ error: `GitHub API returned ${ghResp.status}` }, 502);
      }
      const issue = await ghResp.json();
      return jsonResponse(
        {
          number: issue.number,
          html_url: issue.html_url,
          id: issue.id,
        },
        201,
      );
    } catch {
      return jsonResponse({ error: "Failed to submit issue" }, 502);
    }
  },
};
