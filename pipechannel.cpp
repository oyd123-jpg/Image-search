#include "pipechannel.h"

namespace {
constexpr wchar_t PIPE_NAME[] = L"\\\\.\\pipe\\CppPythonLLM";
constexpr DWORD BUFSIZE = 65536;
}

bool PipeChannel::connectAsServer() {   // 创建命名管道并阻塞等待 Python 客户端连接，成功返回 true
    hPipe = CreateNamedPipeW(
        PIPE_NAME,
        PIPE_ACCESS_DUPLEX,                                    // 双工
        PIPE_TYPE_MESSAGE | PIPE_READMODE_MESSAGE | PIPE_WAIT, // 消息模式 + 阻塞
        1,                                                     // 单实例
        BUFSIZE, BUFSIZE, 0, NULL);
    if (hPipe == INVALID_HANDLE_VALUE)
        return false;

    connected = false;
    BOOL ok = ConnectNamedPipe(hPipe, NULL);
    if (!ok && GetLastError() != ERROR_PIPE_CONNECTED)
        return false;
    connected = true;
    return true;
}

// 注意：不能在读线程里一直阻塞 ReadFile，否则同一同步句柄上的 WriteFile 会排队，
// 导致 C++ 发不出去、Python 也收不到。所以先 PeekNamedPipe 看有没有数据，
// 有数据时 ReadFile 立刻返回，不会长期占用句柄。
bool PipeChannel::startReadLoop() {   // 在当前线程循环读消息：有数据就回调 onMessage，断开后清理句柄返回
    running = true;

    char buf[BUFSIZE];
    while (running) {
        DWORD avail = 0;
        if (!PeekNamedPipe(hPipe, NULL, 0, NULL, &avail, NULL))
            break;                                    // 管道断开
        if (avail == 0) { Sleep(100); continue; }     // 没数据，歇一下

        DWORD bytesRead = 0;
        if (!ReadFile(hPipe, buf, BUFSIZE, &bytesRead, NULL) || bytesRead == 0)
            break;

        std::string msg(buf, bytesRead);              // 长度构造，二进制安全
        if (onMessage) onMessage(msg);
    }

    running = false;
    connected = false;                            // 先标记断开，避免主线程继续往已关闭的句柄写
    if (hPipe != INVALID_HANDLE_VALUE) {          // 必须清理，否则下次建不了同名管道
        DisconnectNamedPipe(hPipe);
        CloseHandle(hPipe);
        hPipe = INVALID_HANDLE_VALUE;
    }
    return false;
}

void PipeChannel::stop() {   // 把 running 置 false，请求读循环退出
    running = false;
}

bool PipeChannel::send(const std::string &utf8Msg) {   // 把一条 UTF-8 消息通过管道发给 Python，返回是否成功
    if (!connected) return false;
    DWORD written = 0;
    return WriteFile(hPipe, utf8Msg.data(), (DWORD)utf8Msg.size(), &written, NULL) != 0;
}

void PipeChannel::close() {   // 停止读循环、回收 reader 线程、关闭管道句柄
    running = false;                                  // 先让读线程退出，再关句柄
    if (reader.joinable()) reader.join();
    if (hPipe != INVALID_HANDLE_VALUE) {
        FlushFileBuffers(hPipe);
        DisconnectNamedPipe(hPipe);
        CloseHandle(hPipe);
        hPipe = INVALID_HANDLE_VALUE;
    }
    connected = false;
}
