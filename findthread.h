#pragma once
#include <QThread>
#include <QString>
#include <QStringList>
#include <QVariantList>
#include <vector>
#include <string>
#include <fstream>
#include <utility>

// findThread：后台线程，读回 path.json 和 vector.bin，用查询向量算余弦相似度，
// 把相似度大于阈值的图片（路径 + 分数）通过 searchDone 信号发出去。
class findThread : public QThread {
    Q_OBJECT
public:
    findThread(std::vector<std::string> &paths, std::vector<std::vector<float>> &bins,
               const std::string &dir, const std::vector<float> &query,
               float threshold = 0.01f);

    void run() override;

signals:
    void searchDone(const QStringList &paths, const QVariantList &scores);   // 结果：路径列表 + 相似度列表（下标对齐）

private:
    bool readpath();                 // 读 path.json：每行一个图片路径
    bool readbin();                  // 读 vector.bin：切成 N 个向量（二维）
    std::vector<std::pair<size_t, float>> calculate();   // 返回 (图片索引, 相似度) 列表

    std::vector<std::string> &path;  // 引用：外部传入的路径容器
    std::vector<std::vector<float>> &bin;   // 引用：外部传入的二维向量容器
    std::vector<float> m_query;      // 查询向量
    std::string m_dir;               // vector.bin / path.json 所在目录
    float m_threshold;               // 相似度阈值
};
