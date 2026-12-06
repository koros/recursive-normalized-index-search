#ifndef RNIS_LEARNED_COMPARATORS_HPP
#define RNIS_LEARNED_COMPARATORS_HPP
#include "rnis.hpp"
#include <alex.h>
#include <pgm/pgm_index.hpp>
#include <iostream>

namespace learned {
constexpr rnis::Key key_limit = rnis::Key{1} << 52;
using Pair = std::pair<rnis::Key, std::uint64_t>;

inline void validate_key(rnis::Key key) {
    if (key < -key_limit || key > key_limit)
        throw std::invalid_argument("Learned comparison domain is [-2^52,2^52]");
}
inline std::vector<Pair> count_pairs(const std::vector<rnis::Key> &values) {
    std::unordered_map<rnis::Key, std::uint64_t> counts;
    for (auto key : values)
        ++counts[key];
    std::vector<Pair> pairs(counts.begin(), counts.end());
    std::sort(pairs.begin(), pairs.end());
    return pairs;
}

struct Bounds {
    rnis::Key lo = 0, hi = 0;
    bool empty = true;
    explicit Bounds(const std::vector<rnis::Key> &values) {
        if (!values.empty()) {
            empty = false;
            lo = hi = values.front();
            for (auto key : values) {
                validate_key(key);
                lo = std::min(lo, key);
                hi = std::max(hi, key);
            }
        }
    }
    bool contains(rnis::Key key) const { return !empty && lo <= key && key <= hi; }
};

struct SortedCounts : Bounds {
    std::vector<Pair> pairs;
    explicit SortedCounts(const std::vector<rnis::Key> &values)
        : Bounds(values), pairs(count_pairs(values)) {}
    std::uint64_t count(rnis::Key key) const {
        if (!contains(key))
            return 0;
        auto it =
            std::lower_bound(pairs.begin(), pairs.end(), key,
                             [](const Pair &pair, rnis::Key query) { return pair.first < query; });
        return it != pairs.end() && it->first == key ? it->second : 0;
    }
};
struct HashCounts : Bounds {
    std::unordered_map<rnis::Key, std::uint64_t> counts;
    explicit HashCounts(const std::vector<rnis::Key> &values) : Bounds(values) {
        for (auto key : values)
            ++counts[key];
    }
    std::uint64_t count(rnis::Key key) const {
        if (!contains(key))
            return 0;
        auto it = counts.find(key);
        return it == counts.end() ? 0 : it->second;
    }
};

struct RNISCounts : Bounds {
    rnis::Index index;
    RNISCounts(const std::vector<rnis::Key> &values, rnis::Config config = {})
        : Bounds(values), index(values, config) {}
    std::uint64_t count(rnis::Key key) const { return contains(key) ? index.search(key).count : 0; }
};
void stats_json(const RNISCounts &index);

template <std::size_t Epsilon> struct PGMCounts : Bounds {
    std::vector<rnis::Key> keys;
    std::vector<std::uint64_t> counts;
    pgm::PGMIndex<rnis::Key, Epsilon, 4> index;
    explicit PGMCounts(const std::vector<rnis::Key> &values) : Bounds(values) {
        auto pairs = count_pairs(values);
        keys.reserve(pairs.size());
        counts.reserve(pairs.size());
        for (const auto &pair : pairs) {
            keys.push_back(pair.first);
            counts.push_back(pair.second);
        }
        index = decltype(index)(keys);
    }
    std::uint64_t count(rnis::Key key) const {
        if (!contains(key))
            return 0;
        const auto range = index.search(key);
        const auto end = keys.begin() + range.hi;
        auto it = std::lower_bound(keys.begin() + range.lo, end, key);
        return it != end && *it == key ? counts[static_cast<std::size_t>(it - keys.begin())] : 0;
    }
};

struct AlexCounts : Bounds {
    alex::Alex<rnis::Key, std::uint64_t, alex::AlexCompare, std::allocator<Pair>, false> index;
    explicit AlexCounts(const std::vector<rnis::Key> &values) : Bounds(values) {
        index.set_expected_insert_frac(0.0);
        auto pairs = count_pairs(values);
        if (pairs.size() > static_cast<std::size_t>(std::numeric_limits<int>::max()))
            throw std::length_error("ALEX bulk-load count exceeds int range");
        if (pairs.size() == 1)
            index.insert(pairs.front().first, pairs.front().second);
        else if (!pairs.empty())
            index.bulk_load(pairs.data(), static_cast<int>(pairs.size()));
    }
    std::uint64_t count(rnis::Key key) const {
        if (!contains(key))
            return 0;
        auto *payload = index.get_payload(key);
        return payload ? *payload : 0;
    }
};

template <std::size_t E> inline void stats_json(const PGMCounts<E> &index) {
    std::cout << "{\"epsilon\":" << E
              << ",\"epsilon_recursive\":4,\"unique_keys\":" << index.keys.size()
              << ",\"model_bytes_reported\":" << index.index.size_in_bytes()
              << ",\"model_height\":" << (index.keys.empty() ? 0 : index.index.height()) << '}';
}
inline void stats_json(const AlexCounts &index) {
    const auto &stats = index.index.get_stats();
    std::cout << "{\"unique_keys\":" << index.index.size()
              << ",\"data_nodes\":" << stats.num_data_nodes
              << ",\"model_nodes\":" << stats.num_model_nodes << '}';
}
} // namespace learned
#endif
