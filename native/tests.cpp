#include "rnis.hpp"

#include <iostream>
#include <map>
#include <random>
#include <stdexcept>

static void require(bool condition, const char *message) {
    if (!condition)
        throw std::runtime_error(message);
}

int main() {
    using namespace rnis;
    const auto minimum = std::numeric_limits<Key>::min();
    const auto maximum = std::numeric_limits<Key>::max();
    for (const auto &values :
         std::vector<std::vector<Key>>{{},
                                       {7},
                                       {7, 7, 7},
                                       {minimum, -1, 0, 1, maximum},
                                       {minimum, minimum, 0, maximum, maximum}}) {
        for (std::uint32_t depth : {0U, 1U, 32U, 128U}) {
            Index index(values, Config{1.0, depth, 2});
            std::map<Key, std::uint64_t> oracle;
            for (Key key : values)
                ++oracle[key];
            for (Key key :
                 std::vector<Key>{minimum, minimum + 1, -1, 0, 1, 7, maximum - 1, maximum}) {
                for (auto mode :
                     {FallbackMode::Binary, FallbackMode::ScalarSmall, FallbackMode::SimdSmall}) {
                    require(index.search(key, mode).count == oracle[key], "extreme/count mismatch");
                    require(index.search(key, mode).steps <= depth, "depth bound");
                }
            }
        }
    }
    for (auto config : {Config{0, 32, 2}, Config{-1, 32, 2},
                        Config{std::numeric_limits<double>::infinity(), 32, 2},
                        Config{std::numeric_limits<double>::quiet_NaN(), 32, 2}, Config{1, 129, 2},
                        Config{1, 32, 1}}) {
        bool rejected = false;
        try {
            Index index({}, config);
        } catch (const std::invalid_argument &) {
            rejected = true;
        }
        require(rejected, "invalid configuration accepted");
    }
    std::mt19937_64 rng(42);
    for (unsigned round = 0; round < 120; ++round) {
        std::vector<Key> values;
        std::map<Key, std::uint64_t> oracle;
        for (unsigned i = 0, n = static_cast<unsigned>(rng() % 150); i < n; ++i) {
            Key key = round % 2 ? static_cast<Key>(rng() % 101) - 50 : static_cast<Key>(rng());
            values.push_back(key);
            ++oracle[key];
        }
        for (auto config : {Config{.25, 0, 2}, Config{1, 1, 8}, Config{2, 32, 256}}) {
            Index index(values, config);
            auto queries = values;
            for (unsigned i = 0; i < 100; ++i)
                queries.push_back(static_cast<Key>(rng()));
            std::sort(values.begin(), values.end());
            for (Key key : queries) {
                for (auto mode :
                     {FallbackMode::Binary, FallbackMode::ScalarSmall, FallbackMode::SimdSmall})
                    require(index.search(key, mode).count == oracle[key], "random count mismatch");
                require(binary_contains(values, key) == (oracle[key] != 0), "binary mismatch");
                require(interpolation_contains(values, key) == (oracle[key] != 0),
                        "interpolation mismatch");
            }
        }
    }
    for (std::size_t n = 0; n < 40; ++n) {
        std::vector<Key> keys;
        for (std::size_t i = 0; i < n; ++i)
            keys.push_back(static_cast<Key>(i) * 2);
        Index fallback(keys, Config{1, 0, 2});
        for (Key key = -1; key < 82; ++key) {
            const auto expected = binary_contains(keys, key);
            require((scalar_find(keys.data(), keys.size(), key) != keys.size()) == expected,
                    "scalar scan mismatch");
            require((simd_find(keys.data(), keys.size(), key) != keys.size()) == expected,
                    "SIMD tail mismatch");
            require((fallback.search(key, FallbackMode::SimdSmall).count != 0) == expected,
                    "SIMD fallback mismatch");
        }
    }
    require(Index::bucket(minimum, minimum, maximum, 65536) == 0, "minimum routing");
    require(Index::bucket(maximum, minimum, maximum, 65536) == 65535, "maximum routing");
    std::cout << "Native oracle tests passed; SIMD backend: " << simd_backend() << '\n';
}
