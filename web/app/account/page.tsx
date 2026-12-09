import { ArrowLeft, BookOpenCheck } from "lucide-react";
import { redirect } from "next/navigation";
import { currentEmailUser, emailLoginReady } from "../../lib/email-auth";
import EmailForm from "./email-form";

export const dynamic = "force-dynamic";

export default async function Account({ searchParams }: { searchParams: Promise<{ after?: string }> }) {
  const next = (await searchParams).after === "migrate" ? "/account/migrate" : "/";
  if (await currentEmailUser()) redirect(next);
  return <main className="account-shell">
    <a className="wordmark" href="/"><BookOpenCheck size={22}/> AGMath</a>
    <section className="panel account-card">
      <a className="back" href="/"><ArrowLeft size={16}/> 返回首页</a>
      <h1>用邮箱登录</h1>
      <p>验证邮箱后可在不同设备上继续学习。首次登录会自动创建账号。</p>
      {emailLoginReady() ? <EmailForm next={next}/> : <p className="notice" role="status">邮箱验证码暂未开放。</p>}
    </section>
  </main>;
}
