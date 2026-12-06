#ifndef RNIS_NATIVE_HPP
#define RNIS_NATIVE_HPP

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <unordered_map>
#include <utility>
#include <vector>

#if defined(__aarch64__) && !defined(RNIS_DISABLE_SIMD)
#include <arm_neon.h>
#elif defined(__SSE2__) && !defined(RNIS_DISABLE_SIMD)
#include <emmintrin.h>
#endif

namespace rnis {
using Key = std::int64_t;
using Wide = unsigned __int128;

inline const char *simd_backend() {
#if defined(__aarch64__) && !defined(RNIS_DISABLE_SIMD)
    return "NEON-128";
#elif defined(__SSE2__) && !defined(RNIS_DISABLE_SIMD)
    return "SSE2-128";
#else
    return "scalar-fallback";
#endif
}

inline std::size_t scalar_find(const Key *keys, std::size_t length, Key key) {
    for (std::size_t i = 0; i < length; ++i)
        if (keys[i] == key)
            return i;
    return length;
}

inline std::size_t simd_find(const Key *keys, std::size_t length, Key key) {
    std::size_t i = 0;
#if defined(__aarch64__) && !defined(RNIS_DISABLE_SIMD)
    const auto needle = vdupq_n_s64(key);
    for (; i + 1 < length; i += 2) {
        const auto equal = vceqq_s64(vld1q_s64(keys + i), needle);
        if (vgetq_lane_u64(equal, 0))
            return i;
        if (vgetq_lane_u64(equal, 1))
            return i + 1;
    }
#elif defined(__SSE2__) && !defined(RNIS_DISABLE_SIMD)
    const auto needle = _mm_set1_epi64x(key);
    for (; i + 1 < length; i += 2) {
        const auto equal =
            _mm_cmpeq_epi32(_mm_loadu_si128(reinterpret_cast<const __m128i *>(keys + i)), needle);
        const auto mask = _mm_movemask_epi8(equal);
        if ((mask & 0xff) == 0xff)
            return i;
        if ((mask & 0xff00) == 0xff00)
            return i + 1;
    }
#endif
    for (; i < length; ++i)
        if (keys[i] == key)
            return i;
    return length;
}

inline bool binary_contains(const std::vector<Key> &keys, Key key) {
    return std::binary_search(keys.begin(), keys.end(), key);
}

inline std::uint64_t distance(Key key, Key lo) {
    return static_cast<std::uint64_t>(key) - static_cast<std::uint64_t>(lo);
}

inline bool interpolation_contains(const std::vector<Key> &keys, Key key) {
    if (keys.empty())
        return false;
    std::size_t lo = 0, hi = keys.size() - 1;
    while (lo <= hi && keys[lo] <= key && key <= keys[hi]) {
        if (keys[lo] == keys[hi])
            return keys[lo] == key;
        const auto pos = lo + static_cast<std::size_t>(static_cast<Wide>(distance(key, keys[lo])) *
                                                       (hi - lo) / distance(keys[hi], keys[lo]));
        if (keys[pos] == key)
            return true;
        if (keys[pos] < key)
            lo = pos + 1;
        else {
            if (pos == 0)
                return false;
            hi = pos - 1;
        }
    }
    return false;
}

struct Config {
    double alpha = 1.0;
    std::uint32_t max_depth = 32;
    std::uint32_t max_buckets = 65536;
};
enum class Kind : std::uint8_t { Leaf, Partition, Fallback };
enum class FallbackMode { Binary, ScalarSmall, SimdSmall };
struct Node {
    Key lo = 0, hi = 0;
    std::uint64_t count = 0;
    std::size_t offset = 0, length = 0;
    Kind kind = Kind::Leaf;
};
struct SearchResult {
    std::uint64_t count;
    std::uint32_t steps;
};
struct Stats {
    std::size_t nodes = 0, slots = 0, empty = 0, leaves = 0, fallbacks = 0, depth = 0;
    std::size_t small_fallbacks = 0;
};

class Index {
    using Pair = std::pair<Key, std::uint64_t>;
    static constexpr auto absent = std::numeric_limits<std::uint32_t>::max();
    Config config_;
    std::vector<Node> nodes_;
    std::vector<std::uint32_t> children_;
    std::vector<Key> fallback_keys_;
    std::vector<std::uint64_t> fallback_counts_;
    std::uint32_t root_ = absent;
    Stats stats_;

