import { getChatGPTUser } from "../../../chatgpt-auth";
import { currentEmailUser, emailAddress, revokeEmailSession, sendEmailCode, verifyEmailCode } from "../../../../lib/email-auth";
import { Problem, storage } from "../../../../lib/learning";
import { legacyOrigin, sameOrigin } from "../../../../lib/site-origin";

export const dynamic = "force-dynamic";

const reply = (body: object, status = 200, cookie?: string) => Response.json(body, {
  status, headers: { "Cache-Control": "private, no-store", ...(cookie ? { "Set-Cookie": cookie } : {}) },
});

async function loginFields(request: Request) {
  if (!request.headers.get("content-type")?.startsWith("application/json") || !request.body) {
    throw new Problem("请求格式有误。", 415);
  }
  const reader = request.body.getReader();
  const decoder = new TextDecoder();
  let text = "";
  while (true) {
    const item = await reader.read();
    if (item.done) break;
    text += decoder.decode(item.value, { stream: true });
    if (text.length > 1024) { await reader.cancel(); throw new Problem("请求内容过长。", 413); }
  }
  try {
    const data = JSON.parse(text + decoder.decode());
    if (!data || typeof data !== "object" || Array.isArray(data)) throw new Error();
    return data as { email?: unknown; code?: unknown };
  } catch { throw new Problem("无法读取请求内容。"); }
}

async function claimLegacy(request: Request) {
  const origin = legacyOrigin();
  if (!origin || request.headers.get("origin") !== origin) throw new Problem("请从旧版网页发起资料迁移。", 403);
  const account = await currentEmailUser();
  const legacy = await getChatGPTUser();
  if (!account || !legacy) throw new Problem("请完成邮箱登录和旧账号验证。", 401);
  if (emailAddress(legacy.email) !== account.email || legacy.userId.startsWith("workos:")) {
    throw new Problem("旧账号邮箱须与已验证邮箱一致。", 403);
  }
  const { db } = storage();
  await db.batch([
    db.prepare("INSERT INTO ag_account_claims(legacy,owner,created) VALUES(?,?,?) ON CONFLICT(legacy) DO NOTHING")
      .bind(legacy.userId, account.userId, Date.now()),
    ...["ag_books", "ag_threads", "ag_turns", "ag_exams"].map(table =>
      db.prepare(`UPDATE ${table} SET owner=? WHERE owner=? AND EXISTS (SELECT 1 FROM ag_account_claims WHERE legacy=? AND owner=?)`)
        .bind(account.userId, legacy.userId, legacy.userId, account.userId)),
  ]);
  const claim = await db.prepare("SELECT owner FROM ag_account_claims WHERE legacy=?").bind(legacy.userId).first<{ owner:string }>();
  if (claim?.owner !== account.userId) throw new Problem("这个旧账号已经完成资料迁移。", 409);
}

export async function POST(request: Request, context: { params: Promise<{ action: string }> }) {
  try {
    if (!sameOrigin(request)) throw new Problem("请从 AGMath 网页内操作。", 403);
    const { action } = await context.params;
    if (action === "logout") return reply({ ok: true }, 200, await revokeEmailSession());
    if (action === "migrate") { await claimLegacy(request); return reply({ ok: true }); }
    if (action !== "send" && action !== "verify") return reply({ error: "没有找到这项操作。" }, 404);
    const fields = await loginFields(request);
    const email = emailAddress(fields.email);
    if (action === "send") { await sendEmailCode(email); return reply({ ok: true }); }
    const cookie = await verifyEmailCode(email, fields.code);
    return reply({ ok: true }, 200, cookie);
  } catch (error) {
    if (error instanceof Problem) return reply({ error: error.message }, error.status);
    console.error("AGMath account operation failed", error instanceof Error ? error.name : "unknown");
    return reply({ error: "账号服务暂时不可用，请稍后重试。" }, 503);
  }
}
