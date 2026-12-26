import test from "node:test";
import assert from "node:assert/strict";
import { onRequest } from "./functions/[[path]].js";

function makeContext(url, { method = "GET", headers = {}, body = undefined, env = {} } = {}) {
  const init = { method, headers };
  if (body !== undefined) init.body = body;
  return {
    request: new Request(url, init),
    env,
  };
}

test("DESP_ORIGIN tanımlı değilse 503 döner", async () => {
  const res = await onRequest(makeContext("https://desp.pages.dev/", { env: {} }));
  assert.equal(res.status, 503);
  const data = await res.json();
  assert.equal(data.error, "origin_not_configured");
});

test("/api/device/* yolları 404 ile kapatılır ve upstream çağrılmaz", async () => {
  let called = 0;
  const origFetch = globalThis.fetch;
  globalThis.fetch = async () => {
    called += 1;
    return new Response("unexpected", { status: 200 });
  };
  try {
    for (const p of ["/api/device/bind", "/api/device/desp-cast-01/sync", "/api/device/desp-cast-01/heartbeat"]) {
      const res = await onRequest(
        makeContext("https://desp.pages.dev" + p, {
          method: p.endsWith("/sync") ? "GET" : "POST",
          env: { DESP_ORIGIN: "https://upstream.up.railway.app" },
        })
      );
      assert.equal(res.status, 404, p);
      const data = await res.json();
      assert.equal(data.error, "not_found");
    }
    assert.equal(called, 0);
  } finally {
    globalThis.fetch = origFetch;
  }
});

test("GET /api/home güvenli başlıklarla upstream'e iletilir ve Cache-Control no-store korunur", async () => {
  let seenUrl = "";
  let seenHeaders = null;
  const origFetch = globalThis.fetch;
  globalThis.fetch = async (url, opts) => {
    seenUrl = String(url);
    seenHeaders = new Headers(opts.headers);
    return new Response(JSON.stringify({ ok: true }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  };
  try {
    const res = await onRequest(
      makeContext("https://desp.pages.dev/api/home?view=abc", {
        headers: {
          Authorization: "Bearer gizli",
          "CF-Connecting-IP": "198.51.100.42",
          Accept: "application/json",
        },
        env: { DESP_ORIGIN: "https://upstream.up.railway.app/" },
      })
    );
    assert.equal(res.status, 200);
    assert.equal(seenUrl, "https://upstream.up.railway.app/api/home?view=abc");
    assert.equal(seenHeaders.get("authorization"), "Bearer gizli");
    assert.equal(seenHeaders.get("cf-connecting-ip"), "198.51.100.42");
    assert.equal(seenHeaders.get("x-forwarded-for"), "198.51.100.42");
    assert.equal(res.headers.get("cache-control"), "no-store");
  } finally {
    globalThis.fetch = origFetch;
  }
});

test("POST /api/setup/4821 JSON gövdesi ve Content-Type eksiksiz iletilir", async () => {
  let seenMethod = "";
  let seenBody = "";
  let seenCt = "";
  const origFetch = globalThis.fetch;
  globalThis.fetch = async (_url, opts) => {
    seenMethod = opts.method;
    seenCt = new Headers(opts.headers).get("content-type") || "";
    seenBody = await new Response(opts.body).text();
    return new Response(JSON.stringify({ ok: true }), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  };
  try {
    const payload = JSON.stringify({ name: "Pamuk", pin: "2580" });
    const res = await onRequest(
      makeContext("https://desp.pages.dev/api/setup/4821", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payload,
        env: { DESP_ORIGIN: "https://upstream.up.railway.app" },
      })
    );
    assert.equal(res.status, 200);
    assert.equal(seenMethod, "POST");
    assert.equal(seenCt, "application/json");
    assert.equal(seenBody, payload);
  } finally {
    globalThis.fetch = origFetch;
  }
});

test("Upstream 302 Location başlığı proxy origin'ine yeniden yazılır", async () => {
  const origFetch = globalThis.fetch;
  globalThis.fetch = async () =>
    new Response(null, {
      status: 302,
      headers: { Location: "https://upstream.up.railway.app/web/app.html?view=tok" },
    });
  try {
    const res = await onRequest(
      makeContext("https://desp.pages.dev/old", {
        env: { DESP_ORIGIN: "https://upstream.up.railway.app" },
      })
    );
    assert.equal(res.status, 302);
    assert.equal(res.headers.get("location"), "https://desp.pages.dev/web/app.html?view=tok");
  } finally {
    globalThis.fetch = origFetch;
  }
});
