"""Actionable failures with no keys or user content in UI messages."""
import socket,urllib.error,json,traceback,re,datetime

def record(error,stage=''):
    # Record the original exception rather than replacing it with a guessed cause.
    try:
        from studio_paths import ROOT
        target=ROOT/'data/last-task-error.json';target.parent.mkdir(parents=True,exist_ok=True)
        trace=''.join(traceback.format_exception(type(error),error,error.__traceback__))
        trace=re.sub(r'sk-[A-Za-z0-9_-]+','[已隐藏]',trace)
        target.write_text(json.dumps({'time':datetime.datetime.now().isoformat(),'stage':stage,'type':type(error).__name__,'file':str(getattr(error,'filename','') or ''),'error':str(error),'traceback':trace},ensure_ascii=False,indent=2),'utf8')
    except OSError:pass

def explain(error):
    text=str(error)
    if isinstance(error,InterruptedError):return '任务已停止。作答和已生成题目保留，可继续或重新尝试。'
    if isinstance(error,(TimeoutError,socket.timeout)) or 'timed out' in text.lower():
        return 'AI 服务在等待时间内没有返回。\n请检查网络和模型服务状态，稍后重试。已完成的试题会复用，不用缩小整本书范围。'
    if isinstance(error,urllib.error.URLError):return '无法连接 AI 服务。\n请检查网络、代理及 AI 接入中的 HTTPS 地址。\n连接原因：'+str(error.reason)[:250]
    if isinstance(error,json.JSONDecodeError):return 'AI 返回的 JSON 格式损坏，无法读取题目。\n程序会自动修复一次；仍失败时请重试或换用支持结构化输出的模型。'
    if isinstance(error,FileNotFoundError):
        name=getattr(error,'filename',None)
        if name:return '无法找到所需文件：\n'+str(name)+'\n请重新选择对应文件；若为内置资源，请重新安装最新版。'
        if any(frame.name in ('create_default_context','_create_https_context') for frame in traceback.extract_tb(error.__traceback__)):
            return 'HTTPS 组件初始化失败，尚未发送 AI 请求。\n请重新安装最新版，以恢复随程序提供的证书资源。教材和作答不受影响。'
        return '读取文件或启动组件失败，系统没有返回具体文件名。\n详细原因已保存到诊断记录，请勿删除现有教材。'
    return text[:1400] if text else '任务未完成，服务没有提供具体原因。请测试 AI 连接后重试。'
