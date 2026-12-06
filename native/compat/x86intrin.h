#ifndef RNIS_PORTABLE_ALEX_BITMAP_INTRINSICS
#define RNIS_PORTABLE_ALEX_BITMAP_INTRINSICS

// ALEX uses only these three bitmap operations from x86intrin.h.
// Their zero semantics are explicit; no x86 instruction-set requirement is added.
inline int _mm_popcnt_u64(unsigned long long value) { return __builtin_popcountll(value); }
inline unsigned long long _lzcnt_u64(unsigned long long value) {
    return value ? static_cast<unsigned long long>(__builtin_clzll(value)) : 64;
}
inline unsigned long long _tzcnt_u64(unsigned long long value) {
    return value ? static_cast<unsigned long long>(__builtin_ctzll(value)) : 64;
}
#endif
