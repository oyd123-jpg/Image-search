#include "PipeThread.h"
#include "pipechannel.h"

PipeThread::PipeThread(PipeChannel *channel,Backend *back, QObject *parent)   // 构造：保存管道通道和 Backend 指针
    : QThread(parent)
    , m_back(back)
    , m_channel(channel)
{
}

void PipeThread::run()   // 线程入口：连管道 → 读消息 → 断开重连，循环往复
{
    while (m_channel) {
        if (!m_channel->connectAsServer()) {
            msleep(500);               // 连接失败，歇一下再试
            continue;
        }
        // 排队投递回主线程更新界面状态（后台线程不能直接碰 QML）
        if (m_back) QMetaObject::invokeMethod(m_back, "onPipeState", Qt::QueuedConnection, Q_ARG(bool, true));

        m_channel->startReadLoop();         // 阻塞读，断开后返回
        if (m_back) QMetaObject::invokeMethod(m_back, "onPipeState", Qt::QueuedConnection, Q_ARG(bool, false));
        // 循环回到开头，重新 connectAsServer
    }
}
