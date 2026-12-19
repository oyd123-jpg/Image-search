#pragma once

#include <windows.h>
#include <atomic>
#include <thread>
#include <functional>
#include <string>

// PipeChannel：Windows 命名管道通道，只负责与 Python 进程做双向收发（建管道/读/发/关），不碰业务逻辑
class PipeChannel {
public:

    // 收到消息时的回调（收到的是原始字节，可能为文本也可能是二进制）
    std::function<void(const std::string &)> onMessage;
    std::atomic<bool> connected{ false };

    bool connectAsServer();                 // 创建命名管道并阻塞等待 Python 客户端连接，成功返回 true
    bool startReadLoop();                   // 在当前调用线程上循环读取消息，有消息就回调 onMessage，断开后清理句柄返回
    bool send(const std::string &utf8Msg);  // 把一条 UTF-8 消息通过管道发给 Python，返回是否成功
    void close();                           // 停止读循环、回收线程、关闭管道句柄
    void thisbackend();                     // （已声明但未实现，死代码，可删）
    void stop();                            // 把 running 置 false，请求读循环退出

private:
    HANDLE hPipe = INVALID_HANDLE_VALUE;    // 管道句柄
    std::thread reader;                     // （目前未使用，历史遗留，可删）
    std::atomic<bool> running{ false };     // 读循环的开关
};
