import { ArrowRight, ArrowUpRight, BookOpen, CircleAlert, FileText, Plus, Search, Trash2, Upload, X } from "lucide-react";
import { useRef, useState, type DragEvent } from "react";
import { maxPDFMiB, maxPDFSize } from "./pdf-transfer";
import { ShelfArt } from "./shelf-art";

export type Book = { id: string; title: string; page: number; bytes: number };

type Props = {
  books: Book[];
  recentId?: string;
  loaded: boolean;
  loadError: string;
  disabled: boolean;
  retry: () => void;
  open: (book: Book) => void;
  remove: (book: Book) => void;
  upload: (file: File, progress: (bytes: number) => void) => Promise<void>;
};

const formulas = ["∫ f(x) dx", "lim f(x)", "A · v = λv", "∑ aₙ"];
const sizeLabel = (bytes: number) => `${new Intl.NumberFormat("zh-CN", { maximumFractionDigits: 2 }).format(bytes / (1024 * 1024))} MB`;

export default function Shelf({ books, recentId, loaded, loadError, disabled, retry, open, remove, upload }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [search, setSearch] = useState("");
  const [dragging, setDragging] = useState(false);
  const [failure, setFailure] = useState<{ file: File; message: string } | null>(null);
  const [progress, setProgress] = useState<{ file: File; bytes: number } | null>(null);
  const filtered = books.filter(book => book.title.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()));
  const recent = books.find(book => book.id === recentId) ?? books.find(book => book.page > 1) ?? books[0];
  const locked = disabled || progress !== null;
  const choose = () => input.current?.click();

  async function select(file: File) {
    if (locked) return;
    setFailure(null);
    if (!file.name.toLowerCase().endsWith(".pdf") && file.type !== "application/pdf") {
      setFailure({ file, message: "这个文件不是 PDF。" });
      return;
    }
    if (file.size > maxPDFSize) {
      setFailure({ file, message: `文件超过 ${maxPDFMiB} MB 上限。可以压缩或拆分后重新导入。` });
      return;
    }
    setProgress({ file, bytes: 0 });
    try {
      await upload(file, bytes => setProgress({ file, bytes }));
      setSearch("");
    } catch (error) {
      setFailure({ file, message: error instanceof Error ? error.message : "导入未完成，请重试。" });
    } finally {
      setProgress(null);
    }
  }

  const fileDrag = (event: DragEvent) => Array.from(event.dataTransfer.types).includes("Files");
  return <section className={`shelf-view ${dragging ? "is-dragging" : ""}`}
    onDragOver={event => { if (fileDrag(event)) { event.preventDefault(); if (!locked) setDragging(true); } }}
    onDragLeave={event => { if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) setDragging(false); }}
    onDrop={event => { if (!fileDrag(event) && !event.dataTransfer.files.length) return; event.preventDefault(); setDragging(false); const file = event.dataTransfer.files[0]; if (file) void select(file); }}>
    <div className="page-head shelf-head">
      <div><h1>我的书架</h1>{loaded && !!books.length && <p>{books.length} 本教材</p>}</div>
      {!!books.length && <button className="main-button" disabled={locked} onClick={choose}><Plus size={17}/> 导入 PDF</button>}
      <input ref={input} hidden type="file" accept="application/pdf,.pdf" onChange={event => { const file = event.target.files?.[0]; event.target.value = ""; if (file) void select(file); }}/>
    </div>

    {failure && <div className="upload-feedback upload-error" role="alert">
      <CircleAlert size={20}/><div className="upload-detail"><strong>{failure.file.name}</strong><small>{sizeLabel(failure.file.size)} · {failure.message}</small></div>
      <button className="quiet-button" onClick={choose}>重新选择</button>
      <button className="icon-button" aria-label="关闭导入提示" onClick={() => setFailure(null)}><X size={16}/></button>
    </div>}
    {progress && <div className="upload-feedback upload-progress" role="status">
      <Upload size={20}/><div className="upload-detail"><strong>{progress.file.name}</strong><small>{progress.bytes >= progress.file.size ? "正在整理教材…" : "正在上传…"}</small><progress max={Math.max(1, progress.file.size)} value={progress.bytes} aria-label="上传进度"/></div>
    </div>}

    {recent ? <>
      <section className="shelf-feature shelf-feature-compact">
        <div className="feature-content"><span className="feature-label"><BookOpen size={16}/> {recent.page > 1 ? "继续阅读" : "打开教材"}</span><h2>{recent.title}</h2><div className="feature-actions"><button className="feature-button" disabled={locked} onClick={() => open(recent)}>阅读教材 <ArrowRight size={16}/></button><span>PDF 第 {recent.page} 页</span></div></div>
        <ShelfArt/>
      </section>
      <div className="shelf-tools"><h2>全部教材</h2><label className="search-box"><Search size={17}/><input value={search} onChange={event => setSearch(event.target.value)} placeholder="搜索教材" aria-label="搜索教材"/>{search && <button className="icon-button" aria-label="清除搜索" onClick={() => setSearch("")}><X size={16}/></button>}</label></div>
      {filtered.length ? <div className="books-grid">{filtered.map(book => {
        const index = books.indexOf(book) % formulas.length;
        return <article key={book.id} className="book-card panel">
          <button className="cover-open" disabled={locked} onClick={() => open(book)}>
            <span className={`book-cover cover-${index}`} aria-hidden="true"><span className="book-formula">{formulas[index]}</span><ArrowUpRight size={17}/></span>
            <span className="book-copy"><strong>{book.title}</strong><small><FileText size={13}/> PDF · 第 {book.page} 页</small></span>
          </button>
          <button aria-label={`移除 ${book.title}`} title="移除教材" disabled={locked} className="icon-button delete-book" onClick={() => remove(book)}><Trash2 size={16}/></button>
        </article>;
      })}</div> : <div className="panel blank"><Search size={24}/><strong>没有匹配的教材</strong><button className="quiet-button" onClick={() => setSearch("")}>清除搜索</button></div>}
    </> : loaded ? <section className="shelf-feature shelf-feature-empty">
      <div className="feature-content"><div className="feature-emblem"><BookOpen size={21}/></div><h2>导入第一本教材</h2><p>选择或拖入 PDF，开始阅读。</p><div className="feature-actions"><button className="feature-button" disabled={locked} onClick={choose}><Upload size={16}/> 选择 PDF</button><span>单个文件最多 {maxPDFMiB} MB</span></div></div>
      <ShelfArt/>
    </section> : <div className="panel blank" role={loadError ? "alert" : "status"}><BookOpen size={25}/><strong>{loadError ? "暂时无法打开书架" : "正在打开书架…"}</strong>{loadError && <><span>{loadError}</span><button className="quiet-button" disabled={locked} onClick={retry}>重新加载</button></>}</div>}
  </section>;
}
