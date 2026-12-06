#include "learned.hpp"

int main() {
    try {
        std::size_t n, q;
        if (!(std::cin >> n >> q) || n > 1000000 || q > 1000000)
            return 2;
        std::vector<rnis::Key> values(n), queries(q);
        for (auto &key : values) {
            if (!(std::cin >> key))
                return 2;
            learned::validate_key(key);
        }
        for (auto &key : queries) {
            if (!(std::cin >> key))
                return 2;
            learned::validate_key(key);
        }
        learned::RNISCounts rnis(values);
        learned::PGMCounts<16> pgm16(values);
        learned::PGMCounts<64> pgm64(values);
        learned::AlexCounts alex(values);
        learned::SortedCounts sorted(values);
        learned::HashCounts hash(values);
        for (auto key : queries)
            std::cout << rnis.count(key) << ' ' << pgm16.count(key) << ' ' << pgm64.count(key)
                      << ' ' << alex.count(key) << ' ' << sorted.count(key) << ' '
                      << hash.count(key) << '\n';
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
