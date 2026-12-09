import { BookOpenCheck } from "lucide-react";
import { chatGPTSignInPath, getChatGPTUser } from "../../chatgpt-auth";
import { currentEmailUser, emailAddress } from "../../../lib/email-auth";
import { legacyOrigin, publicOrigin } from "../../../lib/site-origin";
import ApplyMigration from "./submit";

export const dynamic = "force-dynamic";

export default async function MigratePage() {
  const enabled = legacyOrigin();
  const account = enabled ? await currentEmailUser() : null;
  const legacy = account ? await getChatGPTUser() : null;
  const matches = legacy && account ? emailAddress(legacy.email) === account.email : false;
  return <main className="account-shell">
    <a className="wordmark" href={publicOrigin() ?? "/"}><BookOpenCheck size={22}/> AGMath</a>
    <section className="panel account-card">
      <h1>迁移旧资料</h1>
      {!enabled && <p>当前未开放旧账号迁移。</p>}
      {enabled && <p>验证两个账号后，可把旧书架、阅读进度、对话和试卷归入新账号。</p>}
      {enabled && !account && <a className="main-button" href="/account?after=migrate">先用邮箱登录</a>}
      {account && !legacy && <a className="main-button" href={chatGPTSignInPath("/account/migrate")} target="_top">验证旧版账号</a>}
      {account && legacy && !matches && <p className="notice" role="status">两个账号的邮箱不一致。请用旧账号绑定的邮箱登录。</p>}
      {matches && <ApplyMigration next={publicOrigin() ?? "/"}/>}
    </section>
  </main>;
}
