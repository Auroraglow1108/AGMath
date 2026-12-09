"use client";

import { ArrowDownToLine, ArrowLeft, ArrowRight, BookOpen, BookOpenCheck, CheckCircle2, ChevronLeft, ChevronRight, ClipboardList, Clock3, FileText, LibraryBig, Link2, LogOut, Maximize, MessageSquareText, Plus, Send, Settings2, Trash2 } from "lucide-react";
import { type FormEvent, type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import katex from "katex";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url";

type Book = { id: string; title: string; page: number; bytes: number };
type Thread = { id: string; title: string };
type Turn = { id: string; question: string; answer: string; page: number };
type Row = { id: string; title: string; deadline: number | null; done: number; created: number };
type Item = { id: number; type: string; prompt: string; options: string[]; key?: string; solution?: string };
type Paper = { id: string; title: string; deadline: number | null; items: Item[]; answers: Record<number,string>; outcome: null | { correct: number; total: number; verdicts: {id:number;correct:boolean}[] } };
type AI = { provider: string; model: string; key: string };
type Tab = "shelf" | "reader" | "exam" | "history";
const api = "/api/learning";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(api + path, { ...init, cache: "no-store" });
  if (!response.ok) {
    const problem = await response.json().catch(() => null) as { error?: string } | null;
    throw new Error(problem?.error ?? `操作失败（HTTP ${response.status}）。`);
  }
  return response.json() as Promise<T>;
}

function post(data: object, ai?: AI): RequestInit {
  return { method: "POST", headers: { "Content-Type": "application/json", ...(ai && {
    "x-agmath-model": ai.model.trim(), "x-agmath-provider": ai.provider, "x-agmath-key": ai.key.trim(),
  }) }, body: JSON.stringify(data) };
}

function MathText({ value }: { value: string }) {
  const pieces = value.split(/(\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|\$\$[\s\S]*?\$\$|\$[^\n$]+\$)/g);
  return <div className="math-text">{pieces.map((piece, i) => {
    if (i % 2 === 0) return <span key={i}>{piece}</span>;
    const display = piece.startsWith("\\[") || piece.startsWith("$$");
    const length = piece.startsWith("$") && !display ? 1 : 2;
    const body = katex.renderToString(piece.slice(length, -length), { displayMode: display, throwOnError: false, trust: false, strict: "ignore" });
    return <span key={i} dangerouslySetInnerHTML={{ __html: body }} />;
  })}</div>;
}

