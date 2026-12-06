#ifndef RNIS_ALLOCATION_TRACKER_HPP
#define RNIS_ALLOCATION_TRACKER_HPP
#include <cstddef>
#include <cstdlib>
#include <limits>
#include <new>

namespace allocation {
inline bool active = false;
inline std::size_t current = 0, peak = 0;
struct alignas(std::max_align_t) Header {
    std::size_t size;
    bool tracked;
};
inline void start() {
    current = peak = 0;
    active = true;
}
inline void stop() { active = false; }
} // namespace allocation

[[gnu::noinline]] void *operator new(std::size_t bytes) {
    if (bytes > std::numeric_limits<std::size_t>::max() - sizeof(allocation::Header))
        throw std::bad_alloc();
    auto *header =
        static_cast<allocation::Header *>(std::malloc(sizeof(allocation::Header) + bytes));
    if (!header)
        throw std::bad_alloc();
    header->size = bytes;
    header->tracked = allocation::active;
    if (header->tracked) {
        allocation::current += bytes;
        if (allocation::current > allocation::peak)
            allocation::peak = allocation::current;
    }
    return header + 1;
}
[[gnu::noinline]] void operator delete(void *pointer) noexcept {
    if (!pointer)
        return;
    auto *header = static_cast<allocation::Header *>(pointer) - 1;
    if (header->tracked)
        allocation::current -= header->size;
    std::free(header);
}
[[gnu::noinline]] void *operator new[](std::size_t bytes) { return ::operator new(bytes); }
[[gnu::noinline]] void operator delete[](void *pointer) noexcept { ::operator delete(pointer); }
[[gnu::noinline]] void operator delete(void *pointer, std::size_t) noexcept {
    ::operator delete(pointer);
}
[[gnu::noinline]] void operator delete[](void *pointer, std::size_t) noexcept {
    ::operator delete(pointer);
}
#endif
