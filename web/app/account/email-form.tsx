"use client";

import { ArrowRight, Mail } from "lucide-react";
import { type FormEvent, useState } from "react";

export default function EmailForm({ next }: {next: "/" | "/account/migrate"}) {
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  async function send(action: "send" | "verify") {
    if (busy) return;
    setBusy(true);
    setMessage("");
    try {
      const result = await fetch(`/api/account/${action}`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(action === "send" ? { email } : { email, code }),
      });
      if (!result.ok) {
        const detail = await result.json().catch(() => null) as {error?: string} | null;
        throw new Error(detail?.error || "操作未完成，请稍后再试。");
      }
      if (action === "verify") location.assign(next);
      else { setSent(true); setMessage("验证码已发送。请检查收件箱或垃圾邮件。"); }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "操作未完成，请稍后再试。");
    } finally { setBusy(false); }
  }

  function submit(event: FormEvent) { event.preventDefault(); void send(sent ? "verify" : "send"); }
  return <form className="account-form" onSubmit={submit}>
    <label className="field"><span>邮箱</span><input name="email" type="email" autoComplete="email" maxLength={254}
      required disabled={sent || busy} value={email} onChange={event => setEmail(event.target.value)} /></label>
    {sent && <label className="field"><span>六位验证码</span><input className="account-code" name="code" type="text" maxLength={6}
      inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" required value={code}
      onChange={event => setCode(event.target.value.replace(/[^0-9]/g, ""))} autoFocus /></label>}
    {message && <p role="status" className="notice">{message}</p>}
    <button className="main-button" disabled={busy}>{busy ? "请稍候…" : sent ? "验证并登录" : "发送验证码"}{sent ? <ArrowRight size={17}/> : <Mail size={17}/>}</button>
    {sent && <div className="button-pack"><button type="button" className="back" disabled={busy} onClick={() => {setSent(false);setCode("");setMessage("");}}>更换邮箱</button><button type="button" className="back" disabled={busy} onClick={() => void send("send")}>重新发送</button></div>}
  </form>;
}
