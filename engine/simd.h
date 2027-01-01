// Four floats at a time, with the vector types GCC and Clang share: NEON on the console, SSE on a PC.
#pragma once
#include <cstdint>
#include <cstring>
#if defined(__x86_64__)
#include <immintrin.h>
#endif

typedef float f4 __attribute__((vector_size(16)));
typedef int32_t i4 __attribute__((vector_size(16)));
typedef uint32_t u4 __attribute__((vector_size(16)));

static inline f4 splat(float x) { return f4{x, x, x, x}; }
static inline f4 to_float(i4 x) { return __builtin_convertvector(x, f4); }

// Numbers too small to hear are slow to calculate with: have the CPU take them as 0. Per thread.
static inline void flush_denormals() {
#if defined(__aarch64__)
  uint64_t r;
  __asm__ volatile("mrs %0, fpcr" : "=r"(r));
  __asm__ volatile("msr fpcr, %0" : : "r"(r | (1u << 24)));
#elif defined(__x86_64__)
  _mm_setcsr(_mm_getcsr() | 0x8040);
#endif
}
