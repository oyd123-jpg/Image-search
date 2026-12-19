#include "backend.h"
#include "pipechannel.h"
#include "scanthread.h"
#include "findthread.h"

#include <string>
#include <filesystem>
#include <QFile>
#include <QFileInfo>

// Python 解释器与模型脚本路径（写死在这里，换环境改这两行即可）
static const QString kPythonExe    = QStringLiteral("A:/py3_10/python.exe");
static const QString kPythonScript = QStringLiteral("A:/visualstudio/cpp_data/PythonApplication1/PythonApplication1.py");

void Backend::launchPython()
{
    if (!m_pyProc) {
        m_pyProc = new QProcess(this);
        m_pyProc->setProcessChannelMode(QProcess::MergedChannels);
#ifdef Q_OS_WIN
        // 不弹黑框控制台窗口
        m_pyProc->setCreateProcessArgumentsModifier([](QProcess::CreateProcessArguments *args) {
            args->flags |= CREATE_NO_WINDOW;
        });
#endif
        // 持续把 Python 输出读走，否则缓冲区满了 Python 的 print 会卡住
        connect(m_pyProc, &QProcess::readyReadStandardOutput, this, [this] {
            m_pyProc->readAllStandardOutput();
        });
        connect(m_pyProc, &QProcess::errorOccurred, this, [this](QProcess::ProcessError) {
            if (m_stoppingModel)
                return;
            m_modelRunning = false;
            emit modelRunningChanged();
            setText("启动模型失败：" + m_pyProc->errorString());
        });
        connect(m_pyProc, qOverload<int, QProcess::ExitStatus>(&QProcess::finished),
                this, [this](int code, QProcess::ExitStatus) {
            if (m_stoppingModel)
                return;
            if (m_modelRunning) {
                m_modelRunning = false;
                emit modelRunningChanged();
                setText(QString("模型进程已退出（代码 %1），点击“重连模型”").arg(code));
                if (m_building && !m_pendingScanDir.isEmpty()) {
                    m_buildMessage = "模型进程已退出，点击“重连模型”后自动继续建库";
                    emit buildChanged();
                }
            }
        });
    }
    if (m_pyProc->state() != QProcess::NotRunning) {
        m_pyProc->kill();
        m_pyProc->waitForFinished(1000);
    }
    m_pyProc->setProgram(kPythonExe);
    m_pyProc->setArguments({ kPythonScript });
    m_pyProc->setWorkingDirectory(QFileInfo(kPythonScript).absolutePath());
    m_pyProc->start();
}

void Backend::startModel()
{
    if (m_modelRunning)
        return;
    m_stoppingModel = false;
    m_modelRunning = true;
    emit modelRunningChanged();
    setText("正在启动模型...");
    launchPython();
}

void Backend::stopModel()
{
    m_stoppingModel = true;
    if (m_pyProc && m_pyProc->state() != QProcess::NotRunning) {
        m_pyProc->kill();
        m_pyProc->waitForFinished(2000);
    }
    m_stoppingModel = false;
    m_modelRunning = false;
    const bool wasBuilding = m_building;
    m_pendingScanDir.clear();
    emit modelRunningChanged();
    setText("模型已关闭");
    if (wasBuilding) {
        m_building = false;
        m_scanFinished = false;
        finishBuild("建库已取消：模型已关闭");
    }
}

bool Backend::libraryExists() const
{
    if (m_imageDir.isEmpty())
        return false;
    return QFileInfo(m_imageDir + "/vector.bin").size() > 0
        && QFileInfo(m_imageDir + "/path.json").size() > 0;
}

void Backend::onPipeState(bool connected)
{
    if (connected) {
        setText("Python已连接");
        if (!m_pendingScanDir.isEmpty()) {     // 之前点了建库但模型还没连上，现在补上
            const QString d = m_pendingScanDir;
            m_pendingScanDir.clear();
            startScan(d);
        }
    } else if (m_modelRunning) {
        setText("Python已断开，等待重连...");
        if (m_building) {
            m_building = false;
            m_scanFinished = false;
            m_pendingScanDir.clear();
            finishBuild("建库中断：模型连接已断开");
        }
    } else {
        setText("模型已关闭");
    }
}

