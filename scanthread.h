// ScanThread.h
#pragma once
#include <QThread>
#include <QString>
#include "backend.h"
class Backend;
class PipeChannel;

// ScanThread：后台线程，负责递归扫描某个目录下的图片，把每张图片路径通过管道发给 Python（不卡界面）
class ScanThread : public QThread {
    Q_OBJECT
public:
    ScanThread(const std::string &dir, PipeChannel *ch, Backend *back, QObject *parent = nullptr);  // 构造：保存要扫描的目录和管道通道

protected:
    void run() override;                 // 后台执行体：遍历目录，把图片路径逐个发给 Python

signals:
    void pathSent();                     // 每成功发出一张图片路径就发一次（用于主界面建库进度）

private:
    std::string m_dir;                       // 要扫描的目录
    PipeChannel *m_channel;              // 用来发送图片路径的管道通道
    Backend *m_back;
};
