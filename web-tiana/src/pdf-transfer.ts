import { apiError, apiFetch } from "./platform";

export const pdfPartSize = 1024 * 1024;
export const maxPDFMiB = 160;
export const maxPDFSize = maxPDFMiB * pdfPartSize;

async function withParts(size: number, send: (index: number, start: number, end: number) => Promise<void>, begin = 0, finish = size) {
  const count = Math.ceil(finish / pdfPartSize);
  const batchSize = 4;
  for (let first = Math.floor(begin / pdfPartSize); first < count; first += batchSize) {
    const batch = Array.from({ length: Math.min(batchSize, count - first) }, (_, offset) => {
      const index = first + offset;
      const start = index * pdfPartSize;
      return send(index, start, Math.min(start + pdfPartSize, size));
    });
    const failure = (await Promise.allSettled(batch)).find(part => part.status === "rejected");
    if (failure) throw failure.reason;
  }
}

async function response(path: string, init?: RequestInit) {
  const result = await apiFetch(path, init);
  if (!result.ok) throw await apiError(result);
  return result;
}

async function sendUploadPart(path: string, init: RequestInit) {
  try {
    const result = await apiFetch(path, init);
    if (result.ok) return;
    if (![408, 429, 502, 503, 504].includes(result.status)) throw await apiError(result);
  } catch (error) {
    if (!(error instanceof TypeError)) throw error;
  }
  await new Promise(resolve => setTimeout(resolve, 350));
  await response(path, init);
}

export async function uploadPDF(file: File, onProgress?: (bytes: number) => void) {
  if (file.size > maxPDFSize) throw new Error(`请选择不超过 ${maxPDFMiB} MB 的 PDF。`);
  if (file.size <= pdfPartSize) {
    await response("/books", {
      method: "POST", headers: { "Content-Type":"application/pdf", "x-agmath-filename":encodeURIComponent(file.name) }, body: file,
    });
    onProgress?.(file.size);
    return;
  }
  const registration = await response("/books/start", {
    method: "POST", headers: { "Content-Type":"application/json" }, body: JSON.stringify({ name:file.name, bytes:file.size }),
  });
  const { id } = await registration.json() as { id: string };
  const path = `/books/${id}`;
  let uploaded = 0;
  try {
    await withParts(file.size, async (index, start, end) => {
      await sendUploadPart(`${path}/parts/${index}`, {
        method: "PUT", headers: { "Content-Type":"application/octet-stream" }, body: file.slice(start, end),
      });
      uploaded += end - start;
      onProgress?.(uploaded);
    });
    await sendUploadPart(`${path}/finish`, { method:"POST" });
  } catch (error) {
    // The server clears pending uploads and preserves an already committed book.
    await apiFetch(`${path}/upload`, { method:"DELETE" }).catch(() => {});
    throw error;
  }
}

export async function readPDF(id: string, size: number, signal: AbortSignal) {
  if (size <= pdfPartSize) return (await response(`/books/${id}/pdf`, { signal })).arrayBuffer();
  return (await readPDFRange(id, size, 0, size, signal)).buffer;
}

export async function readPDFRange(id: string, size: number, begin: number, finish: number, signal: AbortSignal) {
  const data = new Uint8Array(finish - begin);
  await withParts(size, async (index, start, end) => {
    const chunk = new Uint8Array(await (await response(`/books/${id}/pdf?part=${index}`, { signal })).arrayBuffer());
    if (chunk.byteLength !== end - start) throw new Error("教材分段没有下载完整，请重试。");
    const copyStart = Math.max(start, begin);
    const copyEnd = Math.min(end, finish);
    data.set(chunk.subarray(copyStart - start, copyEnd - start), copyStart - begin);
  }, begin, finish);
  return data;
}
