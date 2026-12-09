import { env } from "cloudflare:workers";
import { cookies } from "next/headers";
import { Problem, storage } from "./learning";

export const sessionCookie = "__Host-agmath_session";
const sessionSeconds = 7 * 24 * 60 * 60;
const cookieAttributes = "Path=/; Secure; HttpOnly; SameSite=Lax";
type EmailUser = { userId: string; email: string };

export const emailLoginReady = () => Boolean(env.WORKOS_API_KEY && env.WORKOS_CLIENT_ID);

export function emailAddress(value: unknown) {
  const normalized = typeof value === "string" ? value.trim().toLowerCase() : "";
  if (normalized.length > 254 || !/^[a-z0-9!#$%&'*+/=?^_`{|}~.-]+@[a-z0-9-]+(?:\.[a-z0-9-]+)+$/i.test(normalized)) {
    throw new Problem("请输入有效的邮箱地址。");
  }
  return normalized;
}

async function digest(value: string) {
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(value));
  return Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, "0")).join("");
}

export async function currentEmailUser(): Promise<EmailUser | null> {
  const token = (await cookies()).get(sessionCookie)?.value;
  if (!token || !/^[a-f0-9]{64}$/.test(token)) return null;
  const { db } = storage();
  return db.prepare("SELECT owner AS userId,email FROM ag_email_sessions WHERE digest=? AND expires>?")
    .bind(await digest(token), Date.now()).first<EmailUser>();
}

async function consumeLimit(action: "send" | "verify", email: string) {
  const { db } = storage();
  const now = Date.now();
  const emailPeriod = action === "send" ? 60_000 : 300_000;
  const counts = action === "send" ? [1, 120] : [8, 300];
  const bucketNames = [`${action}:email:${await digest(email)}`, `${action}:site`];
  const periods = [emailPeriod, 60_000];
  const results = await db.batch([
    db.prepare("DELETE FROM ag_auth_limits WHERE bucket IN (SELECT bucket FROM ag_auth_limits WHERE expires<=? LIMIT 60)").bind(now),
    ...bucketNames.map((bucket, i) => {
      const interval = Math.floor(now / periods[i]);
      return db.prepare("INSERT INTO ag_auth_limits(bucket,count,expires) VALUES(?,1,?) ON CONFLICT(bucket) DO UPDATE SET count=count+1 WHERE count<?")
        .bind(`${bucket}:${interval}`, (interval + 1) * periods[i], counts[i]);
    }),
  ]);
  if (results.slice(1).some(result => !result.meta.changes)) {
    throw new Problem(action === "send" ? "请稍等一分钟再发送验证码。" : "尝试次数已达上限，请几分钟后重试。", 429);
  }
}

async function workos(action: "magic_auth" | "authenticate", data: object) {
  if (!emailLoginReady()) throw new Problem("邮箱登录暂未配置。", 503);
  const timeout = new AbortController();
  const timer = setTimeout(() => timeout.abort(), 12000);
  let response: Response;
  try {
    response = await fetch(`https://api.workos.com/user_management/${action}`, {
      method: "POST", redirect: "manual", signal: timeout.signal,
      headers: { "Content-Type": "application/json", ...(action === "magic_auth" ? { Authorization: `Bearer ${env.WORKOS_API_KEY}` } : {}) },
      body: JSON.stringify(data),
    });
  } catch {
    throw new Problem("邮箱登录服务暂时无法连接，请稍后重试。", 502);
  } finally { clearTimeout(timer); }
  if (response.ok) return response;
  if (response.status === 429) throw new Problem("操作过于频繁，请稍后重试。", 429);
  if (action === "authenticate" && [400, 401, 422].includes(response.status)) {
    throw new Problem("验证码不正确或已过期，请重试。", 400);
  }
  throw new Problem("邮箱登录服务暂时无法完成请求，请稍后重试。", 502);
}

export async function sendEmailCode(email: string) {
  if (!emailLoginReady()) throw new Problem("邮箱登录暂未配置。", 503);
  await consumeLimit("send", email);
  const response = await workos("magic_auth", { email });
  // The provider also returns the code to the server. Never forward that response.
  await response.body?.cancel();
}

export async function verifyEmailCode(email: string, code: unknown) {
  if (!emailLoginReady()) throw new Problem("邮箱登录暂未配置。", 503);
  if (typeof code !== "string" || !/^\d{6}$/.test(code)) throw new Problem("请输入邮件里的六位验证码。");
  await consumeLimit("verify", email);
  const response = await workos("authenticate", {
    client_id: env.WORKOS_CLIENT_ID,
    client_secret: env.WORKOS_API_KEY,
    grant_type: "urn:workos:oauth:grant-type:magic-auth:code",
    email, code,
  });
  const identity = await response.json() as { user?: { id?: string; email?: string; email_verified?: boolean } };
  const user = identity.user;
  if (!user?.id || !/^user_[a-zA-Z0-9]{10,64}$/.test(user.id) || !user.email_verified || emailAddress(user.email) !== email) {
    throw new Problem("服务未确认此邮箱的所有权，请重新登录。", 502);
  }
  const { db } = storage();
  const now = Date.now();
  const token = Array.from(crypto.getRandomValues(new Uint8Array(32)), byte => byte.toString(16).padStart(2, "0")).join("");
  await db.batch([
    db.prepare("DELETE FROM ag_email_sessions WHERE digest IN (SELECT digest FROM ag_email_sessions WHERE expires<=? LIMIT 60)").bind(now),
    db.prepare("INSERT INTO ag_email_sessions(digest,owner,email,expires) VALUES (?,?,?,?)")
      .bind(await digest(token), `workos:${user.id}`, email, now + sessionSeconds * 1000),
  ]);
  return `${sessionCookie}=${token}; ${cookieAttributes}; Max-Age=${sessionSeconds}`;
}

export async function revokeEmailSession() {
  const token = (await cookies()).get(sessionCookie)?.value;
  if (token && /^[a-f0-9]{64}$/.test(token)) {
    const { db } = storage();
    await db.prepare("DELETE FROM ag_email_sessions WHERE digest=?").bind(await digest(token)).run();
  }
  return `${sessionCookie}=; ${cookieAttributes}; Max-Age=0`;
}
