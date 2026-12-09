import { ArrowDownToLine, ArrowLeft, ArrowRight, BookOpen, CheckCircle2, ChevronLeft, ChevronRight, ClipboardList, Clock3, FileText, LibraryBig, Link2, LogOut, Maximize, MessageSquareText, Plus, Send, Sparkles, Trash2, X } from "lucide-react";
import { type FormEvent, type ReactNode, useCallback, useEffect, useRef, useState } from "react";
import type { PDFDocumentProxy } from "pdfjs-dist";
import katex from "katex";
import workerUrl from "pdfjs-dist/build/pdf.worker.min.mjs?url&no-inline";
import { apiError, apiFetch, sitePath } from "./platform";
import { pdfPartSize, readPDF, readPDFRange, uploadPDF } from "./pdf-transfer";
import Shelf, { type Book } from "./shelf";

const pdfAssetRoot = new URL(/* @vite-ignore */ "pdf/", import.meta.url);
const pdfAssets = (name: string) => new URL(name + "/", pdfAssetRoot).href;
const brandIcon = new URL(/* @vite-ignore */ "icon.png", import.meta.url).href;

type Thread = { id: string; title: string };
type Turn = { id: string; question: string; answer: string; page: number };
type Row = { id: string; title: string; deadline: number | null; done: number; created: number };
type Item = { id: number; type: string; prompt: string; options: string[]; key?: string; solution?: string };
type Paper = { id: string; title: string; deadline: number | null; items: Item[]; answers: Record<number,string>; outcome: null | { correct: number; total: number; verdicts: {id:number;correct:boolean}[] } };
type AI = { provider: string; model: string; key: string };
type Tab = "shelf" | "reader" | "exam" | "history";
const navigation = [["shelf", LibraryBig, "书架"], ["exam", CheckCircle2, "自检考试"], ["history", ClipboardList, "试卷记录"]] as const;
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(path, { ...init, cache: "no-store" });
  if (!response.ok) throw await apiError(response);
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
  const [original, setOriginal] = useState("");
  const [error, setError] = useState("");
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState("");
  const [jump, setJump] = useState(String(page));
  const canvas = useRef<HTMLCanvasElement>(null);
  const paper = useRef<HTMLDivElement>(null);
  const readerLife = useRef<AbortController>(null);
  const [width, setWidth] = useState(600);
  useEffect(() => {
    let closed = false;
    let objectURL: string | undefined;
    let destroy: (() => void) | undefined;
    const abort = new AbortController();
    readerLife.current = abort;
    const segmented = book.bytes > pdfPartSize;
    const firstBytes = segmented ? readPDFRange(book.id, book.bytes, 0, pdfPartSize, abort.signal) : readPDF(book.id, book.bytes, abort.signal);
    Promise.all([import("pdfjs-dist"), firstBytes]).then(async ([pdf, data]) => {
      if (closed) return;
      pdf.GlobalWorkerOptions.workerSrc = workerUrl;
      let range;
      if (segmented) {
        range = new pdf.PDFDataRangeTransport(book.bytes, data instanceof Uint8Array ? data : new Uint8Array(data));
        const transport = range;
        transport.requestDataRange = (begin, end) => {
          void readPDFRange(book.id, book.bytes, begin, end, abort.signal).then(buffer => {
            if (!closed && !abort.signal.aborted) transport.onDataRange(begin, buffer);
          }).catch(() => {
            if (!closed && !abort.signal.aborted) {
              setError("教材分段加载失败，请返回书架后重试。");
              destroy?.();
            }
          });
        };
        transport.abort = () => abort.abort();
      } else {
        objectURL = URL.createObjectURL(new Blob([data], { type: "application/pdf" }));
        setOriginal(objectURL);
      }
      const task = pdf.getDocument({
        ...(range ? { range, rangeChunkSize: pdfPartSize, disableAutoFetch: true, disableStream: true } : { data }),
        isEvalSupported: false, enableXfa: false,
        cMapUrl: pdfAssets("cmaps"), cMapPacked: true,
        standardFontDataUrl: pdfAssets("standard_fonts"), wasmUrl: pdfAssets("wasm"),
      });
      destroy = () => { void task.destroy().catch(() => {}); };
      return task.promise.then(value => { if (!closed) setDoc(value); });
    }).catch(error => {
      if (!closed && !abort.signal.aborted) setError(error instanceof Error && error.name === "Error" ? error.message : "无法打开 PDF，请检查文件是否加密或损坏。");
    });
    return () => { closed = true; abort.abort(); destroy?.(); if (objectURL) URL.revokeObjectURL(objectURL); };
  }, [book.id, book.bytes]);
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
  async function downloadOriginal() {
    const signal = readerLife.current?.signal;
    if (!signal || downloading) return;
    setDownloading(true);
    setDownloadError("");
    try {
      const data = await readPDF(book.id, book.bytes, signal);
      const url = URL.createObjectURL(new Blob([data], { type: "application/pdf" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = `${book.title}.pdf`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch {
      if (!signal.aborted) setDownloadError("原 PDF 下载未完成，请重试。");
    } finally {
      if (!signal.aborted) setDownloading(false);
    }
  }
  return <section className="reader panel">
    <div className="reader-controls">
      <button className="icon-button" onClick={() => change(page-1)} disabled={page <= 1 || !doc} aria-label="上一页"><ChevronLeft size={18}/></button>
      <form onSubmit={event => { event.preventDefault(); change(Number(jump)); }}><input aria-label="PDF 页码" inputMode="numeric" value={jump} onChange={e=>setJump(e.target.value)}/><span>/ {doc?.numPages ?? "—"}</span></form>
      <button className="icon-button" onClick={() => change(page+1)} disabled={!doc || page >= doc.numPages} aria-label="下一页"><ChevronRight size={18}/></button>
      {original && <a className="icon-button push" href={`${original}#page=${page}`} download={`${book.title}.pdf`} title="下载原 PDF" aria-label="下载原 PDF"><ArrowDownToLine size={18}/></a>}
      {doc && !original && <button className="icon-button push" disabled={downloading} aria-label="下载原 PDF" title="下载原 PDF" onClick={()=>void downloadOriginal()}>{downloading ? <span className="spinner" aria-label="正在下载"/> : <ArrowDownToLine size={18}/>}</button>}
    </div>
    {downloadError && <p className="notice" role="alert">{downloadError}</p>}
    <div className="reader-page" ref={paper}>{error ? <p role="alert">{error}</p> : !doc && <p>正在打开教材…</p>}<canvas ref={canvas} aria-label={`教材第 ${page} 页`} hidden={!doc || Boolean(error)}/></div>
  </section>;
}

export default function Workspace({ name }: { name: string }) {
  const [tab,setTab] = useState<Tab>("shelf");
  const [books,setBooks] = useState<Book[]>([]);
  const [history,setHistory] = useState<Row[]>([]);
  const [loaded,setLoaded] = useState(false);
  const [loadError,setLoadError] = useState("");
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
  const chat = useRef<HTMLDivElement>(null);
  const settingsDialog = useRef<HTMLDialogElement>(null);
  const refresh = useCallback(async () => {
    const data = await request<{books:Book[];exams:Row[]}>("/workspace");
    setBooks(data.books); setHistory(data.exams); setLoaded(true); setLoadError("");
  }, []);
  const loadShelf = useCallback(() => { setLoadError(""); void refresh().catch(error => setLoadError(error.message)); }, [refresh]);
  useEffect(loadShelf, [loadShelf]);
  useEffect(() => { chat.current?.scrollTo({ top:chat.current.scrollHeight }); }, [turns]);
  useEffect(() => { if (settings) settingsDialog.current?.showModal(); }, [settings]);

  async function run(label: string, action: () => Promise<void>) {
    if (busy) return;
    setNotice(""); setBusy(label);
    try { await action(); } catch (error) { setNotice(error instanceof Error ? error.message : "操作未完成。"); }
    finally { setBusy(""); }
  }
  function useAI(action: () => void) {
    if (!ai.model.trim() || !ai.key.trim()) { setSettings(true); }
    else action();
  }
  async function uploadBook(file: File, progress: (bytes: number) => void) {
    setNotice("");
    setBusy("上传教材");
    try {
      await uploadPDF(file, progress);
      await refresh().catch(() => setNotice("教材已上传，暂时无法刷新书架。"));
    } finally {
      setBusy("");
    }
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
  async function copyShare() {
    try {
      await navigator.clipboard.writeText(sitePath("share"));
      setNotice("已复制申请使用链接。");
    } catch {
      setNotice("无法复制链接，请使用 Tiana 的分享入口。");
    }
  }
  let content: ReactNode;
  if (tab === "reader" && book) content = <>
    <div className="page-head reading-head"><div><button className="back" onClick={()=>choose("shelf")}><ArrowLeft size={16}/> 返回书架</button><h1>{book.title}</h1></div><button className="quiet-button mobile-only" onClick={()=>setMobileChat(!mobileChat)}><MessageSquareText size={17}/>{mobileChat ? "返回教材" : "AI 问答"}</button></div>
    <div className={`reading-layout ${mobileChat ? "show-chat" : ""}`}>
      <Reader key={book.id} book={book} page={page} onPage={changePage} onEvidence={setEvidence}/>
      <section className="chat-panel panel">
        <div className="chat-header"><h2><Sparkles size={17}/> 教材问答</h2><div className="button-pack">
          <button className="quiet-button" disabled={!!busy} onClick={()=>void run("新建对话",async()=>{await newThread();setQuestion("");})}><Plus size={15}/> 新对话</button>
          <button className="quiet-button" disabled={!thread || !!busy} onClick={()=>{if(confirm("清除当前对话和 AI 上下文？")) void run("清屏",async()=>{await request(`/threads/${thread}/clear`,post({}));setTurns([]);setQuestion("");setThreads(await request<Thread[]>(`/books/${book.id}/threads`));});}}><Trash2 size={15}/> 清屏</button>
        </div></div>
        {threads.length>0 && <label className="field chat-history"><span>对话</span><select value={thread} disabled={!!busy} onChange={event=>{const next=event.target.value;void run("打开对话",async()=>{setTurns(await request<Turn[]>(`/threads/${next}`));setThread(next);setQuestion("");});}}>{threads.map(row=><option key={row.id} value={row.id}>{row.title}</option>)}</select></label>}
        <div className="chat-scroll" ref={chat} aria-live="polite">
          {!turns.length && <div className="chat-empty"><span className="empty-icon"><MessageSquareText size={23}/></span><strong>有什么想弄懂的？</strong><p>结合 PDF 第 {page} 页提问</p></div>}
          {turns.map(row=><div key={row.id} className="exchange"><div className="bubble me"><MathText value={row.question}/></div><div className="bubble answer"><MathText value={row.answer}/><button className="back" onClick={()=>changePage(row.page)}>PDF 第 {row.page} 页 <ArrowRight size={14}/></button></div></div>)}
          {busy === "正在思考…" && <p className="live-task">正在结合教材思考…</p>}
        </div>
        <form className="chat-form" onSubmit={send}><textarea aria-label="提问" placeholder="这一步为什么成立？" value={question} maxLength={2500} onChange={e=>setQuestion(e.target.value)}/><div><span>PDF 第 {page} 页{!evidence ? " · 未提取到文字" : ""}</span><button className="main-button" disabled={!question.trim() || !!busy}>发送 <Send size={16}/></button></div></form>
      </section>
    </div>
  </>;
  else if (tab === "exam") content = <><div className="page-head"><div><h1>自检考试</h1></div>{paper && <button className="quiet-button" disabled={!!busy} onClick={()=>setPaper(null)}>新建试卷 <Plus size={16}/></button>}</div>
    {paper ? <ExamPanel key={paper.id} paper={paper} onChange={value=>{setPaper(value);void refresh().catch(error=>setNotice(error.message));}}/> : <form className="panel exam-form" onSubmit={event=>{
      event.preventDefault(); const data=new FormData(event.currentTarget);
      useAI(()=>void run("正在生成试卷…",async()=>{
        const value=await request<Paper>("/exams",post({ topic:data.get("topic"), additional:data.get("additional"), choice:Number(data.get("choice")),blank:Number(data.get("blank")), minutes:Number(data.get("minutes")),level:Number(data.get("level")),evidence:data.get("bookPage") ? evidence : "" },ai));
        setPaper(value); await refresh();
      }));
    }}><div className="form-section-title"><span className="empty-icon"><ClipboardList size={21}/></span><h2>试卷设置</h2></div><label className="field"><span>考试范围</span><input name="topic" required maxLength={300} placeholder="例如：极限的四则运算和两个重要极限"/></label>
      <div className="form-grid">{[["choice","选择题",0,10,3],["blank","填空题",0,10,2],["level","难度",1,10,4],["minutes","限时（分钟）",0,180,0]].map(([key,label,min,max,value])=><label className="field number-field" key={key}><span>{label}</span><input name={String(key)} type="number" required min={min} max={max} defaultValue={value}/></label>)}</div>
      <label className="field"><span>补充出题要求</span><textarea name="additional" maxLength={500} placeholder="例如：多出需要构造等价无穷小的题"/></label>
      {!!evidence && book && <label className="check-label"><input type="checkbox" name="bookPage"/> 参考《{book.title}》PDF 第 {page} 页</label>}
      <div className="form-actions"><span>共 1–10 题 · 0 分钟为不限时</span><button className="main-button" disabled={!!busy}>{busy || "生成试卷"} <ArrowRight size={17}/></button></div>
    </form>}</>;
  else if(tab === "history") content = <><div className="page-head"><div><h1>试卷记录</h1></div></div><div className="panel history-list">{history.length ? history.map(row=><button key={row.id} disabled={!!busy} onClick={()=>void run("打开试卷",async()=>{setPaper(await request<Paper>(`/exams/${row.id}`));setTab("exam");})}><span className="empty-icon"><FileText size={20}/></span><span><strong>{row.title}</strong><small>{new Date(row.created).toLocaleDateString("zh-CN")}</small></span><span className={`history-status ${row.done ? "completed" : ""}`}>{row.done ? "已交卷" : "待交卷"}</span><ChevronRight size={16}/></button>) : <div className="blank"><span className="empty-icon"><ClipboardList size={25}/></span><strong>还没有试卷</strong><button className="quiet-button" onClick={()=>choose("exam")}>开始自检</button></div>}</div></>;
  else content = <Shelf books={books} recentId={book?.id} loaded={loaded} loadError={loadError} disabled={!!busy} retry={loadShelf} open={open} upload={uploadBook} remove={row=>{if(confirm(`移除《${row.title}》和它的对话？`))void run("移除教材",async()=>{await request(`/books/${row.id}`,{method:"DELETE"});await refresh();});}}/>;
  return <div className="app-shell">
    <aside className="side">
      <button onClick={()=>choose("shelf")} className="wordmark" aria-label="AGMath 书架"><img src={brandIcon} alt=""/><span>AGMath</span></button>
      <nav aria-label="功能导航">{navigation.map(([key,Icon,title])=>{
        const active = key===tab || (key==="shelf" && tab==="reader");
        return <button key={key} className={active?"selected":""} aria-current={active?"page":undefined} onClick={()=>choose(key)}><Icon size={19}/><span>{title}</span></button>;
      })}</nav>
      <button className="side-setting" aria-label="AI 接入" onClick={()=>setSettings(true)}><Sparkles size={18}/><span>AI 接入</span>{ai.key && ai.model && <i className="connection-dot" aria-hidden="true"/>}</button>
    </aside>
    <div className="main-shell">
      <header className="app-header"><div className="header-inner">
        <button className="quiet-button share-button" aria-label="复制分享链接" onClick={()=>void copyShare()}><Link2 size={16}/> <span>分享链接</span></button>
        <div className="profile">
          <span className="avatar" aria-hidden="true">{Array.from(name.trim())[0] || "A"}</span><span className="profile-name" title={name}>{name}</span>
          <button className="icon-button" aria-label="退出登录" title="退出登录" disabled={!!busy} onClick={()=>void run("退出登录",async()=>{
            const response=await fetch(sitePath("logout"),{method:"POST",credentials:"same-origin"});
            if(!response.ok)throw new Error("退出未成功，请重试。");
            location.reload();
          })}><LogOut size={16}/></button>
        </div>
      </div></header>
      <main className={`app-content ${tab}`}>
        {content}
      </main></div>
    {notice && <div role="status" className="toast"><span>{notice}</span><button className="icon-button" aria-label="关闭提示" onClick={()=>setNotice("")}><X size={17}/></button></div>}
    {busy && busy!=="上传教材" && tab!=="reader" && tab!=="exam" && <div role="status" className="toast busy-toast"><span className="spinner"/>{busy}…</div>}
    {settings && <dialog ref={settingsDialog} className="settings-dialog" aria-labelledby="ai-settings-title" onCancel={event=>{event.preventDefault();setSettings(false);}} onClick={event=>{if(event.target===event.currentTarget)setSettings(false);}}><form className="settings" onSubmit={e=>{e.preventDefault();setSettings(false);setNotice("");}}>
      <div className="settings-head"><span className="empty-icon"><Sparkles size={21}/></span><h2 id="ai-settings-title">AI 接入</h2><button type="button" className="icon-button" aria-label="关闭 AI 接入" onClick={()=>setSettings(false)}><X size={18}/></button></div><label className="field"><span>服务商</span><select value={ai.provider} onChange={e=>setAI({...ai,provider:e.target.value,model:"",key:""})}><option value="deepseek">DeepSeek</option><option value="openai">OpenAI</option></select></label>
      <label className="field"><span>模型名称</span><input required maxLength={80} value={ai.model} onChange={e=>setAI({...ai,model:e.target.value})} placeholder="填写服务商给出的模型名称"/></label>
      <label className="field"><span>API 密钥</span><input required type="password" value={ai.key} autoComplete="off" onChange={e=>setAI({...ai,key:e.target.value})}/><small>刷新后需要重新填写密钥。</small></label>
      <div className="button-pack end"><button className="main-button">应用设置</button></div>
    </form></dialog>}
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
