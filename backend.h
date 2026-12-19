#pragma once

#include <QObject>
#include <QString>
#include <QStringList>
#include <QVariantList>
#include <QSettings>
#include <QUrl>
#include <QProcess>
#include <QTimer>
#include <fstream>
#include <cstring>
#include <vector>
#include <QDirIterator>
#include <QFileInfo>

class PipeChannel;
class findThread;

// Backend：QML 与 C++ 之间的桥接层 + 业务逻辑（扫描图片、收发消息、暂存向量、返回搜索结果），住在 GUI 主线程
class Backend : public QObject {
    Q_OBJECT
    Q_PROPERTY(QString text READ text WRITE setText NOTIFY textChanged)              // 状态文字
    Q_PROPERTY(QStringList resultPaths READ resultPaths NOTIFY resultsChanged)       // 结果：图片路径列表
    Q_PROPERTY(QVariantList resultScores READ resultScores NOTIFY resultsChanged)    // 结果：相似度列表
    Q_PROPERTY(QString imageDir READ imageDir WRITE setImageDir NOTIFY imageDirChanged)        // 图片目录（持久化到 QSettings）
    Q_PROPERTY(double threshold READ threshold WRITE setThreshold NOTIFY thresholdChanged)     // 相似度阈值（持久化到 QSettings）
    Q_PROPERTY(bool modelRunning READ modelRunning NOTIFY modelRunningChanged)                 // Python 模型进程是否在运行
    Q_PROPERTY(bool building READ building NOTIFY buildChanged)                                // 是否正在建库（含等待模型连接）
    Q_PROPERTY(QString buildMessage READ buildMessage NOTIFY buildChanged)                     // 主界面建库反馈文字
    Q_PROPERTY(int buildSent READ buildSent NOTIFY buildChanged)                               // 建库：已发现（已发送）图片数
    Q_PROPERTY(int buildDone READ buildDone NOTIFY buildChanged)                               // 建库：已完成向量数
public:
    std::vector<float> m_vec;   // 最近一次收到的向量（每次收到新向量会被覆盖）

    explicit Backend(QObject *parent, PipeChannel *channel,
                     std::vector<std::string> &paths, std::vector<std::vector<float>> &bins);   // 构造：绑定外部 path/bin 容器

    QString text() const;
    void setText(const QString &t);

    Q_INVOKABLE void findText(const QString &text);       // 把查询文本通过管道发给 Python
    Q_INVOKABLE void scanImages(const QString &rootDir);  // 扫描目录，把图片路径发给 Python
    Q_INVOKABLE QString localFileUrl(const QString &path) const;   // 本地路径 → file:// URL（给 QML 的文件对话框用）
    Q_INVOKABLE void startModel();                        // 启动 Python 模型进程
    Q_INVOKABLE void stopModel();                         // 关闭 Python 模型进程
    Q_INVOKABLE bool libraryExists() const;               // 当前图片目录下是否已有向量库 + 路径库
    Q_INVOKABLE void onPipeState(bool connected);         // 管道连接状态变化（由 PipeThread 排队投递回主线程）

    QString imageDir() const { return m_imageDir; }
    void setImageDir(const QString &dir);
    double threshold() const { return m_threshold; }
    void setThreshold(double t);

    void saveVec(const std::string &msg);
    void saveToFile(const std::string &msg);
    void saveToPath(const std::string &path);
    void fx(const std::string &msg);

    QStringList resultPaths() const { return m_resultPaths; }
    QVariantList resultScores() const { return m_resultScores; }
    void onSearchDone(const QStringList &paths, const QVariantList &scores);   // 接收搜索结果
    bool modelRunning() const { return m_modelRunning; }
    bool building() const { return m_building; }
    QString buildMessage() const { return m_buildMessage; }
    int buildSent() const { return m_buildSent; }
    int buildDone() const { return m_buildDone; }
    void onScanFinished();                                // ScanThread 扫完目录（排队回主线程）
    void finishBuild(const QString &msg);                 // 建库结束：更新反馈并启动自动隐藏
    void checkBuildDone();                                // 扫描完成且向量都收齐 → 判定建库完成

signals:
    void textChanged();
    void resultsChanged();   // 结果更新
    void imageDirChanged();
    void thresholdChanged();
    void modelRunningChanged();
    void libraryMissing();   // 新选择的目录里没有库，提示建库
    void buildChanged();     // 建库状态/进度/提示变化

private:
    void launchPython();
    void startScan(const QString &rootDir);              // 真正开始扫描建库（已连接状态）
    QProcess *m_pyProc = nullptr;    // Python 模型进程
    bool m_modelRunning = false;     // 模型进程是否在运行
    bool m_stoppingModel = false;    // 主动关闭模型时忽略 finished 回调
    QString m_pendingScanDir;        // 未连接时请求的建库目录，连上后自动开始
    bool m_building = false;         // 建库进行中（含等待模型连接）
    bool m_scanFinished = false;     // 目录扫描线程已结束
    int m_buildSent = 0;             // 已发给 Python 的图片数（= path.json 行数）
    int m_buildDone = 0;             // 已收到向量的图片数
    QString m_buildMessage;          // 建库反馈文字
    QTimer m_toastTimer;             // 结束后自动隐藏反馈
    QSettings m_settings;    // 配置持久化（注册表 HKCU\Software\appfile\appfile）
    QString m_imageDir;      // 上次选择的图片目录
    double m_threshold = 0.01;   // 相似度阈值，默认 0.01（与 findThread 原默认值一致）
    PipeChannel *m_channel = nullptr;
    QString m_text;
    QString intext;

    std::vector<std::string> &m_path;
    std::vector<std::vector<float>> &m_bin;
    QStringList m_resultPaths;    // 结果：图片路径列表
    QVariantList m_resultScores;  // 结果：相似度列表
};
