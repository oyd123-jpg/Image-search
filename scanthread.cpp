// ScanThread.cpp
#include "scanthread.h"
#include "pipechannel.h"
#include "backend.h"

#include <filesystem>
#include <algorithm>
#include <cctype>

ScanThread::ScanThread(const std::string &dir, PipeChannel *channel, Backend *back, QObject *parent)
    : QThread(parent), m_dir(dir), m_channel(channel), m_back(back) {}

void ScanThread::run() {
    namespace fs = std::filesystem;
    try {
        // u8path：把 UTF-8 字符串转成 path，Windows 上中文路径才不会乱
        for (const auto &entry : fs::recursive_directory_iterator(fs::u8path(m_dir))) {
            if (!entry.is_regular_file())
                continue;

            std::string path = entry.path().u8string();          // 完整路径，UTF-8 编码
            std::string ext = entry.path().extension().u8string();
            std::transform(ext.begin(), ext.end(), ext.begin(),
                           [](unsigned char c) { return (char)std::tolower(c); });
            if (ext == ".png" || ext == ".jpg" || ext == ".jpeg"
                || ext == ".bmp" || ext == ".webp" || ext == ".gif") {
                if (m_channel->send(path)) {                     // 发成功才写路径，保证下标对齐
                    m_back->saveToPath(path);                    // 每张图只写一行，否则 path.json 会重复
                    emit pathSent();                             // 通知主线程更新建库进度
                }
            }
        }
    } catch (const std::exception &) {
        // 目录不存在或无法访问，忽略
    }
}
