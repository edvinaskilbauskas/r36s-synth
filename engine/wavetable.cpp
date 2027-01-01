#include "wavetable.h"
#include <cmath>
#include <complex>
#include <vector>
#include "synth.h"

int16_t waves[TABLES][FRAMES][MIPS][SIZE + 2];
int16_t sine[SIZE + 2];

typedef std::complex<float> cf;
static cf turn[SIZE / 2];

static void fft(std::vector<cf> &a) {
  for (int i = 1, j = 0; i < SIZE; i++) {
    int bit = SIZE >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) std::swap(a[i], a[j]);
  }
  for (int len = 2; len <= SIZE; len <<= 1)
    for (int i = 0; i < SIZE; i += len)
      for (int k = 0; k < len / 2; k++) {
        cf w = turn[k * (SIZE / len)], x = a[i + k], y = a[i + k + len / 2];
        cf z(y.real() * w.real() - y.imag() * w.imag(), y.real() * w.imag() + y.imag() * w.real());
        a[i + k] = x + z;
        a[i + k + len / 2] = x - z;
      }
}

// One wave of a table. at: 0 to 1 through the table, x: 0 to 1 through the wave.
static float shape(int table, float at, float x) {
  const float w = 2 * float(M_PI) * x;
  switch (table) {
    case 0: {                           // sine, triangle, saw, square
      float s = sinf(w), t = 1 - 4 * fabsf(x - 0.5f), saw = 1 - 2 * x, sq = x < 0.5f ? 1.f : -1.f;
      t = x < 0.25f ? 4 * x : x < 0.75f ? 2 - 4 * x : 4 * x - 4;
      float p = at * 3;
      return p < 1 ? s + (t - s) * p : p < 2 ? t + (saw - t) * (p - 1) : saw + (sq - saw) * (p - 2);
    }
    case 1: return x < 0.5f - 0.46f * at ? 1.f : -1.f;
    case 2: {                           // bursts at two formants that move through the vowels
      float f1 = 3 + 7 * sinf(at * float(M_PI)), f2 = 8 + 22 * at, fade = (1 - x) * (1 - x);
      return fade * (0.7f * sinf(w * f1) + 0.4f * sinf(w * f2) + 0.4f * sinf(w));
    }
    case 3: return sinf(w + 5 * at * sinf(w * 2) + 2.5f * at * at * sinf(w * 5));
    default: {                          // one overtone after another
      float top = 1 + at * 23, sum = 0;
      for (int h = 1; h <= 24; h++) {
        float near = 1 - fabsf(h - top) / 2.5f;
        if (near > 0 || h == 1) sum += sinf(w * h) * (h == 1 ? 0.6f : near);
      }
      return sum;
    }
  }
}

static void store(int16_t *to, const std::vector<cf> &a, float scale) {
  for (int i = 0; i < SIZE; i++) {
    float v = a[i].real() * scale;
    to[i] = int16_t(lrintf(v < -32767 ? -32767 : v > 32767 ? 32767 : v));
  }
  to[SIZE] = to[0];
  to[SIZE + 1] = to[1];
}

void make_waves() {
  for (int i = 0; i < SIZE / 2; i++) turn[i] = std::polar(1.f, -2 * float(M_PI) * i / SIZE);
  for (int i = 0; i < SIZE + 2; i++) sine[i] = int16_t(lrintf(20000 * sinf(2 * float(M_PI) * i / SIZE)));
  std::vector<cf> all(SIZE), some(SIZE);
  for (int t = 0; t < TABLES; t++)
    for (int f = 0; f < FRAMES; f++) {
      for (int i = 0; i < SIZE; i++) all[i] = shape(t, f / float(FRAMES - 1), (i + 0.5f) / SIZE);
      fft(all);
      float scale = 0;
      for (int m = 0; m < MIPS; m++) {
        int harmonics = (SIZE / 2 - 1) >> m;
        for (auto &c : some) c = 0;
        // Backwards through the same transform: turn the imaginary part around.
        for (int h = 1; h <= (harmonics > 0 ? harmonics : 1); h++) {
          some[h] = std::conj(all[h]);
          some[SIZE - h] = std::conj(all[SIZE - h]);
        }
        fft(some);
        if (m == 0) {                   // as loud as the others, and never past the limit
          float peak = 1e-9f, power = 1e-9f;
          for (auto &c : some) peak = fmaxf(peak, fabsf(c.real())), power += c.real() * c.real();
          scale = fminf(13000 / sqrtf(power / SIZE), 30000 / peak);
        }
        store(waves[t][f][m], some, scale);
      }
    }
}

int mip_for(float step) {
  // What passes half the sample rate comes back mirrored. Let it, as long as it lands above 18 kHz.
  const float limit = float(RATE - 18000) / RATE;
  int m = 0;
  while (m < MIPS - 1 && ((SIZE / 2 - 1) >> m) * step > limit) m++;
  return m;
}

void spectrum(const float *sound, int *bars) {
  std::vector<cf> a(SIZE);
  for (int i = 0; i < SIZE; i++) a[i] = sound[i] * (0.5f - 0.5f * cosf(2 * float(M_PI) * i / SIZE));
  fft(a);
  for (int b = 0; b < BARS; b++) {
    auto edge = [](int n) { return 30 * powf(600, n / float(BARS)) * SIZE / RATE; };
    float from = edge(b), to = edge(b + 1), most = 0;
    int first = int(from + 0.5f), last = int(to + 0.5f);
    for (int i = first; i <= (last > first ? last - 1 : first) && i < SIZE / 2; i++) most = fmaxf(most, std::abs(a[i]));
    float db = 20 * log10f(most / (SIZE / 4) + 1e-9f) + 1.5f * b / (BARS / 10.f);       // tilted, so that the top shows too
    bars[b] = db < -66 ? 0 : db > 0 ? 100 : int((db + 66) / 0.66f);
  }
}
