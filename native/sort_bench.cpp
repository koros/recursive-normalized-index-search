#ifdef RNIS_TRACK_ALLOCATIONS
#include "alloc.hpp"
#endif
#ifdef RNIS_CALLGRIND
#include <valgrind/callgrind.h>
#endif
#include "rnis_sort.hpp"
#include <chrono>
#include <iostream>
std::size_t read_size() {
    std::string token;
    if (!(std::cin >> token) || token.empty() ||
        !std::all_of(token.begin(), token.end(), [](char c) { return c >= '0' && c <= '9'; }))
        throw std::invalid_argument("invalid size");
    auto value = std::stoull(token);
    if (value > std::numeric_limits<std::size_t>::max())
        throw std::invalid_argument("size out of range");
    return static_cast<std::size_t>(value);
}
int main(int argc, char **argv) {
    using namespace rnis_sorting;
    try {
        if (argc != 3 && argc != 4)
            throw std::invalid_argument("algorithm and mode required");
        std::string name = argv[1], mode = argv[2];
        if (mode != "probe" && mode != "measure")
            throw std::invalid_argument("invalid mode");
        Config config;
        auto n = read_size();
        if (!(std::cin >> config.alpha) || n > 1000000)
            throw std::invalid_argument("invalid input header");
        config.max_depth = read_size();
        config.min_partition = read_size();
        config.max_buckets = read_size();
        config.max_slots = read_size();
        config.max_items = read_size();
        config.validate();
        std::vector<Record> input(n);
        for (std::size_t i = 0; i < n; ++i) {
            if (!(std::cin >> input[i].key))
                throw std::invalid_argument("invalid int64 key");
            input[i].payload = i;
        }
        auto expected = input;
        std::stable_sort(expected.begin(), expected.end(), less);
        Metrics metrics;
        auto warmup = argc == 4 ? std::stoul(argv[3]) : 0;
        if (warmup > 100)
            throw std::invalid_argument("warmup too large");
        for (std::size_t i = 0; i < warmup; ++i) {
            auto warmed = run(name, input, config);
            if (warmed.size() != input.size())
                throw std::runtime_error("warmup size");
        }
#ifdef RNIS_TRACK_ALLOCATIONS
        allocation::start();
#endif
        auto before = std::chrono::steady_clock::now();
#ifdef RNIS_CALLGRIND
        CALLGRIND_START_INSTRUMENTATION;
        CALLGRIND_ZERO_STATS;
#endif
        auto output = run(name, input, config, mode == "probe" ? &metrics : nullptr);
#ifdef RNIS_CALLGRIND
        CALLGRIND_STOP_INSTRUMENTATION;
#endif
        auto after = std::chrono::steady_clock::now();
#ifdef RNIS_TRACK_ALLOCATIONS
        allocation::stop();
        auto peak = allocation::peak, retained = allocation::current;
#else
        std::size_t peak = 0, retained = 0;
#endif
        if (name == "std_sort") {
            if (!std::is_sorted(output.begin(), output.end(), less))
                throw std::runtime_error("order");
            auto identity = output;
            std::sort(identity.begin(), identity.end(),
                      [](auto a, auto b) { return a.payload < b.payload; });
            if (identity != input)
                throw std::runtime_error("permutation");
        } else if (output != expected)
            throw std::runtime_error("stable oracle");
        if (mode == "probe") {
            std::cout << metrics.partitions << ' ' << metrics.slots << ' '
                      << metrics.index_calculations << ' ' << metrics.fallback_items << ' '
                      << metrics.max_depth << '\n';
            for (const auto &r : output)
                std::cout << r.key << ' ' << r.payload << '\n';
        } else {
            std::cout
                << std::chrono::duration_cast<std::chrono::nanoseconds>(after - before).count()
                << ' ' << peak << ' ' << retained << '\n';
        }
        return 0;
    } catch (const Limit &error) {
        std::cerr << error.what() << '\n';
        return 3;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 2;
    }
}
