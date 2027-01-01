// The sound engine. No locks, no allocation and no system calls once it runs, apart from waking its threads.
#pragma once
#include <atomic>
#include <semaphore.h>
#include <thread>
#include <vector>
#include "params.h"
#include "simd.h"

constexpr int RATE = 44100;
constexpr int BLOCK = 32;               // samples between two looks at envelopes and LFOs
constexpr int MAX_PERIOD = 2048;
constexpr int VOICES = 32;
constexpr int UNISON = 7;

struct Event { uint8_t status, a, b; };     // a MIDI message of a voice: what the audio thread reads

// From one thread to one other.
template <int N> struct Queue {
  Event items[N];
  std::atomic<unsigned> in{0}, out{0};
  bool push(Event e) {
    unsigned i = in.load(std::memory_order_relaxed);
    if (i - out.load(std::memory_order_acquire) >= N) return false;
    items[i % N] = e;
    in.store(i + 1, std::memory_order_release);
    return true;
  }
  bool pop(Event &e) {
    unsigned o = out.load(std::memory_order_relaxed);
    if (o == in.load(std::memory_order_acquire)) return false;
    e = items[o % N];
    out.store(o + 1, std::memory_order_release);
    return true;
  }
};

struct Envelope {
  enum Stage { OFF, ATTACK, DECAY, RELEASE } stage = OFF;
  float value = 0;
  void next(float attack_step, float decay, float sustain, float release);
};

struct Oscillator { uint32_t phase[UNISON]; float left = 0, right = 0; };     // and how loud it was a block ago

struct Voice {
  int note = -1;
  bool held = false, pedal = false;     // the key is down; only the pedal keeps it
  unsigned age = 0;
  float velocity = 0, hit = 0, pitch = 0, gain = 0, cutoff = 0, sub_gain = 0, noise_gain = 0;
  struct { float phase, value; uint32_t turn; } lfo[2] = {};
  float now[TARGET_COUNT] = {};         // the knobs as they are for this voice, 0 to 1, modulation and all
  Envelope env1, env2;
  Oscillator osc1, osc2;
  uint32_t sub = 0, noise = 1;
  f4 s1, s2, half;                      // the filter's memory
  f4 a1, a2, a3;
  bool filter_fresh = true;
  bool active() const { return env1.stage != Envelope::OFF; }
};

class Synth {
 public:
  explicit Synth(int helpers);          // threads besides the one that calls render()
  ~Synth();
  void render(float *left, float *right, int frames);   // frames: a multiple of BLOCK, MAX_PERIOD at most
  void set(int param, float value);     // from any thread; kept within its limits
  float get(int param) const { return params[param].load(std::memory_order_relaxed); }
  void midi(const Event &e);            // only from the thread that calls render()
  int active() const;
  void connect(int slot, int source, int target, float amount);        // from any thread; amount 0: not at all
  std::atomic<uint64_t> touched{0};     // settings that MIDI changed, a bit for each
  int polyphony = 16;
  Queue<1024> from_midi, from_screen;

  // What the newest voice does, for the screen.
  struct Live {
    std::atomic<int> stage[2];
    std::atomic<float> env[2], phase[2], lfo[2], now[TARGET_COUNT], hz;
  } live{};
  static constexpr int HEARD = 8192;
  std::atomic<float> heard[HEARD];      // the latest sound, left and right together, as a ring
  std::atomic<unsigned> heard_at{0};

 private:
  struct alignas(64) Buffer { f4 left[MAX_PERIOD / 4], right[MAX_PERIOD / 4]; };
  struct Now;                           // the settings, worked out once for each period
  void on(int note, int velocity);
  void off(int note);
  void work(int who);
  void voice(Voice &v, Buffer &out);
  void helper();

  std::atomic<float> params[PARAM_COUNT];
  std::atomic<uint64_t> slots[SLOTS];
  float smooth[TARGET_COUNT], macro[4];
  bool fresh = true;
  Voice voices[VOICES];
  Now *now;
  std::vector<Buffer> buffers;
  std::vector<std::thread> threads;
  Voice *todo[VOICES];
  int todo_count = 0, blocks = 0;
  std::atomic<int> next{0}, slot{0};
  std::atomic<bool> quit{false};
  sem_t wake, done;
  unsigned clock = 0;
  float bend = 0, last_pitch = -1, level = -1;
  struct { float phase; uint32_t turn; } lfo[2] = {};
  bool pedal = false;
};
