#pragma once

#include <QThread>
#include "backend.h"

class PipeChannel;

// PipeThread：后台线程，负责“等 Python 连接 → 循环读消息 → 断线自动重连”，避免阻塞界面
class PipeThread : public QThread {
    Q_OBJECT
public:
    explicit PipeThread(PipeChannel *channel = nullptr,Backend *bank=nullptr, QObject *parent = nullptr); // 构造：保存管道通道和 Backend 指针

protected:
    void run() override;   // 线程入口：连管道 → 读消息 → 断开重连，循环往复

private:
    PipeChannel *m_channel = nullptr;   // 要操作的管道通道
    Backend *m_back =nullptr;           // 用于更新连接状态的 Backend 指针
};