function Reader({ book, page, onPage, onEvidence }: { book: Book; page: number; onPage: (n: number) => void; onEvidence: (s: string) => void }) {
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null);
  const [error, setError] = useState("");
  const [jump, setJump] = useState(String(page));
  const canvas = useRef<HTMLCanvasElement>(null);
  const paper = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(600);
  useEffect(() => {
    let closed = false;
    let destroy: (() => void) | undefined;
    import("pdfjs-dist").then(pdf => {
      if (closed) return;
      pdf.GlobalWorkerOptions.workerSrc = workerUrl;
      const task = pdf.getDocument({ url: `${api}/books/${book.id}/pdf`, isEvalSupported: false, enableXfa: false });
      destroy = () => { void task.destroy().catch(() => {}); };
      return task.promise.then(value => { if (!closed) setDoc(value); });
    }).catch(() => { if (!closed) setError("无法打开 PDF，请检查文件是否加密或损坏。"); });
    return () => { closed = true; destroy?.(); };
  }, [book.id]);
  useEffect(() => {
    const observe = new ResizeObserver(([element]) => setWidth(Math.max(220, Math.min(1000, element.contentRect.width - 12))));
    if (paper.current) observe.observe(paper.current);
    return () => observe.disconnect();
  }, []);
  useEffect(() => { setJump(String(page)); }, [page]);
  useEffect(() => {
    if (!doc) return;
    let cancelled = false;
    let stop: (() => void) | undefined;
    onEvidence("");
    doc.getPage(Math.min(page, doc.numPages)).then(async result => {
      if (cancelled || !canvas.current) return;
      const scale = width / result.getViewport({ scale: 1 }).width;
      const viewport = result.getViewport({ scale: scale * Math.min(devicePixelRatio, 2) });
      canvas.current.width = viewport.width;
      canvas.current.height = viewport.height;
      canvas.current.style.width = `${width}px`;
      const canvasContext = canvas.current.getContext("2d");
      if (!canvasContext) throw new Error("Canvas unavailable");
      const rendering = result.render({ canvas: canvas.current, canvasContext, viewport });
      stop = () => rendering.cancel();
      const extracted = await result.getTextContent();
      if (!cancelled) onEvidence(extracted.items.map(item => "str" in item ? item.str : "").join(" ").trim());
      await rendering.promise;
    }).catch(() => { if (!cancelled) setError("无法渲染当前页。可打开原 PDF 查看。"); });
    return () => { cancelled = true; stop?.(); };
  }, [doc, page, width, onEvidence]);
  const change = (n: number) => { if (doc && Number.isFinite(n)) onPage(Math.max(1, Math.min(doc.numPages, n))); };
  return <section className="reader panel">
    <div className="reader-controls">
      <button className="icon-button" onClick={() => change(page-1)} disabled={page <= 1 || !doc} aria-label="上一页"><ChevronLeft size={18}/></button>
      <form onSubmit={event => { event.preventDefault(); change(Number(jump)); }}><input aria-label="PDF 页码" inputMode="numeric" value={jump} onChange={e=>setJump(e.target.value)}/><span>/ {doc?.numPages ?? "—"}</span></form>
      <button className="icon-button" onClick={() => change(page+1)} disabled={!doc || page >= doc.numPages} aria-label="下一页"><ChevronRight size={18}/></button>
      <a className="icon-button push" href={`${api}/books/${book.id}/pdf#page=${page}`} target="_blank" rel="noopener noreferrer" title="打开原 PDF" aria-label="打开原 PDF"><ArrowDownToLine size={18}/></a>
    </div>
    <div className="reader-page" ref={paper}>{error ? <p role="alert">{error}</p> : !doc && <p>正在打开教材…</p>}<canvas ref={canvas} aria-label={`教材第 ${page} 页`} hidden={!doc || Boolean(error)}/></div>
  </section>;
}

