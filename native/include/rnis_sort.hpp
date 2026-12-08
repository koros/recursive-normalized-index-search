#ifndef RNIS_SORT_HPP
#define RNIS_SORT_HPP
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <string>
#include <vector>

namespace rnis_sorting {
struct Record {
    std::int64_t key;
    std::uint64_t payload;
    bool operator==(const Record &other) const {
        return key == other.key && payload == other.payload;
    }
};
inline bool less(const Record &a, const Record &b) { return a.key < b.key; }
struct Config {
    bool hybrid = true;
    double alpha = 1;
    std::size_t max_depth = 32, min_partition = 32, max_buckets = 65536;
    std::size_t max_slots = 1000000, max_items = 1000000;
    void validate() const {
        if (!std::isfinite(alpha) || alpha <= 0 || max_buckets < 2 ||
            max_buckets > std::numeric_limits<std::uint32_t>::max())
            throw std::invalid_argument("invalid native sorting config");
    }
};
struct Metrics {
    std::size_t partitions = 0, slots = 0, index_calculations = 0;
    std::size_t fallback_items = 0, max_depth = 0;
};
struct Limit : std::runtime_error {
    using std::runtime_error::runtime_error;
};
inline std::uint64_t ordered(std::int64_t key) {
    return static_cast<std::uint64_t>(key) ^ (std::uint64_t{1} << 63);
}
inline std::size_t bucket(std::int64_t key, std::int64_t lo, std::int64_t hi, std::size_t count) {
    auto offset = ordered(key) - ordered(lo);
    auto span = ordered(hi) - ordered(lo);
    auto index = static_cast<std::size_t>(static_cast<unsigned __int128>(offset) * count / span);
    return std::min(index, count - 1);
}
// Input is borrowed and never modified, including on guard failure.
inline std::vector<Record> sort(const std::vector<Record> &input, const Config &config = {},
                                Metrics *metrics = nullptr) {
    config.validate();
    if (metrics)
        *metrics = {};
    if (input.size() > config.max_items)
        throw Limit("max_items");
    auto records = input;
    std::vector<Record> scratch;
    struct Region {
        std::size_t start, stop, depth;
    };
    std::vector<Region> stack{{0, records.size(), 0}};
    std::size_t slots = 0;
    while (!stack.empty()) {
        auto region = stack.back();
        stack.pop_back();
        auto start = region.start, stop = region.stop, depth = region.depth;
        if (metrics)
            metrics->max_depth = std::max(metrics->max_depth, depth);
        auto size = stop - start;
        if (size < 2)
            continue;
        auto first = records.begin() + start, last = records.begin() + stop;
        auto bounds = std::minmax_element(first, last, less);
        auto lo = bounds.first->key, hi = bounds.second->key;
        if (lo == hi)
            continue;
        std::string reason;
        std::size_t count = 0;
        if (depth >= config.max_depth)
            reason = "max_depth";
        else if (config.hybrid && size <= config.min_partition)
            reason = "small_partition";
        else {
            count = std::max<std::size_t>(
                2, static_cast<std::size_t>(std::ceil(
                       std::min(static_cast<double>(config.max_buckets), config.alpha * size))));
            if (count > config.max_slots - slots)
                reason = "bucket_budget";
        }
        if (!reason.empty()) {
            if (!config.hybrid)
                throw Limit(reason);
            std::stable_sort(first, last, less);
            if (metrics)
                metrics->fallback_items += size;
            continue;
        }
        if (scratch.empty())
            scratch.resize(records.size());
        std::vector<std::size_t> cursors(count, 0);
        for (auto i = start; i < stop; ++i)
            ++cursors[bucket(records[i].key, lo, hi, count)];
        auto offset = start;
        for (auto &cursor : cursors) {
            auto n = cursor;
            cursor = offset;
            offset += n;
        }
        for (auto i = start; i < stop; ++i)
            scratch[cursors[bucket(records[i].key, lo, hi, count)]++] = records[i];
        std::copy(scratch.begin() + start, scratch.begin() + stop, first);
        slots += count;
        if (metrics) {
            ++metrics->partitions;
            metrics->slots += count;
            metrics->index_calculations += 2 * size;
        }
        for (auto b = count; b-- > 0;) {
            auto a = b == 0 ? start : cursors[b - 1], z = cursors[b];
            if (z - a == 1 && metrics)
                metrics->max_depth = std::max(metrics->max_depth, depth + 1);
            if (z - a > 1)
                stack.push_back({a, z, depth + 1});
        }
    }
    return records;
}
inline std::vector<Record> merge_sort(const std::vector<Record> &input) {
    auto out = input;
    auto scratch = out;
    for (std::size_t width = 1; width < out.size();) {
        for (std::size_t a = 0; a < out.size(); a += 2 * width) {
            auto mid = std::min(a + width, out.size()), end = std::min(a + 2 * width, out.size());
            auto i = a, j = mid;
            for (auto k = a; k < end; ++k)
                scratch[k] = j == end || (i < mid && !less(out[j], out[i])) ? out[i++] : out[j++];
        }
        out.swap(scratch);
        if (width > out.size() / 2)
            break;
        width *= 2;
    }
    return out;
}
inline std::vector<Record> radix_sort(const std::vector<Record> &input) {
    auto out = input;
    std::vector<Record> scratch(out.size());
    for (unsigned shift = 0; shift < 64; shift += 8) {
        std::array<std::size_t, 256> cursors{};
        for (const auto &r : out)
            ++cursors[(ordered(r.key) >> shift) & 255];
        std::size_t offset = 0;
        for (auto &cursor : cursors) {
            auto n = cursor;
            cursor = offset;
            offset += n;
        }
        for (const auto &r : out)
            scratch[cursors[(ordered(r.key) >> shift) & 255]++] = r;
        out.swap(scratch);
    }
    return out;
}
inline std::vector<Record> run(const std::string &name, const std::vector<Record> &input,
                               Config config = {}, Metrics *metrics = nullptr) {
    if (name == "rnis_baseline" || name == "rnis_hybrid") {
        config.hybrid = name == "rnis_hybrid";
        return sort(input, config, metrics);
    }
    if (name == "merge")
        return merge_sort(input);
    if (name == "radix")
        return radix_sort(input);
    auto out = input;
    if (name == "std_stable_sort")
        std::stable_sort(out.begin(), out.end(), less);
    else if (name == "std_sort")
        std::sort(out.begin(), out.end(), less);
    else
        throw std::invalid_argument("unknown sorting algorithm");
    return out;
}
} // namespace rnis_sorting
#endif
