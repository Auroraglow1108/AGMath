"use client";

import { useState } from "react";

export default function ApplyMigration({ next }: { next:string }) {
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const [notice, setNotice] = useState("");
  async function apply() {
    setBusy(true);
    try {
      const response = await fetch("/api/account/migrate", { method:"POST" });
      const data = await response.json().catch(() => null) as {error?:string} | null;
      if (!response.ok) throw new Error(data?.error ?? "迁移未完成，请重试。");
      setDone(true); setNotice("旧资料已归入邮箱账号。");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "迁移未完成，请重试。");
    } finally { setBusy(false); }
  }
  return <div className="account-form">
    {notice && <p role="status" className="notice">{notice}</p>}
    {done ? <a className="main-button" href={next}>返回 AGMath</a> : <button className="main-button" disabled={busy} onClick={() => void apply()}>{busy ? "正在迁移…" : "确认迁移"}</button>}
  </div>;
}
