import { ArrowRight, BookOpen, BookOpenCheck, CheckCircle2, LayoutGrid, MessageSquareText } from "lucide-react";
import { currentEmailUser } from "../lib/email-auth";
import { legacyOrigin } from "../lib/site-origin";
import Workspace from "./workspace";

export const dynamic = "force-dynamic";

export default async function Page() {
  const user = await currentEmailUser();
  const oldOrigin = legacyOrigin();
  if (user) return <Workspace name={user.email.split("@")[0]} migrate={oldOrigin ? `${oldOrigin}/account/migrate` : undefined} />;
  return <div className="entrance">
    <header className="landing-header"><div className="wordmark"><BookOpenCheck size={21}/> AGMath</div><a href="/account" className="quiet-button">登录 <ArrowRight size={16}/></a></header>
    <main className="landing-main">
      <div className="intro">
        <h1>数学学习<br/><span>工作台</span></h1>
        <p>在同一个页面读教材、问 AI、做自检。登录后，在电脑和平板上接着学。</p>
        <a className="main-button" href="/account">用邮箱登录或注册 <ArrowRight size={18}/></a>
      </div>
      <div className="paper-art" aria-hidden="true">
        <div className="art-grid"></div><div className="art-book"><div className="art-kicker">AGMath</div><div className="art-title">数学<br/>分析</div><div className="art-line"></div><svg viewBox="0 0 250 120" fill="none"><path d="M14 100h222M29 112V9" stroke="currentColor" opacity=".4"/><path d="M20 95c32 0 47-5 66-32 15-21 32-29 57-24 24 5 54 30 91 6" stroke="currentColor" strokeWidth="3" strokeLinecap="round"/><circle cx="109" cy="46" r="5" fill="currentColor"/></svg></div>
      </div>
    </main>
    <section className="intro-features" aria-label="功能">
      <div><LayoutGrid/><span>私有书架</span><p>导入 PDF，保存阅读位置。</p></div>
      <div><MessageSquareText/><span>原页问答</span><p>对照教材提问，整理多段对话。</p></div>
      <div><CheckCircle2/><span>自检考试</span><p>按范围出题，交卷后查看解析。</p></div>
    </section>
    <footer className="landing-footer"><BookOpen size={17}/> AGMath</footer>
  </div>;
}