export default function Workspace({ name, migrate }: { name: string; migrate?: string }) {
  const [tab,setTab] = useState<Tab>("shelf");
  const [books,setBooks] = useState<Book[]>([]);
  const [history,setHistory] = useState<Row[]>([]);
  const [loaded,setLoaded] = useState(false);
  const [book,setBook] = useState<Book | null>(null);
  const [page,setPage] = useState(1);
  const [evidence,setEvidence] = useState("");
  const [threads,setThreads] = useState<Thread[]>([]);
  const [thread,setThread] = useState("");
  const [turns,setTurns] = useState<Turn[]>([]);
  const [question,setQuestion] = useState("");
  const [paper,setPaper] = useState<Paper | null>(null);
  const [settings,setSettings] = useState(false);
  const [ai,setAI] = useState<AI>({ provider:"deepseek",model:"",key:"" });
  const [busy,setBusy] = useState("");
  const [notice,setNotice] = useState("");
  const [mobileChat,setMobileChat] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const chat = useRef<HTMLDivElement>(null);
  const refresh = useCallback(async () => {
    const data = await request<{books:Book[];exams:Row[]}>("/workspace");
    setBooks(data.books); setHistory(data.exams); setLoaded(true);
  }, []);
  useEffect(() => { refresh().catch(error => setNotice(error.message)); }, [refresh]);
  useEffect(() => { chat.current?.scrollTo({ top:chat.current.scrollHeight }); }, [turns]);

  async function run(label: string, action: () => Promise<void>) {
    if (busy) return;
    setNotice(""); setBusy(label);
    try { await action(); } catch (error) { setNotice(error instanceof Error ? error.message : "操作未完成。"); }
    finally { setBusy(""); }
  }
  function useAI(action: () => void) {
    if (!ai.model.trim() || !ai.key.trim()) { setSettings(true); setNotice("请先接入 AI 服务。"); }
    else action();
  }
  function open(book: Book) {
    void run("打开教材", async () => {
      const rows = await request<Thread[]>(`/books/${book.id}/threads`);
      const first = rows[0];
      setBook(book); setEvidence(""); setPage(book.page); setThreads(rows); setThread(first?.id ?? "");
      setTurns(first ? await request<Turn[]>(`/threads/${first.id}`) : []); setQuestion(""); setMobileChat(false); setTab("reader");
    });
  }
  const changePage = (next: number) => {
    if (!book || next === page) return;
    setPage(next); setEvidence(""); setBooks(rows => rows.map(row => row.id === book.id ? { ...row,page:next } : row));
    void request(`/books/${book.id}/position`,post({page:next})).catch(error => setNotice(error.message));
  };
  async function newThread() {
    const row = await request<Thread>(`/books/${book!.id}/new-thread`,post({}));
    setThreads(rows => [row,...rows]); setTurns([]); setThread(row.id); return row.id;
  }
  const send = (event: FormEvent) => {
    event.preventDefault();
    if (!question.trim() || !book) return;
    useAI(() => void run("正在思考…", async () => {
      const id = thread || await newThread();
      const row = await request<Turn>(`/threads/${id}/ask`,post({question,page,evidence},ai));
      setTurns(rows => [...rows,row]); setQuestion("");
      setThreads(await request<Thread[]>(`/books/${book.id}/threads`));
    }));
  };
  const choose = (next: Tab) => { if (!busy) { setTab(next); setNotice(""); } };
  let content: ReactNode;
  if (tab === "reader" && book) content = <>
    <div className="page-head"><div><button className="back" onClick={()=>choose("shelf")}><ArrowLeft size={16}/> 书架</button><h1>{book.title}</h1></div><button className="quiet-button mobile-only" onClick={()=>setMobileChat(!mobileChat)}><MessageSquareText size={17}/>{mobileChat ? "返回教材" : "AI 问答"}</button></div>
    <div className={`reading-layout ${mobileChat ? "show-chat" : ""}`}>
      <Reader key={book.id} book={book} page={page} onPage={changePage} onEvidence={setEvidence}/>
      <section className="chat-panel panel">
        <div className="chat-header"><h2><MessageSquareText size={19}/> 教材问答</h2><div className="button-pack">
          <button className="quiet-button" disabled={!!busy} onClick={()=>void run("新建对话",async()=>{await newThread();setQuestion("");})}><Plus size={15}/> 新对话</button>
          <button className="quiet-button" disabled={!thread || !!busy} onClick={()=>{if(confirm("清除当前对话和 AI 上下文？")) void run("清屏",async()=>{await request(`/threads/${thread}/clear`,post({}));setTurns([]);setQuestion("");setThreads(await request<Thread[]>(`/books/${book.id}/threads`));});}}><Trash2 size={15}/> 清屏</button>
        </div></div>
        {threads.length>0 && <label className="field chat-history"><span>对话</span><select value={thread} disabled={!!busy} onChange={event=>{const next=event.target.value;void run("打开对话",async()=>{setTurns(await request<Turn[]>(`/threads/${next}`));setThread(next);setQuestion("");});}}>{threads.map(row=><option key={row.id} value={row.id}>{row.title}</option>)}</select></label>}
        <div className="chat-scroll" ref={chat} aria-live="polite">
          {!turns.length && <div className="chat-empty"><BookOpen size={27}/><strong>从这一页开始</strong><p>提问时会结合 PDF 第 {page} 页的文字。</p></div>}
          {turns.map(row=><div key={row.id} className="exchange"><div className="bubble me"><MathText value={row.question}/></div><div className="bubble answer"><MathText value={row.answer}/><button className="back" onClick={()=>changePage(row.page)}>PDF 第 {row.page} 页 <ArrowRight size={14}/></button></div></div>)}
          {busy === "正在思考…" && <p className="live-task">正在结合教材思考…</p>}
        </div>
        <form className="chat-form" onSubmit={send}><textarea aria-label="提问" placeholder="这一步为什么成立？" value={question} maxLength={2500} onChange={e=>setQuestion(e.target.value)}/><div><span>PDF 第 {page} 页{!evidence ? " · 未提取到文字" : ""}</span><button className="main-button" disabled={!question.trim() || !!busy}>发送 <Send size={16}/></button></div></form>
      </section>
    </div>
  </>;
  else if (tab === "exam") content = <><div className="page-head"><div><h1>自检考试</h1><p>按考点生成一份题卷，完成后查看解析。</p></div>{paper && <button className="quiet-button" disabled={!!busy} onClick={()=>setPaper(null)}>新建试卷 <Plus size={16}/></button>}</div>
    {paper ? <ExamPanel key={paper.id} paper={paper} onChange={value=>{setPaper(value);void refresh().catch(error=>setNotice(error.message));}}/> : <form className="panel exam-form" onSubmit={event=>{
      event.preventDefault(); const data=new FormData(event.currentTarget);
      useAI(()=>void run("正在生成试卷…",async()=>{
        const value=await request<Paper>("/exams",post({ topic:data.get("topic"), additional:data.get("additional"), choice:Number(data.get("choice")),blank:Number(data.get("blank")), minutes:Number(data.get("minutes")),level:Number(data.get("level")),evidence:data.get("bookPage") ? evidence : "" },ai));
        setPaper(value); await refresh();
      }));
    }}><label className="field"><span>考试范围</span><input name="topic" required maxLength={300} placeholder="例如：极限的四则运算和两个重要极限"/></label>
      <div className="form-grid">{[["choice","选择题",0,10,3],["blank","填空题",0,10,2],["level","难度",1,10,4],["minutes","限时（分钟）",0,180,0]].map(([key,label,min,max,value])=><label className="field" key={key}><span>{label}</span><input name={String(key)} type="number" required min={min} max={max} defaultValue={value}/></label>)}</div>
      <label className="field"><span>补充出题要求</span><textarea name="additional" maxLength={500} placeholder="例如：多出需要构造等价无穷小的题"/></label>
      {!!evidence && book && <label className="check-label"><input type="checkbox" name="bookPage"/> 参考《{book.title}》PDF 第 {page} 页</label>}
      <div className="form-actions"><span>共 1–10 题 · 0 分钟为不限时</span><button className="main-button" disabled={!!busy}>{busy || "生成试卷"} <ArrowRight size={17}/></button></div>
    </form>}</>;
  else if(tab === "history") content = <><div className="page-head"><div><h1>试卷记录</h1><p>继续作答，或回看已交卷的解析。</p></div></div><div className="panel history-list">{history.length ? history.map(row=><button key={row.id} disabled={!!busy} onClick={()=>void run("打开试卷",async()=>{setPaper(await request<Paper>(`/exams/${row.id}`));setTab("exam");})}><FileText size={21}/><span><strong>{row.title}</strong><small>{new Date(row.created).toLocaleDateString("zh-CN")}</small></span><span className="history-status">{row.done ? "已交卷" : "待交卷"}</span><ChevronRight size={18}/></button>) : <div className="blank"><ClipboardList size={29}/><strong>还没有试卷</strong><button className="quiet-button" onClick={()=>choose("exam")}>开始自检</button></div>}</div></>;
  else content = <><div className="page-head"><div><h1>我的书架</h1><p>欢迎，{name}。从上次读到的那一页继续。</p></div>
    <button className="main-button" disabled={!!busy} onClick={()=>input.current?.click()}><Plus size={19}/> 导入 PDF</button>
    <input ref={input} hidden type="file" accept="application/pdf,.pdf" onChange={event=>{const file=event.target.files?.[0];event.target.value="";if(!file)return;void run("上传教材",async()=>{if(file.size>32*1024*1024)throw new Error("请选择 32 MB 以内的 PDF。");await request("/books",{method:"POST",headers:{"Content-Type":"application/pdf","x-agmath-filename":encodeURIComponent(file.name)},body:file});await refresh();});}}/>
  </div>
    {books.length ? <div className="books-grid">{books.map((row,i)=><article key={row.id} className="book-card panel"><button disabled={!!busy} onClick={()=>open(row)} className="cover-open"><span className={`book-cover cover-${i%4}`}><BookOpen size={29}/><strong>{row.title}</strong><span>PDF</span></span><strong>{row.title}</strong><small>继续阅读 · 第 {row.page} 页</small></button><button aria-label={`移除 ${row.title}`} title="移除教材" disabled={!!busy} className="icon-button delete-book" onClick={()=>{if(confirm(`移除《${row.title}》和它的对话？`))void run("移除教材",async()=>{await request(`/books/${row.id}`,{method:"DELETE"});await refresh();});}}><Trash2 size={17}/></button></article>)}</div> : <div className="panel empty-shelf"><div><LibraryBig size={40}/><h2>{loaded ? "添上第一本书" : "正在打开书架"}</h2><p>教材和阅读位置保存在你的账号里。</p><button className="quiet-button" disabled={!!busy} onClick={()=>input.current?.click()}>选择 PDF <ArrowRight size={17}/></button></div></div>}
  </>;
  return <div className="app-shell"><aside className="side"><a href="/" className="wordmark"><BookOpenCheck size={22}/> AGMath</a><nav aria-label="功能导航">{([ ["shelf", LibraryBig, "书架"], ["exam", CheckCircle2, "自检考试"], ["history", ClipboardList, "试卷记录"] ] as const).map(([key,Icon,title])=><button key={key} className={(key===tab || (key==="shelf"&&tab==="reader"))?"selected":""} onClick={()=>choose(key)}><Icon size={19}/><span>{title}</span></button>)}</nav><button className="side-setting" onClick={()=>setSettings(true)}><Settings2 size={19}/><span>AI 接入</span></button></aside>
    <div className="main-shell"><header className="app-header"><button className="quiet-button" onClick={()=>void navigator.clipboard.writeText(location.origin).then(()=>setNotice("已复制分享链接。"),()=>setNotice("请从地址栏复制链接。"))}><Link2 size={16}/> 分享链接</button>{migrate && <a className="quiet-button" href={migrate}>迁移旧资料</a>}<button className="quiet-button" disabled={!!busy} onClick={()=>void run("退出登录",async()=>{const res=await fetch("/api/account/logout",{method:"POST"});if(!res.ok)throw new Error("退出未成功，请重试。");location.assign("/");})}><LogOut size={16}/> 退出</button></header>
      <main className={`app-content ${tab}`}>
        {notice && <div role="status" className="notice"><span>{notice}</span><button aria-label="关闭提示" onClick={()=>setNotice("")}>×</button></div>}
        {content}{busy && tab!=="reader" && tab!=="exam" && <p role="status" className="live-task">{busy}…</p>}
      </main></div>
    {settings && <div className="settings-back" onClick={()=>setSettings(false)}><form className="settings panel" onClick={e=>e.stopPropagation()} onSubmit={e=>{e.preventDefault();setSettings(false);setNotice("");}}>
      <h2>AI 接入</h2><p>API 密钥只保留在当前页面。刷新后需要重新填写。</p><label className="field"><span>服务商</span><select value={ai.provider} onChange={e=>setAI({...ai,provider:e.target.value,model:"",key:""})}><option value="deepseek">DeepSeek</option><option value="openai">OpenAI</option></select></label>
      <label className="field"><span>模型名称</span><input required maxLength={80} value={ai.model} onChange={e=>setAI({...ai,model:e.target.value})} placeholder="填写服务商给出的模型名称"/></label>
      <label className="field"><span>API 密钥</span><input required type="password" value={ai.key} autoComplete="off" onChange={e=>setAI({...ai,key:e.target.value})}/></label>
      <div className="button-pack end"><button type="button" className="quiet-button" onClick={()=>setSettings(false)}>关闭</button><button className="main-button">应用</button></div>
    </form></div>}
  </div>;
}

