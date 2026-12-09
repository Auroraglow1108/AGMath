const sessionName = "__Host-agmath_session";
const forwardedHeaders = ["accept", "accept-language", "content-type", "content-length", "origin", "range",
  "if-none-match", "if-modified-since", "x-agmath-filename", "x-agmath-provider", "x-agmath-model", "x-agmath-key"];

export default {
  async fetch(request, env) {
    const source = new URL(request.url);
    const base = new URL(env.AGMATH_UPSTREAM);
    if (base.protocol !== "https:" || base.origin !== env.AGMATH_UPSTREAM || base.origin === source.origin) {
      return new Response("AGMath upstream is not configured.", { status: 503 });
    }

    let path;
    try { path = decodeURIComponent(source.pathname).replace(/\/{2,}/g, "/").replace(/\/$/, ""); }
    catch { return new Response(null, { status: 400 }); }
    if (["/signin-with-chatgpt", "/signout-with-chatgpt", "/callback", "/api/account/migrate"].includes(path.toLowerCase())) {
      return new Response(null, { status: 404 });
    }
    const upstream = new URL(base.origin);
    upstream.pathname = source.pathname;
    upstream.search = source.search;
    if (path === "/account/migrate") return Response.redirect(upstream, 302);

    const headers = new Headers();
    for (const name of forwardedHeaders) {
      const value = request.headers.get(name);
      if (value !== null) headers.set(name, value);
    }
    const session = request.headers.get("cookie")?.match(new RegExp(`(?:^|;\\s*)${sessionName}=([a-f0-9]{64})(?:;|$)`))?.[1];
    if (session) headers.set("cookie", `${sessionName}=${session}`);

    const response = await fetch(upstream, { method: request.method, body: request.body, headers, redirect: "manual" });
    const resultHeaders = new Headers(response.headers);
    resultHeaders.delete("set-cookie");
    const cookies = response.headers.getSetCookie?.() ?? [response.headers.get("set-cookie") ?? ""];
    for (const cookie of cookies) {
      if (cookie.startsWith(`${sessionName}=`)) resultHeaders.append("Set-Cookie", cookie);
    }

    const location = resultHeaders.get("location");
    if (location) {
      const destination = new URL(location, upstream);
      if (destination.origin === base.origin) {
        const sameHost = new URL(source.origin);
        sameHost.pathname = destination.pathname;
        sameHost.search = destination.search;
        sameHost.hash = destination.hash;
        resultHeaders.set("Location", sameHost.toString());
      }
    }
    if (path.startsWith("/api/") || session || resultHeaders.has("set-cookie")) {
      resultHeaders.set("Cache-Control", "private, no-store");
    }
    return new Response(response.body, {status: response.status, headers: resultHeaders});
  },
};
