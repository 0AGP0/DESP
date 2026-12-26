/**
 * DESP Cloudflare Pages Reverse Proxy (ör. desp.pages.dev → Railway Hub).
 *
 * - /api/device/* yolları web proxy üzerinden kapatılır (404);
 *   ESP32-C3 cihazlar doğrudan Railway TCP proxy adresini kullanır.
 * - DESP_ORIGIN ortam değişkeni Cloudflare Pages panelinden tanımlanır.
 */

const FORWARDED_HEADERS = [
  "authorization",
  "content-type",
  "accept",
  "accept-language",
  "cookie",
  "if-none-match",
  "if-modified-since",
];

function jsonResp(obj, status) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "no-store",
    },
  });
}

export async function onRequest(context) {
  const { request, env } = context;
  const rawOrigin = String((env && env.DESP_ORIGIN) || "").trim().replace(/\/+$/, "");
  if (!rawOrigin) {
    return jsonResp(
      { error: "origin_not_configured", message: "DESP_ORIGIN ortam değişkeni tanımlı değil." },
      503
    );
  }

  const incoming = new URL(request.url);
  if (incoming.pathname === "/api/device" || incoming.pathname.startsWith("/api/device/")) {
    return jsonResp({ error: "not_found" }, 404);
  }

  const targetUrl = new URL(incoming.pathname + incoming.search, rawOrigin + "/");
  const headers = new Headers();
  for (const name of FORWARDED_HEADERS) {
    const val = request.headers.get(name);
    if (val) headers.set(name, val);
  }

  const clientIp =
    request.headers.get("cf-connecting-ip") ||
    (request.headers.get("x-forwarded-for") || "").split(",")[0].trim();
  if (clientIp) {
    headers.set("cf-connecting-ip", clientIp);
    headers.set("x-forwarded-for", clientIp);
  }
  headers.set("x-forwarded-host", incoming.host);
  headers.set("x-forwarded-proto", incoming.protocol.replace(/:$/, ""));

  const method = request.method.toUpperCase();
  const init = {
    method,
    headers,
    redirect: "manual",
  };
  if (method !== "GET" && method !== "HEAD") {
    init.body = request.body;
  }

  let upstream;
  try {
    upstream = await fetch(targetUrl.toString(), init);
  } catch (_) {
    return jsonResp(
      { error: "upstream_unreachable", message: "DESP sunucusuna şu an ulaşılamıyor." },
      502
    );
  }

  const outHeaders = new Headers(upstream.headers);
  const loc = outHeaders.get("location");
  if (loc && loc.startsWith(rawOrigin)) {
    outHeaders.set("location", incoming.origin + loc.slice(rawOrigin.length));
  }
  if (!outHeaders.has("cache-control")) {
    outHeaders.set("cache-control", "no-store");
  }

  return new Response(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: outHeaders,
  });
}
