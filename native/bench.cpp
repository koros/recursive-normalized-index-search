#include "rnis.hpp"
#ifdef RNIS_TRACK_ALLOCATIONS
#include "alloc.hpp"
#endif
#ifdef RNIS_CALLGRIND
#include <valgrind/callgrind.h>
#endif

#include <array>
#include <chrono>
#include <iomanip>
#include <iostream>
#include <string>
#include <unordered_set>

using Clock = std::chrono::steady_clock;
using rnis::Key;
volatile std::uint64_t observed_hits = 0;
std::array<std::size_t, 3> measurement_order = {0, 1, 2};
[[maybe_unused]] const std::array<const char *, 3> names = {"hits", "out_of_range_misses",
                                                            "in_range_misses"};
struct Input {
    std::vector<Key> values;
    std::array<std::vector<Key>, 3> queries;
};

Input read_input() {
    Input input;
    auto read = [](std::vector<Key> &values) {
        std::size_t count;
        if (!(std::cin >> count) || count > 100000000)
            throw std::invalid_argument("Invalid input size");
        values.resize(count);
        for (auto &key : values)
            if (!(std::cin >> key))
                throw std::invalid_argument("Expected int64 key");
    };
    read(input.values);
    for (auto &keys : input.queries)
        read(keys);
    return input;
}

std::uint64_t elapsed(Clock::time_point start) {
    return static_cast<std::uint64_t>(
        std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - start).count());
}

void stats_json(const rnis::Index &index) {
    const auto &s = index.stats();
    std::cout << "{\"nodes\":" << s.nodes << ",\"slots\":" << s.slots << ",\"empty\":" << s.empty
              << ",\"leaves\":" << s.leaves << ",\"fallbacks\":" << s.fallbacks
              << ",\"depth\":" << s.depth << ",\"small_fallbacks\":" << s.small_fallbacks
              << ",\"node_records\":" << index.node_records()
              << ",\"node_bytes\":" << index.node_bytes()
              << ",\"capacity_bytes\":" << index.storage_bytes() << '}';
}
template <class T> void stats_json(const T &) { std::cout << "null"; }

std::uint64_t percentile(std::vector<std::uint64_t> samples, unsigned p) {
    std::sort(samples.begin(), samples.end());
    return samples[(samples.size() * p + 99) / 100 - 1];
}

template <class Build, class Lookup>
void measure(const Input &input, Build build, Lookup lookup, unsigned warmup) {
    for (unsigned pass = 0; pass < warmup; ++pass) {
        const auto index = build();
        for (const auto &keys : input.queries)
            for (Key key : keys)
                observed_hits += lookup(index, key);
    }
#ifdef RNIS_TRACK_ALLOCATIONS
    allocation::start();
    std::size_t retained, peak;
    {
        const auto index = build();
        retained = allocation::current;
        peak = allocation::peak;
    }
    allocation::stop();
    if (allocation::current != 0)
        throw std::runtime_error("Tracked index allocations escaped build scope");
    std::cout << "{\"retained_bytes\":" << retained << ",\"peak_bytes\":" << peak << '}';
#else
    const auto start = Clock::now();
    const auto index = build();
    const auto build_ns = elapsed(start);
    // Validate every lookup against the independent workload label outside timers.
    for (std::size_t kind = 0; kind < input.queries.size(); ++kind)
        for (Key key : input.queries[kind])
            if (lookup(index, key) != (kind == 0))
                throw std::runtime_error("Incorrect native query result");
#ifdef RNIS_CALLGRIND
    CALLGRIND_START_INSTRUMENTATION;
    // Simulated cache warmup with collection disabled by the invocation flags.
    for (const auto &keys : input.queries)
        for (Key key : keys)
            observed_hits += lookup(index, key);
    CALLGRIND_ZERO_STATS;
    CALLGRIND_TOGGLE_COLLECT;
    for (unsigned repeat = 0; repeat < 20; ++repeat)
        for (const auto &keys : input.queries)
            for (Key key : keys)
                observed_hits += lookup(index, key);
    CALLGRIND_TOGGLE_COLLECT;
    CALLGRIND_STOP_INSTRUMENTATION;
#endif
    std::cout << "{\"simd_backend\":\"" << rnis::simd_backend() << "\",\"build_ns\":" << build_ns
              << ",\"stats\":";
    stats_json(index);
    std::cout << ",\"native_clock\":{\"is_steady\":" << (Clock::is_steady ? "true" : "false")
              << ",\"period_num\":" << Clock::period::num
              << ",\"period_den\":" << Clock::period::den << "},\"lookups\":{";
    bool first_workload = true;
    for (const auto kind : measurement_order) {
        if (!first_workload)
            std::cout << ',';
        first_workload = false;
        std::cout << '"' << names[kind] << "\":";
        const auto &keys = input.queries[kind];
        if (keys.empty()) {
            std::cout << "{\"skipped\":\"workload has no representable query\"}";
            continue;
        }
        auto timer = Clock::now();
        std::uint64_t hits = 0;
        for (Key key : keys)
            hits += lookup(index, key);
        const auto batch_ns = elapsed(timer);
        observed_hits += hits;
        std::vector<std::uint64_t> samples;
        samples.reserve(keys.size());
        std::uint64_t sampled_hits = 0;
        for (Key key : keys) {
            timer = Clock::now();
            const auto found = lookup(index, key);
            const auto latency = elapsed(timer);
            sampled_hits += found;
            samples.push_back(latency);
        }
        observed_hits += sampled_hits;
        if (hits != (kind == 0 ? keys.size() : 0) || sampled_hits != hits)
            throw std::runtime_error("Timed result mismatch");
        std::cout << "{\"queries\":" << keys.size() << ",\"hits\":" << hits
                  << ",\"batch_ns\":" << batch_ns
                  << ",\"batch_ns_per_query\":" << static_cast<double>(batch_ns) / keys.size()
                  << ",\"latency_ns\":{\"p50\":" << percentile(samples, 50)
                  << ",\"p95\":" << percentile(samples, 95)
                  << ",\"p99\":" << percentile(samples, 99) << "},\"latency_samples_ns\":[";
        for (std::size_t i = 0; i < samples.size(); ++i) {
            if (i)
                std::cout << ',';
            std::cout << samples[i];
        }
        std::cout << "]}";
    }
    std::vector<std::uint64_t> overhead;
    for (unsigned i = 0; i < 1000; ++i) {
        const auto timer = Clock::now();
        overhead.push_back(elapsed(timer));
    }
    std::cout << "},\"timing_overhead_ns\":{\"p50\":" << percentile(overhead, 50)
              << ",\"p95\":" << percentile(overhead, 95) << ",\"p99\":" << percentile(overhead, 99)
              << "}}";
#endif
}

