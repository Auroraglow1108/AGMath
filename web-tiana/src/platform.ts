export type TianaRuntime = {
  functions: { fetch(service: string, path: string, init?: RequestInit): Promise<Response> };
};

const service = import.meta.env.VITE_TIANA_FUNCTION_ID;
let runtime: TianaRuntime | undefined;

export function connect(context: TianaRuntime) {
  if (!context?.functions?.fetch || !service) throw new Error("AGMath 后端尚未接入。");
  runtime = context;
}

export function sitePath(path: string) {
  return new URL(`./_tiana/${path}`, window.location.href).href;
}

export function apiFetch(path: string, init?: RequestInit) {
  if (!runtime) throw new Error("学习空间尚未连接，请刷新后重试。");
  return runtime.functions.fetch(service, path, init);
}

export async function apiError(response: Response) {
  const payload = await response.json().catch(() => null) as { error?: unknown } | null;
  if (typeof payload?.error === "string" && payload.error) return new Error(payload.error);
  if (response.status === 413) return new Error("文件分段超过托管平台的限制，请重试。");
  if (response.status === 502 || response.status === 503) return new Error("学习空间暂时无法连接，请稍后重试。");
  return new Error(`操作失败（HTTP ${response.status}）。`);
}
