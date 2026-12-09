import { env } from "cloudflare:workers";

function httpsOrigin(value?: string) {
  if (!value) return null;
  try {
    const url = new URL(value);
    if (url.protocol === "https:" && url.origin === value) return url.origin;
  } catch { return null; }
  return null;
}

export const publicOrigin = () => httpsOrigin(env.AGMATH_PUBLIC_ORIGIN);
export const legacyOrigin = () => httpsOrigin(env.AGMATH_LEGACY_ORIGIN);

export function sameOrigin(request: Request) {
  const origin = request.headers.get("origin");
  return Boolean(origin && (origin === new URL(request.url).origin || origin === publicOrigin()));
}
