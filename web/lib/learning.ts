import { env } from "cloudflare:workers";

export class Problem extends Error {
  constructor(message: string, readonly status = 400) { super(message); }
}

export function storage() {
  if (!env.DB || !env.BUCKET) throw new Problem("学习空间暂时不可用，请稍后重试。", 503);
  return { db: env.DB, bucket: env.BUCKET };
}

export function text(value: unknown, max: number, label: string) {
  if (typeof value !== "string" || !value.trim() || value.length > max) {
    throw new Problem(`${label}须填写，最多 ${max} 个字符。`);
  }
  return value.trim();
}

export function pageNumber(value: unknown) {
  if (!Number.isInteger(value) || Number(value) < 1 || Number(value) > 20000) {
    throw new Problem("页码必须是正整数。");
  }
  return Number(value);
}

export async function askModel(request: Request, messages: { role: string; content: string }[], json = false): Promise<string> {
  const provider = request.headers.get("x-agmath-provider");
  const model = request.headers.get("x-agmath-model") ?? "";
  const key = request.headers.get("x-agmath-key") ?? "";
  const endpoint = provider === "deepseek" ? "https://api.deepseek.com/chat/completions"
    : provider === "openai" ? "https://api.openai.com/v1/chat/completions" : null;
  if (!endpoint || !/^[a-zA-Z0-9._-]{1,80}$/.test(model) || !/^\S{8,512}$/.test(key)) {
    throw new Problem("请先在 AI 接入中填写服务商、模型和你自己的 API 密钥。");
  }

  let response: Response;
  try {
    response = await fetch(endpoint, {
      method: "POST", redirect: "manual", signal: AbortSignal.timeout(65000),
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${key}` },
      body: JSON.stringify({ model, messages, max_tokens: 3600, ...(json && { response_format: { type: "json_object" } }) }),
    });
  } catch {
    throw new Problem("AI 连接超时或中断，请重试。", 502);
  }
  if (!response.ok) {
    const message = response.status === 401 || response.status === 403 ? "AI 服务拒绝了密钥或模型权限。"
      : response.status === 429 ? "AI 服务已限流，请检查额度或稍后重试。"
      : response.status === 404 ? "AI 服务找不到指定模型，请核对模型名称。"
      : `AI 服务返回 HTTP ${response.status}，请核对模型设置或稍后重试。`;
    throw new Problem(message, 502);
  }
  const data = await response.json() as { choices?: { message?: { content?: unknown } }[] };
  const answer = data.choices?.[0]?.message?.content;
  if (typeof answer !== "string" || !answer.trim() || answer.length > 30000) {
    throw new Problem("AI 未返回完整内容，请重试。", 502);
  }
  return answer.trim();
}

export type Question = { id: number; type: "choice" | "blank"; prompt: string; options: string[]; key: string; solution: string };

export function checkedPaper(value: string, count: number, choiceCount: number): Question[] {
  try {
    const items = JSON.parse(value).items as Record<string, unknown>[];
    if (!Array.isArray(items) || items.length !== count) throw new Error();
    const distinct = new Set<string>();
    const paper = items.map((item, i): Question => {
      const type = item.type;
      if (type !== "choice" && type !== "blank") throw new Error();
      const prompt = text(item.prompt, 1800, "题面");
      const normalized = prompt.replace(/[\s，。！？、,.!?]/g, "").toLowerCase();
      if (distinct.has(normalized)) throw new Error();
      distinct.add(normalized);
      const key = text(item.key, 500, "答案");
      const solution = text(item.solution, 2200, "解析");
      const options = type === "choice" && Array.isArray(item.options) ? item.options.map(v => text(v, 500, "选项")) : [];
      if (type === "choice" && (options.length !== 4 || new Set(options).size !== 4 || !/^[A-D]$/.test(key))) throw new Error();
      return { id: i + 1, type, prompt, options, key, solution };
    });
    if (paper.filter(q => q.type === "choice").length !== choiceCount) throw new Error();
    return paper;
  } catch {
    throw new Problem("AI 返回的题型、题数或答案格式有误，请重新生成。", 502);
  }
}
