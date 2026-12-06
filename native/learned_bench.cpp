#include "learned.hpp"
#define RNIS_BENCH_NO_MAIN
#include "bench.cpp"

namespace learned {
void stats_json(const RNISCounts &index) { ::stats_json(index.index); }
} // namespace learned

int main(int argc, char **argv) {
    try {
        if (argc != 7)
            throw std::invalid_argument("Expected algorithm, alpha, depth, buckets, warmup, order");
        const std::string name = argv[1];
        auto order = std::string(argv[6]);
        auto sorted = order;
        std::sort(sorted.begin(), sorted.end());
        if (sorted != "012")
            throw std::invalid_argument("Invalid workload order");
        for (unsigned i = 0; i < 3; ++i)
            measurement_order[i] = static_cast<std::size_t>(order[i] - '0');
        const auto depth = std::stoll(argv[3]), buckets = std::stoll(argv[4]),
                   warmup = std::stoll(argv[5]);
        if (depth < 0 || depth > 128 || buckets < 2 ||
            buckets > std::numeric_limits<std::uint32_t>::max() || warmup < 1 || warmup > 1000)
            throw std::invalid_argument("Invalid experiment configuration");
        const rnis::Config config{std::stod(argv[2]), static_cast<std::uint32_t>(depth),
                                  static_cast<std::uint32_t>(buckets)};
        const rnis::Index validation({}, config);
        const auto input = read_input();
        for (auto key : input.values)
            learned::validate_key(key);
        for (const auto &queries : input.queries)
            for (auto key : queries)
                learned::validate_key(key);
        const auto lookup = [](const auto &index, Key key) { return index.count(key) != 0; };
        std::cout << std::setprecision(17);
        if (name == "rnis_counts")
            measure(
                input, [&] { return learned::RNISCounts(input.values, config); }, lookup,
                static_cast<unsigned>(warmup));
        else if (name == "pgm16_adapted")
            measure(
                input, [&] { return learned::PGMCounts<16>(input.values); }, lookup,
                static_cast<unsigned>(warmup));
        else if (name == "pgm64_adapted")
            measure(
                input, [&] { return learned::PGMCounts<64>(input.values); }, lookup,
                static_cast<unsigned>(warmup));
        else if (name == "alex_portable")
            measure(
                input, [&] { return learned::AlexCounts(input.values); }, lookup,
                static_cast<unsigned>(warmup));
        else if (name == "sorted_counts")
            measure(
                input, [&] { return learned::SortedCounts(input.values); }, lookup,
                static_cast<unsigned>(warmup));
        else if (name == "hash_counts")
            measure(
                input, [&] { return learned::HashCounts(input.values); }, lookup,
                static_cast<unsigned>(warmup));
        else
            throw std::invalid_argument("Unknown learned experiment algorithm");
        std::cout << '\n';
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
