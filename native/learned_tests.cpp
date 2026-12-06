#include "learned.hpp"
#include <map>
#include <random>

static void require(bool condition, const char *message) {
    if (!condition)
        throw std::runtime_error(message);
}

template <class Index>
void check(const std::vector<rnis::Key> &values, const std::vector<rnis::Key> &queries) {
    Index index(values);
    std::map<rnis::Key, std::uint64_t> expected;
    for (auto key : values)
        ++expected[key];
    for (auto key : queries)
        require(index.count(key) == expected[key], "Learned count mismatch");
}
int main() {
    using rnis::Key;
    require(alex::extract_rightmost_one(std::uint64_t{1} << 63) == (std::uint64_t{1} << 63),
            "highest bitmap bit");
    std::mt19937_64 rng(42);
    for (unsigned round = 0; round < 150; ++round) {
        std::vector<Key> values, queries;
        const unsigned n = round < 3 ? round : static_cast<unsigned>(rng() % 1500);
        const Key shift = round % 3 == 0 ? 1700000000000LL : 0;
        for (unsigned i = 0; i < n; ++i)
            values.push_back(shift + static_cast<Key>(rng() % (round % 2 ? 20 : 100000)) - 10);
        queries = values;
        for (unsigned i = 0; i < 100; ++i)
            queries.push_back(shift + static_cast<Key>(rng() % 100000) - 10);
        queries.push_back(-learned::key_limit);
        queries.push_back(learned::key_limit);
        check<learned::RNISCounts>(values, queries);
        check<learned::PGMCounts<16>>(values, queries);
        check<learned::PGMCounts<64>>(values, queries);
        check<learned::AlexCounts>(values, queries);
        check<learned::SortedCounts>(values, queries);
        check<learned::HashCounts>(values, queries);
    }
    for (auto values : std::vector<std::vector<Key>>{{},
                                                     {0},
                                                     {5, 5, 5},
                                                     {-learned::key_limit, 0, learned::key_limit},
                                                     {-1, 0, 1, learned::key_limit}}) {
        auto queries = values;
        for (Key key : {-learned::key_limit, Key{-2}, Key{2}, learned::key_limit})
            queries.push_back(key);
        check<learned::RNISCounts>(values, queries);
        check<learned::PGMCounts<16>>(values, queries);
        check<learned::AlexCounts>(values, queries);
    }
    for (unsigned i = 0; i < 10000; ++i) {
        auto value = rng();
        if (i < 64)
            value = std::uint64_t{1} << i;
        if (i == 64)
            value = 0;
        unsigned pop = 0, leading = 0, trailing = 0;
        for (unsigned bit = 0; bit < 64; ++bit)
            pop += (value >> bit) & 1;
        while (leading < 64 && !(value & (std::uint64_t{1} << (63 - leading))))
            ++leading;
        while (trailing < 64 && !(value & (std::uint64_t{1} << trailing)))
            ++trailing;
        require(_mm_popcnt_u64(value) == static_cast<int>(pop), "popcount shim");
        require(_lzcnt_u64(value) == leading, "leading-zero shim");
        require(_tzcnt_u64(value) == trailing, "trailing-zero shim");
    }
    std::cout << "Pinned learned-index and bitmap oracle tests passed\n";
}