    std::uint32_t build(std::vector<Pair> pairs, std::uint32_t depth) {
        if (pairs.empty())
            return absent;
        if (nodes_.size() >= absent)
            throw std::length_error("Too many native nodes");
        const auto id = static_cast<std::uint32_t>(nodes_.size());
        nodes_.emplace_back();
        stats_.depth = std::max(stats_.depth, static_cast<std::size_t>(depth));
        if (pairs.size() == 1) {
            nodes_[id] = Node{pairs[0].first, pairs[0].first, pairs[0].second, 0, 0, Kind::Leaf};
            ++stats_.leaves;
            return id;
        }
        if (depth >= config_.max_depth) {
            std::sort(pairs.begin(), pairs.end());
            const auto offset = fallback_keys_.size();
            for (const auto &pair : pairs) {
                fallback_keys_.push_back(pair.first);
                fallback_counts_.push_back(pair.second);
            }
            nodes_[id] = Node{pairs.front().first, pairs.back().first, 0, offset,
                              pairs.size(),        Kind::Fallback};
            ++stats_.fallbacks;
            if (pairs.size() <= 16)
                ++stats_.small_fallbacks;
            return id;
        }
        Key lo = pairs.front().first, hi = lo;
        for (const auto &pair : pairs) {
            lo = std::min(lo, pair.first);
            hi = std::max(hi, pair.first);
        }
        const auto buckets = static_cast<std::uint32_t>(
            std::max(2.0, std::ceil(std::min(static_cast<double>(config_.max_buckets),
                                             config_.alpha * static_cast<double>(pairs.size())))));
        std::vector<std::vector<Pair>> groups(buckets);
        for (const auto &pair : pairs)
            groups[bucket(pair.first, lo, hi, buckets)].push_back(pair);
        const auto offset = children_.size();
        children_.resize(offset + buckets, absent);
        ++stats_.nodes;
        stats_.slots += buckets;
        for (std::size_t i = 0; i < groups.size(); ++i) {
            if (groups[i].empty())
                ++stats_.empty;
            const auto child = build(std::move(groups[i]), depth + 1);
            // Recursion may reallocate both vectors; keep indices, not references.
            children_[offset + i] = child;
        }
        nodes_[id] = Node{lo, hi, 0, offset, buckets, Kind::Partition};
        return id;
    }

  public:
    explicit Index(const std::vector<Key> &values, Config config = {}) : config_(config) {
        if (!std::isfinite(config.alpha) || config.alpha <= 0 || config.max_depth > 128 ||
            config.max_buckets < 2)
            throw std::invalid_argument("Invalid native configuration");
        std::unordered_map<Key, std::uint64_t> counts;
        for (Key key : values)
            ++counts[key];
        std::vector<Pair> pairs(counts.begin(), counts.end());
        root_ = build(std::move(pairs), 0);
    }

    static std::uint32_t bucket(Key key, Key lo, Key hi, std::uint32_t buckets) {
        const auto position = static_cast<Wide>(distance(key, lo)) * buckets / distance(hi, lo);
        return static_cast<std::uint32_t>(std::min(position, static_cast<Wide>(buckets - 1)));
    }

    SearchResult search(Key key, FallbackMode mode = FallbackMode::Binary) const {
        auto id = root_;
        std::uint32_t steps = 0;
        while (id != absent) {
            const auto &node = nodes_[id];
            if (node.kind == Kind::Partition) {
                if (key < node.lo || key > node.hi)
                    return {0, steps};
                id = children_[node.offset + bucket(key, node.lo, node.hi,
                                                    static_cast<std::uint32_t>(node.length))];
                ++steps;
            } else if (node.kind == Kind::Leaf)
                return {node.lo == key ? node.count : 0, steps};
            else {
                const auto *first = fallback_keys_.data() + node.offset;
                std::size_t pos;
                if (node.length <= 16 && mode != FallbackMode::Binary)
                    pos = mode == FallbackMode::SimdSmall ? simd_find(first, node.length, key)
                                                          : scalar_find(first, node.length, key);
                else
                    pos = static_cast<std::size_t>(
                        std::lower_bound(first, first + node.length, key) - first);
                return {pos < node.length && first[pos] == key ? fallback_counts_[node.offset + pos]
                                                               : 0,
                        steps};
            }
        }
        return {0, steps};
    }

    const Stats &stats() const { return stats_; }
    std::size_t node_records() const { return nodes_.size(); }
    std::size_t storage_bytes() const {
        return nodes_.capacity() * sizeof(Node) + children_.capacity() * sizeof(std::uint32_t) +
               fallback_keys_.capacity() * sizeof(Key) +
               fallback_counts_.capacity() * sizeof(std::uint64_t);
    }
    static std::size_t node_bytes() { return sizeof(Node); }
};
} // namespace rnis
#endif
