import assert from "node:assert/strict";
import { readFile, readdir } from "node:fs/promises";
import { resolve } from "node:path";
import { test } from "node:test";
import { Miniflare } from "miniflare";

const origin = "https://legacy.example.test";
const publicOrigin = "https://agmath.example.workers.dev";
const devClient = "client_test_agmath";
const devKey = "test-not-a-real-credential";
const cookieName = "__Host-agmath_session";
const fakeEmails = {"first@example.test":"user_FIRSTEXAMPLE001", "second@example.test":"user_SECONDEXAMPLE002"};

test("email verification, session isolation and explicit legacy migration", async () => {
  const issued = new Set();
  const providerRequests = [];
  const modulesRoot = resolve("dist/server");
  const additionalModules = (await readdir(modulesRoot, { recursive: true }))
    .filter(path => path !== "index.js" && /\.m?js$/.test(path));
  const mf = new Miniflare({
    modulesRoot,
    modules: ["index.js", ...additionalModules].map(path => ({ type: "ESModule", path: resolve(modulesRoot, path) })),
    compatibilityDate: "2026-05-15", compatibilityFlags: ["nodejs_compat"],
    assets: { directory: resolve("dist/client"), binding: "ASSETS",
      routerConfig: { has_user_worker: true, invoke_user_worker_ahead_of_assets: true } },
    d1Databases: { DB: "agmath-test" }, r2Buckets: { BUCKET: "agmath-test" },
    bindings: {
      WORKOS_CLIENT_ID: devClient, WORKOS_API_KEY: devKey,
      AGMATH_PUBLIC_ORIGIN: publicOrigin, AGMATH_LEGACY_ORIGIN: origin,
    },
    outboundService: async request => {
      const url = new URL(request.url);
      providerRequests.push(url.origin + url.pathname);
      assert.equal(url.origin, "https://api.workos.com");
      const data = await request.json();
      if (url.pathname.endsWith("/magic_auth")) {
        assert.equal(request.headers.get("authorization"), `Bearer ${devKey}`);
        issued.add(data.email);
        return Response.json({ code: "123456" });
      }
      assert.ok(url.pathname.endsWith("/authenticate"));
      assert.equal(data.client_id, devClient);
      assert.equal(data.client_secret, devKey);
      assert.equal(data.grant_type, "urn:workos:oauth:grant-type:magic-auth:code");
      if (data.code !== "123456" || !issued.delete(data.email)) return Response.json({}, {status: 401});
      return Response.json({ user: {id: fakeEmails[data.email], email: data.email, email_verified: true} });
    },
  });

  try {
    const db = await mf.getD1Database("DB");
    for (const file of ["0000_condemned_masque.sql", "0001_spooky_lethal_legion.sql"]) {
      const sql = await readFile(`drizzle/${file}`, "utf8");
      await db.batch(sql.split("--> statement-breakpoint").map(part => db.prepare(part.trim())));
    }

    const hit = (path, { method = "GET", body, headers = {}, cookie, from = origin } = {}) => mf.dispatchFetch(origin + path, {
      method, headers: { ...headers, ...(method !== "GET" ? { origin: from } : {}),
        ...(body ? { "content-type": "application/json" } : {}), ...(cookie ? { cookie } : {}) },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
    const send = (body, from) => hit("/api/account/send", { method: "POST", body, from });
    const verify = body => hit("/api/account/verify", { method: "POST", body });
    const legacy = { "oai-authenticated-user-id": "old-account", "oai-authenticated-user-email": "first@example.test" };
    const landing = await hit("/");
    assert.equal(landing.status, 200);
    assert.match(await landing.text(), /用邮箱登录或注册/);
    assert.equal((await hit("/api/learning/workspace", { headers: legacy })).status, 401);
    assert.equal((await send({email:"first@example.test"}, "https://another.example.test")).status, 403);
    const sent = await send({email:" FIRST@example.test "}, publicOrigin);
    const sendResult = await sent.json();
    assert.equal(sent.status, 200, JSON.stringify({ sendResult, providerRequests }));
    assert.deepEqual(sendResult, { ok: true });
    assert.equal((await verify({email:"first@example.test",code:"000000"})).status, 400);
    const first = await verify({email:"first@example.test",code:"123456"});
    assert.equal(first.status, 200);
    const setCookie = first.headers.get("set-cookie");
    assert.match(setCookie, /Secure; HttpOnly; SameSite=Lax/);
    const firstSession = setCookie.split(";", 1)[0];
    assert.match(firstSession, new RegExp(`^${cookieName}=[a-f0-9]{64}$`));
    assert.equal((await verify({email:"first@example.test",code:"123456"})).status, 400);

    const otherAddress = "second@example.test";
    assert.equal((await send({email:otherAddress})).status, 200);
    const second = await verify({email:otherAddress,code:"123456"});
    assert.equal(second.status, 200);
    const secondSession = second.headers.get("set-cookie").split(";", 1)[0];
    const book = "9d100000-1111-2222-3333-444455556666";
    await db.batch([
      db.prepare("INSERT INTO ag_books(id,owner,title,bytes,page,created) VALUES(?,?,?,?,?,?)").bind(book, "old-account", "QA only", 10, 7, 1),
      db.prepare("INSERT INTO ag_threads(id,owner,book,title,created) VALUES(?,?,?,?,?)").bind("legacy-thread","old-account",book,"QA chat",1),
      db.prepare("INSERT INTO ag_turns(id,owner,thread,question,answer,page,created) VALUES(?,?,?,?,?,?,?)").bind("legacy-turn","old-account","legacy-thread","Q","A",7,1),
      db.prepare("INSERT INTO ag_exams(id,owner,title,paper,created) VALUES(?,?,?,?,?)").bind("legacy-exam","old-account","QA exam","[]",1),
    ]);
    const move = (cookie, headers = legacy, from = origin) => hit("/api/account/migrate", {method:"POST", cookie, headers, from});
    assert.equal((await move(secondSession)).status, 403);
    assert.equal((await move(firstSession, legacy, publicOrigin)).status, 403);
    assert.equal((await move(firstSession, {})).status, 401);
    assert.equal((await move(firstSession)).status, 200);
    assert.equal((await move(firstSession)).status, 200);
    for (const table of ["ag_books", "ag_threads", "ag_turns", "ag_exams"]) {
      const row = await db.prepare(`SELECT owner FROM ${table}`).first();
      assert.equal(row.owner, `workos:${fakeEmails["first@example.test"]}`);
    }
    const stash = await (await hit("/api/learning/workspace", {cookie:firstSession})).json();
    assert.equal(stash.books[0].page, 7);
    assert.equal((await hit(`/api/learning/books/${book}/threads`, {cookie:secondSession})).status, 404);
    assert.equal((await hit("/api/account/logout", {method:"POST", cookie:firstSession})).status, 200);
    assert.equal((await hit("/api/learning/workspace", {cookie:firstSession})).status, 401);
  } finally { await mf.dispose(); }
});

test("the public address forwards only the app session and preserves its host", async () => {
  const token = "a".repeat(64);
  const mf = new Miniflare({
    modules: true, scriptPath: resolve("hosting/worker.mjs"),
    compatibilityDate: "2026-05-15", bindings: { AGMATH_UPSTREAM: origin },
    outboundService: request => {
      assert.equal(new URL(request.url).origin, origin);
      assert.equal(request.headers.get("cookie"), `${cookieName}=${token}`);
      assert.equal(request.headers.get("oai-authenticated-user-id"), null);
      return new Response(null, {status:302,headers:[
        ["location", `${origin}/account`], ["set-cookie", `old=legacy; Path=/`],
        ["set-cookie", `${cookieName}=${token}; Path=/; Secure; HttpOnly`],
      ]});
    },
  });
  try {
    const result = await mf.dispatchFetch(publicOrigin + "/", {redirect:"manual",headers:{
      "cookie": `oai-session=temp; ${cookieName}=${token}; unrelated=1`, "oai-authenticated-user-id":"ignored",
    }});
    assert.equal(result.headers.get("location"), publicOrigin+"/account");
    assert.equal(result.headers.get("cache-control"), "private, no-store");
    assert.doesNotMatch(result.headers.get("set-cookie"), /old=legacy/);
    assert.match(result.headers.get("set-cookie"), /agmath_session/);
    assert.equal((await mf.dispatchFetch(publicOrigin + "/signin-with-chatgpt")).status, 404);
  } finally { await mf.dispose(); }
});