function ExamPanel({paper,onChange}:{paper:Paper;onChange:(paper:Paper)=>void}) {
  const [answers,setAnswers]=useState(paper.answers);
  const [offset,setOffset]=useState(0);
  const [now,setNow]=useState(Date.now());
  const [running,setRunning]=useState(false);
  const [problem,setProblem]=useState("");
  const saving=useRef<ReturnType<typeof setTimeout>|undefined>(undefined);
  const root=useRef<HTMLElement>(null);
  const current=paper.items[offset];
  const timeleft=paper.deadline ? Math.max(0,Math.ceil((paper.deadline-now)/1000)) : null;
  const locked=timeleft===0 || running || !!paper.outcome;
  useEffect(()=>{const timer=setInterval(()=>setNow(Date.now()),1000);return ()=>{clearInterval(timer);clearTimeout(saving.current);};},[]);
  function save(value:string) {
    const next={...answers,[current.id]:value};setAnswers(next);clearTimeout(saving.current);
    setProblem("");
    saving.current=setTimeout(()=>{
      void request(`/exams/${paper.id}/save`,post({answers:next})).catch(error=>setProblem(error.message));
    },180);
  }
  function submit() {
    if (running || !confirm("确定交卷并查看答案？")) return;
    clearTimeout(saving.current);setRunning(true);setProblem("");
    void request<Paper>(`/exams/${paper.id}/submit`,post({answers})).then(value=>{setAnswers(value.answers);onChange(value);},error=>setProblem(error.message)).finally(()=>setRunning(false));
  }
  const timer = timeleft===null ? "不限时" : `${Math.floor(timeleft/60)}:${String(timeleft%60).padStart(2,"0")}`;
  return <section className="panel paper" ref={root}><div className="paper-head"><h2>{paper.title}</h2><span><Clock3 size={16}/>{timer}</span><button className="icon-button" aria-label="切换全屏" title="切换全屏" onClick={()=>void (document.fullscreenElement ? document.exitFullscreen() : root.current?.requestFullscreen())?.catch(()=>setProblem("此浏览器暂不支持全屏。"))}><Maximize size={18}/></button></div>
    {problem && <p role="status" className="notice">{problem}</p>}
    {paper.outcome ? <><div className="result"><strong>{paper.outcome.correct} / {paper.outcome.total}</strong><span>答对题数</span><button className="quiet-button" onClick={()=>window.print()}>打印 / 保存 PDF <ArrowDownToLine size={16}/></button></div>{paper.items.map(item=><article className="review-question" key={item.id}><strong>{item.id}. {paper.outcome?.verdicts.find(v=>v.id===item.id)?.correct ? "正确" : "需复习"}</strong><MathText value={item.prompt}/>{item.options.map((option,i)=><MathText value={`${"ABCD"[i]}. ${option}`} key={i}/>)}<p>你的答案</p><MathText value={answers[item.id] || "未作答"}/><p>参考答案</p><MathText value={item.key || ""}/><p>解析</p><MathText value={item.solution || ""}/></article>)}</> : <>
      <div className="question-pager" aria-label="题号">{paper.items.map((item,index)=><button key={item.id} className={index===offset?"selected":""} onClick={()=>setOffset(index)} aria-label={`第 ${item.id} 题`}>{item.id}{answers[item.id] && <i/>}</button>)}</div>
      <article className="exam-question"><p>第 {current.id} 题 · {current.type==="choice"?"选择题":"填空题"}</p><MathText value={current.prompt}/>
      {current.type==="choice" ? <div className="options">{current.options.map((option,i)=><button disabled={locked} key={i} className={answers[current.id]==="ABCD"[i]?"chosen":""} onClick={()=>save("ABCD"[i])}><b>{"ABCD"[i]}</b><MathText value={option}/></button>)}</div> : <label className="field"><span>你的答案</span><input disabled={locked} maxLength={500} value={answers[current.id] ?? ""} onChange={e=>save(e.target.value)}/></label>}
      </article><div className="paper-footer"><button className="quiet-button" disabled={offset===0} onClick={()=>setOffset(offset-1)}><ChevronLeft size={17}/> 上一题</button><button className="quiet-button" disabled={offset===paper.items.length-1} onClick={()=>setOffset(offset+1)}>下一题 <ChevronRight size={17}/></button><button className="main-button push" disabled={running} onClick={submit}>{running?"正在交卷…":"交卷"} <CheckCircle2 size={17}/></button></div>
    </>}
  </section>;
}