void Backend::scanImages(const QString &rootDir) {
    if (m_building)
        return;                            // 正在建库/等待模型，忽略重复点击
    if (rootDir.trimmed().isEmpty()) {
        setText("请先在“设置”里选择图片目录");
        finishBuild("请先在“设置”里选择图片目录");
        return;
    }
    // Python 没连上时发什么都没人收，先别动旧库，否则会把已经建好的库清空
    if (!m_channel || !m_channel->connected) {
        if (!m_modelRunning) {
            setText("模型已关闭，请先点击“重连模型”");
            finishBuild("模型已关闭，请先点击“重连模型”");
            return;
        }
        m_pendingScanDir = rootDir;            // 记住请求，连上后自动开始，不丢旧库
        m_building = true;
        m_buildMessage = "模型连接中，连上后自动开始建库…";
        emit buildChanged();
        setText("模型连接中，连上后自动开始建库...");
        return;
    }
    startScan(rootDir);
}

void Backend::startScan(const QString &rootDir) {
    intext = rootDir;
    // 开始建库前清空旧文件，避免重复扫描把数据叠加
    QFile::remove(rootDir + "/vector.bin");
    QFile::remove(rootDir + "/path.json");
    m_buildSent = 0;
    m_buildDone = 0;
    m_scanFinished = false;
    m_building = true;
    m_buildMessage = "正在建库… 正在查找图片";
    emit buildChanged();
    const std::string utf8 = rootDir.toUtf8().toStdString();
    auto *t = new ScanThread(utf8, m_channel, this, this);
    // 每发出一张图片路径就更新进度（排队回主线程）
    connect(t, &ScanThread::pathSent, this, [this]() {
        if (!m_building)
            return;
        ++m_buildSent;
        m_buildMessage = QString("正在建库… 已发现 %1 张，已完成 %2 张").arg(m_buildSent).arg(m_buildDone);
        emit buildChanged();
    }, Qt::QueuedConnection);
    connect(t, &QThread::finished, this, &Backend::onScanFinished);   // 跨线程自动排队回主线程
    connect(t, &QThread::finished, t, &QObject::deleteLater);        // 跑完自动释放
    t->start();        // start() 一返回，后台就在新线程里跑了，不卡界面
}

void Backend::onScanFinished() {
    m_scanFinished = true;
    checkBuildDone();
}

void Backend::checkBuildDone() {
    if (!m_building || !m_scanFinished)
        return;
    if (m_buildSent == 0) {
        m_building = false;
        m_scanFinished = false;
        finishBuild("建库完成：没有找到支持的图片（png/jpg/jpeg/bmp/webp/gif）");
    } else if (m_buildDone >= m_buildSent) {
        m_building = false;
        m_scanFinished = false;
        finishBuild(QString("建库完成：共 %1 张图片").arg(m_buildSent));
    }
}

void Backend::finishBuild(const QString &msg) {
    m_buildMessage = msg;
    emit buildChanged();
    m_toastTimer.start(4500);   // 结束提示显示 4.5 秒后自动隐藏
}


Backend::Backend(QObject *parent, PipeChannel *channel,
                 std::vector<std::string> &paths, std::vector<std::vector<float>> &bins)
    : QObject(parent)
    , m_settings("appfile", "appfile")
    , m_channel(channel)
    , m_path(paths)
    , m_bin(bins)
{
    m_text = QStringLiteral("Python未连接");
    // 启动时读回上次保存的图片目录和阈值，没存过就用默认值
    m_imageDir = m_settings.value("imageDir").toString();
    m_imageDir.replace('\\', '/');
    while (m_imageDir.size() > 1 && m_imageDir.endsWith('/'))
        m_imageDir.chop(1);
    intext = m_imageDir;   // 重启后不重新扫描也能直接搜索旧库
    bool ok = false;
    const double t = m_settings.value("threshold", 0.01).toDouble(&ok);
    m_threshold = ok ? qBound(0.0, t, 1.0) : 0.01;
    // 建库结束提示到点自动隐藏
    m_toastTimer.setSingleShot(true);
    connect(&m_toastTimer, &QTimer::timeout, this, [this]() {
        if (!m_building && !m_buildMessage.isEmpty()) {
            m_buildMessage.clear();
            emit buildChanged();
        }
    });
}

