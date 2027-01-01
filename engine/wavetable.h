// Wavetables, each in versions with fewer and fewer overtones, so that high notes do not alias.
#pragma once
#include <cstdint>
constexpr int TABLES = 5, FRAMES = 16, MIPS = 11, SIZE_BITS = 11, SIZE = 1 << SIZE_BITS;
// One more sample than SIZE, so that reading between two never has to wrap. 16 bit: half the cache of floats.
extern int16_t waves[TABLES][FRAMES][MIPS][SIZE + 2];
extern int16_t sine[SIZE + 2];
constexpr float WAVE_SCALE = 1.0f / 20000;
void make_waves();
constexpr int BARS = 48;
void spectrum(const float *sound, int *bars);   // SIZE samples to bars from 30 Hz to 18 kHz, each 0 to 100
int mip_for(float step);                // step: of a wave, per sample
