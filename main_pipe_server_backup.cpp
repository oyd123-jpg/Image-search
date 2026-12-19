// cpp_pipe_server.cpp  (MSVC: cl /EHsc /utf-8 cpp_pipe_server.cpp)
#include <windows.h>
#include <atomic>
#include <thread>
#include <iostream>
#include <functional>
#include <string>
#include <io.h>
#include <fcntl.h>
using namespace std;

const wchar_t* PIPE_NAME = L"\\\\.\\pipe\\CppPythonLLM";
const DWORD BUFSIZE = 65536;

// ---------------- 编码转换 ----------------
// 控制台用宽字符（中文不乱码），管道里统一用 UTF-8。
string WideToUtf8(const wstring& w) {
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), NULL, 0, NULL, NULL);
    string s(n, '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), &s[0], n, NULL, NULL);
    return s;
}

wstring Utf8ToWide(const string& s) {
    int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), (int)s.size(), NULL, 0);
    wstring w(n, L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.c_str(), (int)s.size(), &w[0], n);
    return w;
}

class PipeChannel {
public:
    HANDLE hPipe = INVALID_HANDLE_VALUE;
    std::function<void(const std::string&)> onMessage; // 收到消息时的回调
    std::thread reader;
    std::atomic<bool> running{ false };

    bool connectAsServer() {
        hPipe = CreateNamedPipeW(
            PIPE_NAME,
            PIPE_ACCESS_DUPLEX,                          // 双工
            PIPE_TYPE_MESSAGE | PIPE_READMODE_MESSAGE | PIPE_WAIT, // 消息模式 + 阻塞
            1,                                           // 单实例即可
            BUFSIZE, BUFSIZE, 0, NULL
            );
        if (hPipe == INVALID_HANDLE_VALUE) return false;
        std::wcout << L"[C++] 等待 Python 连接...\n" << flush;
        BOOL ok = ConnectNamedPipe(hPipe, NULL);
        if (!ok && GetLastError() != ERROR_PIPE_CONNECTED) return false;
        std::wcout << L"[C++] Python 已连接。\n" << flush;
        return true;
    }

    // 这里千万别用“线程里一直挂着 ReadFile”的写法：
    // 同一个同步句柄上只要有一个 ReadFile 没返回，主线程的 WriteFile 就会一直排队，
    // 结果就是 C++ 发不出去、Python 也收不到，两边互相等死。
    // 所以改成先 PeekNamedPipe 看一眼，确实有数据了再读——这时 ReadFile 立刻就返回，
    // 不会长期占着句柄。
    void startReadLoop() {
        running = true;
        reader = std::thread([this] {
            char buf[BUFSIZE];
            while (running) {
                DWORD avail = 0;
                if (!PeekNamedPipe(hPipe, NULL, 0, NULL, &avail, NULL)) break; // 管道断了
                if (avail == 0) { Sleep(10); continue; }                       // 没数据，歇一下

                DWORD bytesRead = 0;
                if (!ReadFile(hPipe, buf, BUFSIZE, &bytesRead, NULL) || bytesRead == 0) break;

                std::string msg(buf, bytesRead);       // 完整消息（UTF-8 字节）
                if (onMessage) onMessage(msg);
            }
            std::wcout << L"[C++] 读循环结束（Python 断开）。\n" << flush;
        });
    }

    bool send(const std::string& utf8Msg) {
        DWORD written = 0;
        return WriteFile(hPipe, utf8Msg.data(), (DWORD)utf8Msg.size(),
                         &written, NULL) != 0;
    }

    void close() {
        running = false;                       // 先让读线程退出，再关句柄，避免它用到已关闭的句柄
        if (reader.joinable()) reader.join();
        if (hPipe != INVALID_HANDLE_VALUE) {
            FlushFileBuffers(hPipe);
            DisconnectNamedPipe(hPipe);
            CloseHandle(hPipe);
            hPipe = INVALID_HANDLE_VALUE;
        }
    }
};

// ========== 使用示例 ==========
int main() {
    // stdin / stdout 都改成宽字符，控制台输入中文不会变成 GBK 乱码
    _setmode(_fileno(stdin), _O_U16TEXT);
    _setmode(_fileno(stdout), _O_U16TEXT);

    PipeChannel ch;
    if (!ch.connectAsServer()) { std::wcerr << L"连接失败\n"; return 1; }

    // 收到 Python（大模型）发来的流式片段时，在这里更新 GUI / 处理数据
    ch.onMessage = [](const std::string& msg) {
        // msg 是 UTF-8 字节串，内部可能是大模型输出的一个 token 或一段文本
        std::wcout  << Utf8ToWide(msg)  << flush;
        // 实际 GUI 项目中：把 msg 解码为 QString 并追加到聊天窗口（需线程安全）
    };

    ch.startReadLoop();

    // GUI 主线程可以随时主动发消息给 Python（例如新的用户提问）
    std::wstring input;
    while (std::getline(std::wcin, input)) {
        if (input == L"quit") break;
        if (input.empty()) continue;

        std::string utf8 = WideToUtf8(input);
        bool ok = ch.send(utf8);   // 管道里统一用 UTF-8
        std::wcout << L"[C++] 发送 " << input << L"（" << utf8.size()
                   << L" 字节）" << (ok ? L"成功" : L"失败") << L"\n" << flush;
    }

    ch.close();
    return 0;
}