#include "rnis.hpp"
#include <iomanip>
#include <iostream>

int main() {
    try {
        std::size_t n, q;
        double alpha;
        std::uint32_t depth, buckets;
        if (!(std::cin >> n >> q >> alpha >> depth >> buckets) || n > 1000000 || q > 1000000)
            return 2;
        std::vector<rnis::Key> values(n);
        for (auto &key : values)
            if (!(std::cin >> key))
                return 2;
        rnis::Index index(values, {alpha, depth, buckets});
        for (std::size_t i = 0; i < q; ++i) {
            rnis::Key key;
            if (!(std::cin >> key))
                return 2;
            const auto result = index.search(key);
            std::cout << result.count << ' ' << result.steps << ' '
                      << index.search(key, rnis::FallbackMode::ScalarSmall).count << ' '
                      << index.search(key, rnis::FallbackMode::SimdSmall).count << '\n';
        }
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
