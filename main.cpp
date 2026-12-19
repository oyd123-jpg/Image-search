#include <QGuiApplication>
#include <QQmlApplicationEngine>
#include <QQmlContext>

#include "backend.h"
#include "pipechannel.h"
#include "PipeThread.h"

int main(int argc, char *argv[])   // 程序入口：装配 channel、backend、PipeThread 并启动界面事件循环
{
    QGuiApplication app(argc, argv);   // Qt 应用对象

    QQmlApplicationEngine engine;      // 加载 QML 的引擎

    auto *channel = new PipeChannel;                       // 建管道通信对象
    std::vector<std::string> path;                         // 图片路径容器
    std::vector<std::vector<float>> bin;                   // 向量容器
    auto *backend = new Backend(&app, channel, path, bin); // 建桥接层对象
    engine.rootContext()->setContextProperty("backend", backend);   // 把 backend 暴露给 QML（QML 里才能用 backend.xxx）

    QObject::connect(
        &engine,
        &QQmlApplicationEngine::objectCreationFailed,
        &app,
        []() { QCoreApplication::exit(-1); },   // QML 加载失败就退出程序
        Qt::QueuedConnection);
    engine.loadFromModule("file", "Main");     // 加载 Main.qml

    channel->onMessage = [backend](const std::string &msg) {
        //backend->saveVec(msg.substr(1));
        backend->fx(msg);

    };

    // 在后台线程里连接管道并开始接收
    auto *pipeThread = new PipeThread(channel,backend);
    pipeThread->start();

    // 启动时自动拉起 Python 模型；退出时把模型进程一起关掉
    backend->startModel();
    QObject::connect(&app, &QCoreApplication::aboutToQuit, backend, [backend]() {
        backend->stopModel();
    });

    return app.exec();   // 进入事件循环
}
