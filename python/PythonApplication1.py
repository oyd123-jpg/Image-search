# py_pipe_client.py  (pip install pywin32)
import win32pipe, win32file, pywintypes
import threading, time
import torch
import base64
import numpy as np
from sentence_transformers import SentenceTransformer

PIPE_NAME = r"\\.\pipe\CppPythonLLM"
BUFSIZE = 65536

model_path = r"A:\models\qwen3-vl-embedding-2b"
model = SentenceTransformer(
    model_path,
    device="cuda",
    trust_remote_code=True,
    model_kwargs={
        "torch_dtype": torch.bfloat16,
        "attn_implementation": "sdpa",   # 关键改动：改用 PyTorch 原生 SDPA
    },
    processor_kwargs={
        "max_pixels": 2560*1080 ,
    },
)

class PipeClient:
    def __init__(self):
        self.handle = None
        self.on_message = None          # 收到 C++ 指令时的回调
        self._running = True

    def connect(self, timeout=10):
        # 注意：WaitNamedPipe 并不会“等管道出现”，管道还没建好时它立刻报
        # “系统找不到指定的文件”。所以这里自己重试，等 C++ 把管道建出来。
        deadline = time.time() + timeout
        while True:
            try:
                self.handle = win32file.CreateFile(
                    PIPE_NAME,
                    win32file.GENERIC_READ | win32file.GENERIC_WRITE,
                    0, None,
                    win32file.OPEN_EXISTING,
                    0, None
                )
                break
            except pywintypes.error as e:
                # 2 = 管道还不存在，231 = 管道实例被占满，这两种都重试
                if e.args[0] not in (2, 231):
                    raise
                if time.time() > deadline:
                    raise
                time.sleep(0.2)

        # 切换到消息读取模式（与 C++ 端一致）
        win32pipe.SetNamedPipeHandleState(
            self.handle, win32pipe.PIPE_READMODE_MESSAGE, None, None
        )

    def start_read_loop(self):
        def loop():
            while self._running:
                try:
                    _, data = win32file.ReadFile(self.handle, BUFSIZE)
                except pywintypes.error as e:
                    print(f"[Py] 读失败，C++ 可能已经退出：{e}", flush=True)
                    return
                if self.on_message:
                    try:
                        self.on_message(data.decode("utf-8", errors="replace"))
                    except Exception as e:
                        print(f"[Py] on_message 异常（已忽略，线程继续）: {e}", flush=True)


        threading.Thread(target=loop, daemon=True).start()

    def send(self, text: str):
        # 统一使用 UTF-8 字节流
        win32file.WriteFile(self.handle, text.encode("utf-8"))

    def send_bytes(self, data: bytes):
        win32file.WriteFile(self.handle, data)

    def close(self):
        self._running = False
        if self.handle:
            win32file.CloseHandle(self.handle)
            self.handle = None



    # ========== 模型调用 ==========
    #documents = [{"image": r"A:\新建文件夹 (2)\jt\屏幕截图 2025-03-01 123642.png"}]

def image(path: str):
    # 图片输入：多模态模型用 {"image": path} 方式 encode
    doc_embeddings = model.encode([{"image": path}],
                                  show_progress_bar=False,
                                  normalize_embeddings=True)
    arr = np.asarray(doc_embeddings, dtype=np.float32)
    print("图片向量形状:", doc_embeddings.shape, flush=True)
    return b"\x01" + arr.tobytes()   # 首字节 0x01 = "这是向量"，后面是 float32 字节
    

def doc(text: str):
    # 文本输入：查询自然语言 → 向量
    doc_embeddings = model.encode(text,
                                  show_progress_bar=False,
                                  normalize_embeddings=True)
    arr = np.asarray(doc_embeddings, dtype=np.float32)
    print("文本向量形状:", doc_embeddings.shape, flush=True)
    return b"\x02" + arr.tobytes()   # 首字节 0x02 = "这是查询向量"，C++ 靠它区分，别再省协议头


def main():
    cli = PipeClient()
    cli.connect()

    # 收到 C++ 发来的用户提问时，启动大模型流式回复
    def handle_user_input(msg: str):
        print(f"[Py] 收到用户输入: {msg}", flush=True)
        try:
            if msg[0] == '\x02':
                cli.send_bytes(doc(msg[1:]))   # 查询文本：去掉协议头 \x02
            else:
                cli.send_bytes(image(msg))     # 图片路径：算图片向量
        except pywintypes.error as e:
            print(f"[Py] 发送失败，C++ 可能已经退出：{e}", flush=True)

    cli.on_message = handle_user_input
    cli.start_read_loop()

    # 保持主线程存活
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        cli.close()


if __name__ == "__main__":
    main()