void Backend::setImageDir(const QString &dir)
{
    QString d = dir;
    if (d.startsWith("file:", Qt::CaseInsensitive))          // 文件夹对话框给的是 file:// URL
        d = QUrl(d).toLocalFile();
    d.replace('\\', '/');
    while (d.size() > 1 && d.endsWith('/'))
        d.chop(1);
    if (d == m_imageDir)
        return;
    m_imageDir = d;
    intext = d;
    m_settings.setValue("imageDir", d);
    m_settings.sync();
    emit imageDirChanged();
    if (!libraryExists())      // 新目录没有库，通知界面弹窗询问是否建库
        emit libraryMissing();
}

void Backend::setThreshold(double t)
{
    t = qBound(0.0, t, 1.0);
    if (qAbs(t - m_threshold) < 1e-9)
        return;
    m_threshold = t;
    m_settings.setValue("threshold", t);
    m_settings.sync();
    emit thresholdChanged();
}

QString Backend::localFileUrl(const QString &path) const
{
    return path.isEmpty() ? QString() : QUrl::fromLocalFile(path).toString();
}

QString Backend::text() const
{
    return m_text;
}

void Backend::setText(const QString &t)
{
    if (t != m_text) {
        m_text = t;
        emit textChanged();
    }
}

void Backend::findText(const QString &text)
{
    if (!m_channel)
        return;
    if (text.trimmed().isEmpty()) {
        setText("请输入查询文字");
        return;
    }
    if (!m_channel->connected) {
        setText("模型未连接，请点击“重连模型”");
        return;
    }
    std::string pkt;
    pkt.push_back('\x02');
    const std::string utf8 = text.toUtf8().toStdString();
    pkt+=utf8;

    if (!m_channel->send(pkt)) {
        setText("发送失败（Python 未连接）");   // 没连时友好提示，而不是卡住
    }
}

void Backend::saveVec(const std::string &msg) {
    size_t n =msg.size()/sizeof(float);
    m_vec.resize(n);
    std::memcpy(m_vec.data(), msg.data(), n * sizeof(float));
}

void Backend::saveToFile(const std::string &msg){
    // u8path：目录带中文时 std::ofstream 不能直接吃 UTF-8 窄字符串
    std::ofstream out(std::filesystem::u8path((intext + "/vector.bin").toStdString()),
                      std::ios::binary | std::ios::app);
    out.write(msg.data(), msg.size());
}

void Backend::saveToPath(const std::string &path){
    std::ofstream out(std::filesystem::u8path((intext + "/path.json").toStdString()),
                      std::ios::app);
    out.write(path.data(),path.size());
    out.write("\n",1);
}

void Backend::fx(const std::string &msg){
    if (msg.empty())
        return;

    if (msg[0] == '\x01') {
        saveToFile(msg.substr(1));   // 图片向量：去掉协议头，存库
        // 每收到一张图片的向量就在主线程累加进度（fx 跑在管道读线程，不能直接碰界面状态）
        QMetaObject::invokeMethod(this, [this]() {
            if (!m_building)
                return;
            ++m_buildDone;
            m_buildMessage = QString("正在建库… 已发现 %1 张，已完成 %2 张").arg(m_buildSent).arg(m_buildDone);
            emit buildChanged();
            checkBuildDone();
        }, Qt::QueuedConnection);
    } else if (msg[0] == '\x02') {
        // 查询向量：Python 的 doc() 现在也带 \x02 协议头，去掉再解析
        // （以前靠“首字节不是 0x01 就当查询”，float 首字节偶尔正好是 0x01，
        //   会把查询向量当图片向量写进库，导致路径数和向量数对不上、彻底搜不到）
        size_t n = (msg.size() - 1) / sizeof(float);
        std::vector<float> query(n);
        std::memcpy(query.data(), msg.data() + 1, n * sizeof(float));

        auto *ft = new findThread(m_path, m_bin, intext.toStdString(), query, (float)m_threshold);
        connect(ft, &findThread::searchDone, this, &Backend::onSearchDone);
        connect(ft, &QThread::finished, ft, &QObject::deleteLater);
        ft->start();
    }
}

void Backend::onSearchDone(const QStringList &paths, const QVariantList &scores) {
    m_resultPaths = paths;
    m_resultScores = scores;
    emit resultsChanged();
}










