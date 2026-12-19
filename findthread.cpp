#include "findthread.h"
#include <cmath>
#include <algorithm>
#include <filesystem>

findThread::findThread(std::vector<std::string> &paths, std::vector<std::vector<float>> &bins,
                       const std::string &dir, const std::vector<float> &query, float threshold)
    : path(paths)
    , bin(bins)
    , m_dir(dir)
    , m_query(query)
    , m_threshold(threshold)
{
}

// 读 vector.bin：把连续的 float 按维度切成 N 个向量（N = 图片数）
bool findThread::readbin() {
    // u8path：目录里有中文时 std::ifstream 直接传 UTF-8 会打不开
    std::ifstream in(std::filesystem::u8path(m_dir + "/vector.bin"), std::ios::binary);
    if (!in.is_open() || m_query.empty())
        return false;

    in.seekg(0, std::ios::end);
    std::streamsize size = in.tellg();
    in.seekg(0, std::ios::beg);

    size_t total = (size_t)size / sizeof(float);
    if (total == 0)
        return false;

    // 维度以查询向量为准（Python 返回的向量维度固定），不依赖 path.size()
    size_t dim = m_query.size();
    size_t count = total / dim;        // 末尾写坏的半截向量直接忽略
    count = std::min(count, path.size());   // 向量数和路径数以少的为准，多出来的脏数据丢掉
    if (count == 0)
        return false;

    std::vector<float> flat(count * dim);
    in.read(reinterpret_cast<char *>(flat.data()), (std::streamsize)(count * dim * sizeof(float)));
    if (in.gcount() != (std::streamsize)(count * dim * sizeof(float)))
        return false;

    bin.clear();
    bin.resize(count);
    for (size_t i = 0; i < count; ++i)
        bin[i].assign(flat.begin() + i * dim, flat.begin() + (i + 1) * dim);

    return true;
}

// 读 path.json：每行一个图片路径
bool findThread::readpath() {
    std::ifstream in(std::filesystem::u8path(m_dir + "/path.json"));
    if (!in.is_open())
        return false;

    path.clear();                      // 每次搜索都要重新读，不能在上一次的结果后面继续追加
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty())
            continue;
        // 旧库可能把同一路径连续写了两遍（scan 里曾经重复调用 saveToPath），这里顺手去重
        if (!path.empty() && path.back() == line)
            continue;
        path.push_back(line);
    }
    return true;
}

// 余弦相似度：查询向量和库里每个向量比，返回所有 score > threshold 的 (索引, 分数)
std::vector<std::pair<size_t, float>> findThread::calculate() {
    std::vector<std::pair<size_t, float>> results;
    if (bin.empty() || m_query.empty())
        return results;

    const size_t dim = m_query.size();

    for (size_t i = 0; i < bin.size(); ++i) {
        if (bin[i].size() != dim)
            continue;                          // 维度不一致，跳过

        float dot = 0.0f, qn = 0.0f, bn = 0.0f;
        for (size_t j = 0; j < dim; ++j) {
            dot += m_query[j] * bin[i][j];
            qn  += m_query[j] * m_query[j];
            bn  += bin[i][j] * bin[i][j];
        }
        float score = dot / (std::sqrt(qn) * std::sqrt(bn));   // 余弦相似度

        if (score > m_threshold)               // 大于阈值才符合
            results.emplace_back(i, score);
    }
    return results;
}

void findThread::run() {
    if (!readpath()) return;   // 先读路径，readbin 要用 path.size()
    if (!readbin())  return;

    // 相似度从高到低排，最像的排最前面（阈值 0.01 会有很多结果，不排序不好看）
    auto hits = calculate();
    std::sort(hits.begin(), hits.end(),
              [](const std::pair<size_t, float> &a, const std::pair<size_t, float> &b) {
                  return a.second > b.second;
              });

    QStringList paths;
    QVariantList scores;
    for (const auto &r : hits) {
        QString p = QString::fromStdString(path[r.first]);
        p.replace('\\', '/');                  // Windows 反斜杠转正斜杠，方便 QML 预览
        paths << p;
        scores << r.second;
    }
    emit searchDone(paths, scores);
}
