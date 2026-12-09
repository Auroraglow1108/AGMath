import React from "react";
import { createRoot } from "react-dom/client";
import Workspace from "./workspace";
import { connect, sitePath, type TianaRuntime } from "./platform";
import "katex/dist/katex.min.css";
import "./style.css";

type Session = { user?: { display_name?: string; username?: string } };

export async function mount(element: HTMLElement, context: TianaRuntime) {
  document.title = "AGMath · 数学学习工作台";
  const style = document.createElement("link");
  style.rel = "stylesheet";
  style.href = new URL(/* @vite-ignore */ "app.css", import.meta.url).href;
  document.head.append(style);
  const icon = document.createElement("link");
  icon.rel = "icon";
  icon.href = new URL(/* @vite-ignore */ "icon.png", import.meta.url).href;
  document.head.append(icon);
  const root = createRoot(element);
  root.render(<main className="app-content"><p role="status">正在打开学习空间…</p></main>);
  try {
    connect(context ?? (window as Window & { tiana?: TianaRuntime }).tiana!);
    const response = await fetch(sitePath("session"), { credentials: "same-origin", cache: "no-store" });
    if (!response.ok) throw new Error("无法读取 Tiana 登录状态，请重新登录。");
    const { user } = await response.json() as Session;
    root.render(<Workspace name={user?.display_name || user?.username || "同学"} />);
  } catch (error) {
    const message = error instanceof Error ? error.message : "暂时无法打开学习空间。";
    root.render(<main className="app-content"><div className="notice" role="alert">{message}<button className="quiet-button" onClick={() => location.reload()}>刷新</button></div></main>);
  }
  return () => { root.unmount(); style.remove(); icon.remove(); };
}