#ifndef RNIS_BENCH_NO_MAIN
int main(int argc, char **argv) {
    try {
        if (argc != 6 && argc != 7)
            throw std::invalid_argument(
                "Usage: bench ALGORITHM ALPHA DEPTH BUCKETS WARMUP < input");
        const std::string name = argv[1];
        if (argc == 7) {
            const std::string order = argv[6];
            auto sorted = order;
            std::sort(sorted.begin(), sorted.end());
            if (sorted != "012")
                throw std::invalid_argument("Invalid workload permutation");
            for (std::size_t i = 0; i < 3; ++i)
                measurement_order[i] = static_cast<std::size_t>(order[i] - '0');
        }
        const auto depth = std::stoll(argv[3]), buckets = std::stoll(argv[4]),
                   warmup = std::stoll(argv[5]);
        if (depth < 0 || depth > 128 || buckets < 2 ||
            buckets > std::numeric_limits<std::uint32_t>::max() || warmup < 1 || warmup > 1000)
            throw std::invalid_argument("Invalid benchmark configuration");
        const rnis::Config config{std::stod(argv[2]), static_cast<std::uint32_t>(depth),
                                  static_cast<std::uint32_t>(buckets)};
        // Validate the same config even for algorithms that do not use RNIS.
        const rnis::Index validation({}, config);
        const auto input = read_input();
        std::cout << std::setprecision(17);
        if (name == "rnis_binary" || name == "rnis_scalar_small" || name == "rnis_simd_small") {
            const auto mode = name == "rnis_binary"         ? rnis::FallbackMode::Binary
                              : name == "rnis_scalar_small" ? rnis::FallbackMode::ScalarSmall
                                                            : rnis::FallbackMode::SimdSmall;
            measure(
                input, [&] { return rnis::Index(input.values, config); },
                [=](const rnis::Index &index, Key key) {
                    return index.search(key, mode).count != 0;
                },
                static_cast<unsigned>(warmup));
        } else if (name == "hash_set") {
            measure(
                input,
                [&] { return std::unordered_set<Key>(input.values.begin(), input.values.end()); },
                [](const auto &index, Key key) { return index.find(key) != index.end(); },
                static_cast<unsigned>(warmup));
        } else {
            const auto build = [&] {
                auto keys = input.values;
                std::sort(keys.begin(), keys.end());
                return keys;
            };
            if (name == "sorted_binary")
                measure(input, build, rnis::binary_contains, static_cast<unsigned>(warmup));
            else if (name == "sorted_interpolation")
                measure(input, build, rnis::interpolation_contains, static_cast<unsigned>(warmup));
            else if (name == "sorted_scalar_scan")
                measure(
                    input, build,
                    [](const auto &keys, Key key) {
                        return rnis::scalar_find(keys.data(), keys.size(), key) != keys.size();
                    },
                    static_cast<unsigned>(warmup));
            else if (name == "sorted_simd_scan")
                measure(
                    input, build,
                    [](const auto &keys, Key key) {
                        return rnis::simd_find(keys.data(), keys.size(), key) != keys.size();
                    },
                    static_cast<unsigned>(warmup));
            else
                throw std::invalid_argument("Unknown native algorithm");
        }
        std::cout << '\n';
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}

#endif
