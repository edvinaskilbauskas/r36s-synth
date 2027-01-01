#include "synth.h"
#include <cmath>
#include "wavetable.h"

const ParamInfo PARAM[PARAM_COUNT] = {
#define X(id, page, label, lo, hi, def, cc, kind) {#id, page, label, lo, hi, def, cc, kind},
    PARAMS
#undef X
};

static inline float clamp(float x, float lo, float hi) { return x < lo ? lo : x > hi ? hi : x; }

struct OscNow { int wave, unison; float pos, left[UNISON], right[UNISON], detune[UNISON], ratio; };

struct Synth::Now {
  OscNow osc[2];
  float sub, sub_ratio, noise, glide, bend;
  int filter;
  float cutoff, reso, k1, k2, drive, env_cutoff, key_cutoff;
  float a1, d1, s1, r1, a2, d2, s2, r2, env2_pos1, env2_pos2;
  // What the LFOs add, for each block of the period.
  float pitch[MAX_PERIOD / BLOCK], cut[MAX_PERIOD / BLOCK], pos1[MAX_PERIOD / BLOCK], pos2[MAX_PERIOD / BLOCK], volume[MAX_PERIOD / BLOCK];
};

void Envelope::next(float attack_step, float decay, float sustain, float release) {
  switch (stage) {
    case OFF: return;
    case ATTACK:
      value += attack_step;
      if (value >= 1) value = 1, stage = DECAY;
      return;
    case DECAY: value = sustain + (value - sustain) * decay; return;
    case RELEASE:
      value *= release;
      if (value < 0.0001f) value = 0, stage = OFF;
  }
}

Synth::Synth(int helpers) : now(new Now()), buffers(helpers + 1) {
  for (int p = 0; p < PARAM_COUNT; p++) params[p] = PARAM[p].def;
  for (int v = 0; v < VOICES; v++) {
    voices[v].noise = 0x9E3779B9u * (v + 1);
    for (int u = 0; u < UNISON; u++) {          // unison voices that start together would sound like one
      voices[v].osc1.phase[u] = 0x9E3779B9u * (v * 16 + u);
      voices[v].osc2.phase[u] = 0x85EBCA6Bu * (v * 16 + u + 1);
    }
    voices[v].s1 = voices[v].s2 = voices[v].half = splat(0);
  }
  sem_init(&wake, 0, 0);
  sem_init(&done, 0, 0);
  for (int i = 0; i < helpers; i++) threads.emplace_back(&Synth::helper, this);
}

Synth::~Synth() {
  quit = true;
  for (size_t i = 0; i < threads.size(); i++) sem_post(&wake);
  for (auto &t : threads) t.join();
  sem_destroy(&wake);
  sem_destroy(&done);
  delete now;
}

void Synth::set(int p, float v) {
  if (p < 0 || p >= PARAM_COUNT || !(v == v)) return;
  params[p].store(clamp(v, PARAM[p].lo, PARAM[p].hi), std::memory_order_relaxed);
}

int Synth::active() const {
  int n = 0;
  for (auto &v : voices) n += v.active();
  return n;
}

// ---------------------------------------------------------------- notes
void Synth::on(int note, int velocity) {
  Voice *pick = nullptr;
  for (auto &v : voices) if (v.active() && v.note == note) { pick = &v; break; }        // the same key again
  if (!pick && active() < polyphony)
    for (auto &v : voices) if (!v.active()) { pick = &v; break; }
  if (!pick) {                          // all busy: one that fades out already, or else the oldest
    for (auto &v : voices) {
      if (!v.active()) continue;
      bool going = v.env1.stage == Envelope::RELEASE;
      bool best = pick && pick->env1.stage == Envelope::RELEASE;
      if (!pick || (going && !best) || (going == best && (going ? v.gain < pick->gain : int(v.age - pick->age) < 0))) pick = &v;
    }
  }
  if (!pick) return;
  Voice &v = *pick;
  if (!v.active()) {
    v.filter_fresh = true;
    v.cutoff = -1;
    v.gain = 0;
    v.env1.value = v.env2.value = 0;
  }
  v.pitch = last_pitch >= 0 && get(P_glide) > 0.001f ? last_pitch : note;
  last_pitch = note;
  v.note = note;
  v.held = true;
  v.pedal = false;
  v.age = ++clock;
  float sense = get(P_velocity);
  v.velocity = 1 - sense + sense * (velocity / 127.f) * (velocity / 127.f);
  v.env1.stage = v.env2.stage = Envelope::ATTACK;       // from where it is, so that nothing clicks
}

void Synth::off(int note) {
  for (auto &v : voices) {
    if (!v.active() || v.note != note || !v.held) continue;
    v.held = false;
    if (pedal) v.pedal = true;
    else v.env1.stage = v.env2.stage = Envelope::RELEASE;
  }
}

void Synth::midi(const Event &e) {
  switch (e.status & 0xF0) {
    case 0x90:
      if (e.b) { on(e.a & 127, e.b & 127); break; }
      [[fallthrough]];
    case 0x80: off(e.a & 127); break;
    case 0xE0: bend = clamp(((e.b << 7 | e.a) - 8192) / 8191.f, -1, 1); break;
    case 0xB0:
      if (e.a == 64) {
        pedal = e.b >= 64;
        if (!pedal)
          for (auto &v : voices)
            if (v.pedal) v.pedal = false, v.env1.stage = v.env2.stage = Envelope::RELEASE;
      } else if (e.a == 120 || e.a == 123) {
        pedal = false;
        bend = 0;
        for (auto &v : voices) {
          v.held = v.pedal = false;
          if (v.active()) v.env1.stage = v.env2.stage = Envelope::RELEASE;
          if (e.a == 120) v.env1.value = fminf(v.env1.value, 0.0002f);
        }
      } else {
        for (int p = 0; p < PARAM_COUNT; p++) {
          const ParamInfo &i = PARAM[p];
          if (i.cc != e.a) continue;
          float x = e.b / 127.f;
          set(p, i.kind[0] == 'e' ? i.lo * powf(i.hi / i.lo, x) : i.lo + (i.hi - i.lo) * x);
        }
      }
  }
}

// ---------------------------------------------------------------- the inner loops
// Adds one oscillator voice to a block. Two waves of the table, blended by mix.
template <bool TWO>
static inline void wave(const int16_t *a, const int16_t *b, float mix, uint32_t &phase, uint32_t step,
                        float left, float right, f4 *__restrict l, f4 *__restrict r) {
  u4 p = {phase, phase + step, phase + 2 * step, phase + 3 * step};
  const u4 four = {4 * step, 4 * step, 4 * step, 4 * step};
  const f4 gl = splat(left * WAVE_SCALE), gr = splat(right * WAVE_SCALE), part = splat(1.f / (1 << (32 - SIZE_BITS))), m = splat(mix);
  for (int i = 0; i < BLOCK / 4; i++) {
    u4 at = p >> (32 - SIZE_BITS);
    f4 frac = to_float((i4)(p & ((1u << (32 - SIZE_BITS)) - 1))) * part;
    i4 pair;                            // this sample and the next, in one 32 bit read
    for (int n = 0; n < 4; n++) { int32_t both; memcpy(&both, a + at[n], 4); pair[n] = both; }
    f4 x = to_float((pair << 16) >> 16), y = to_float(pair >> 16);
    f4 out = x + (y - x) * frac;
    if (TWO) {
      for (int n = 0; n < 4; n++) { int32_t both; memcpy(&both, b + at[n], 4); pair[n] = both; }
      x = to_float((pair << 16) >> 16), y = to_float(pair >> 16);
      out += (x + (y - x) * frac - out) * m;
    }
    l[i] += out * gl;
    r[i] += out * gr;
    p += four;
  }
  phase += BLOCK * step;
}

static inline void oscillator(const OscNow &o, Oscillator &state, float pos, float hz, f4 *l, f4 *r) {
  float step = hz * o.ratio * (1.f / RATE);
  if (step > 0.45f) return;
  float at = clamp(pos, 0, 1) * (FRAMES - 1);
  int frame = at >= FRAMES - 1 ? FRAMES - 2 : int(at), mip = mip_for(step);
  float mix = at - frame;
  const int16_t *a = waves[o.wave][frame][mip], *b = waves[o.wave][frame + 1][mip];
  if (mix > 0.998f) a = b, mix = 0;
  for (int u = 0; u < o.unison; u++) {
    uint32_t inc = uint32_t(step * o.detune[u] * 4294967296.f);
    if (mix < 0.002f) wave<false>(a, b, 0, state.phase[u], inc, o.left[u], o.right[u], l, r);
    else wave<true>(a, b, mix, state.phase[u], inc, o.left[u], o.right[u], l, r);
  }
}

static inline f4 saturate(f4 x) {       // close to tanh
  const f4 top = splat(3), low = splat(-3), c27 = splat(27), c9 = splat(9);
  x = x > top ? top : x;
  x = x < low ? low : x;
  f4 s = x * x;
  return x * (c27 + s) / (c27 + c9 * s);
}

void Synth::voice(Voice &v, Buffer &out) {
  const Now &n = *now;
  for (int b = 0; b < blocks; b++) {
    v.env1.next(n.a1, n.d1, n.s1, n.r1);
    v.env2.next(n.a2, n.d2, n.s2, n.r2);
    v.pitch += (v.note - v.pitch) * n.glide;
    float pitch = v.pitch + n.bend + n.pitch[b];
    float hz = 440 * exp2f((pitch - 69) * (1 / 12.f));
    f4 l[BLOCK / 4], r[BLOCK / 4];
    for (int i = 0; i < BLOCK / 4; i++) l[i] = r[i] = splat(0);

    if (n.osc[0].unison) oscillator(n.osc[0], v.osc1, n.osc[0].pos + n.pos1[b] + n.env2_pos1 * v.env2.value, hz, l, r);
    if (n.osc[1].unison) oscillator(n.osc[1], v.osc2, n.osc[1].pos + n.pos2[b] + n.env2_pos2 * v.env2.value, hz, l, r);
    if (n.sub > 0) wave<false>(sine, sine, 0, v.sub, uint32_t(fminf(hz * n.sub_ratio / RATE, 0.45f) * 4294967296.f), n.sub, n.sub, l, r);
    if (n.noise > 0) {
      uint32_t x = v.noise;
      const f4 gain = splat(n.noise * 0.5f / 2147483648.f);
      for (int i = 0; i < BLOCK / 4; i++) {
        x ^= x << 13, x ^= x >> 17, x ^= x << 5;
        u4 many = u4{x, x, x, x} * u4{0x9E3779B1u, 0x85EBCA77u, 0xC2B2AE3Du, 0x27D4EB2Fu};      // four from one
        f4 s = to_float((i4)many) * gain;
        l[i] += s;
        r[i] += s;
      }
      v.noise = x;
    }
    if (n.drive > 0) {
      const f4 push = splat(1 + 9 * n.drive * n.drive), back = splat(1 / (1 + 3 * n.drive));
      for (int i = 0; i < BLOCK / 4; i++) l[i] = saturate(l[i] * push) * back, r[i] = saturate(r[i] * push) * back;
    }

    if (n.filter) {
      float want = n.cutoff + n.cut[b] + n.env_cutoff * v.env2.value + n.key_cutoff * (v.note - 60) * (1 / 12.f);
      v.cutoff = v.filter_fresh ? want : v.cutoff + (want - v.cutoff) * 0.35f;
      float f = clamp(exp2f(v.cutoff), 20, 18500) * (float(M_PI) / RATE);
      float g = tanf(f);
      // Lanes 0 and 1 are left and right, 2 and 3 a second filter behind them. It gets what the first
      // one gave a sample ago, so that both fit into one calculation.
      const f4 k = {n.k1, n.k1, n.k2, n.k2}, one = splat(1), vg = splat(g);
      f4 a1 = one / (one + vg * (vg + k)), a2 = vg * a1, a3 = vg * a2;
      if (v.filter_fresh) v.a1 = a1, v.a2 = a2, v.a3 = a3, v.s1 = v.s2 = v.half = splat(0), v.filter_fresh = false;
      const f4 per = splat(1.f / BLOCK);
      f4 c1 = v.a1, c2 = v.a2, c3 = v.a3;
      const f4 d1 = (a1 - c1) * per, d2 = (a2 - c2) * per, d3 = (a3 - c3) * per;
      f4 s1 = v.s1, s2 = v.s2, half = v.half;
      float *pl = (float *)l, *pr = (float *)r;
      const int type = n.filter;
      for (int i = 0; i < BLOCK; i++) {
        c1 += d1, c2 += d2, c3 += d3;
        f4 in = {pl[i], pr[i], half[0], half[1]};
        f4 v3 = in - s2;
        f4 v1 = c1 * s1 + c2 * v3;
        f4 v2 = s2 + c2 * s1 + c3 * v3;
        s1 = v1 + v1 - s1;
        s2 = v2 + v2 - s2;
        half = v2;
        f4 y = type <= 2 ? v2 : type == 3 ? v1 : in - k * v1 - v2;
        pl[i] = type == 2 ? y[2] : y[0];
        pr[i] = type == 2 ? y[3] : y[1];
      }
      v.a1 = a1, v.a2 = a2, v.a3 = a3, v.s1 = s1, v.s2 = s2, v.half = half;
    }

    float goal = v.env1.value * v.velocity * n.volume[b];
    const f4 step = splat((goal - v.gain) * (4.f / BLOCK));
    f4 gain = splat(v.gain) + step * f4{0.25f, 0.5f, 0.75f, 1};
    f4 *to_l = out.left + b * (BLOCK / 4), *to_r = out.right + b * (BLOCK / 4);
    for (int i = 0; i < BLOCK / 4; i++) {
      to_l[i] += l[i] * gain;
      to_r[i] += r[i] * gain;
      gain += step;
    }
    v.gain = goal;
    if (!v.active()) { v.note = -1; return; }
  }
}

// ---------------------------------------------------------------- a period
void Synth::work(int who) {
  Buffer &out = buffers[who];
  memset(out.left, 0, size_t(blocks) * BLOCK * sizeof(float));
  memset(out.right, 0, size_t(blocks) * BLOCK * sizeof(float));
  for (int i; (i = next.fetch_add(1, std::memory_order_relaxed)) < todo_count;) voice(*todo[i], out);
}

void Synth::helper() {
  flush_denormals();
  for (;;) {
    while (sem_wait(&wake) != 0) {}
    if (quit) return;
    // One thread may answer twice, and another sleep on, so the buffer goes with the turn and not with the thread.
    work(slot.fetch_add(1, std::memory_order_relaxed) + 1);
    sem_post(&done);
  }
}

static float lfo(int shape, float x) {
  switch (shape) {
    case 0: return sinf(2 * float(M_PI) * x);
    case 1: return x < 0.25f ? 4 * x : x < 0.75f ? 2 - 4 * x : 4 * x - 4;
    case 2: return 1 - 2 * x;
    default: return x < 0.5f ? 1.f : -1.f;
  }
}

void Synth::render(float *left, float *right, int frames) {
  Event e;
  while (from_midi.pop(e)) midi(e);
  while (from_screen.pop(e)) midi(e);
  blocks = frames / BLOCK;

  Now &n = *now;
  for (int o = 0; o < 2; o++) {
    const int base = o ? P_osc2_wave : P_osc1_wave;
    OscNow &s = n.osc[o];
    s.wave = int(get(base));
    s.pos = get(base + 1);
    float loud = get(base + 2), pan = get(base + 3);
    s.ratio = exp2f((get(base + 4) + get(base + 5) * 0.01f) * (1 / 12.f));
    s.unison = loud > 0.0005f ? int(get(base + 6)) : 0;
    float detune = get(base + 7), width = get(base + 8);
    detune *= detune;
    for (int u = 0; u < s.unison; u++) {
      float side = s.unison > 1 ? 2.f * u / (s.unison - 1) - 1 : 0;
      s.detune[u] = exp2f(side * detune * (1 / 12.f));
      // Neighbours go to opposite sides, or else the left would be flat and the right sharp.
      float where = clamp(pan + (u & 1 ? -side : side) * width, -1, 1), turn = (where + 1) * float(M_PI) / 4;
      float gain = loud * loud / sqrtf(float(s.unison));
      s.left[u] = cosf(turn) * gain;
      s.right[u] = sinf(turn) * gain;
    }
  }
  const float block_rate = float(RATE) / BLOCK;
  float sub = get(P_sub_level), noise = get(P_noise_level), glide = get(P_glide);
  n.sub = sub * sub * 0.7f;
  n.sub_ratio = exp2f(get(P_sub_octave));
  n.noise = noise * noise;
  n.glide = glide > 0.001f ? 1 - expf(-4 / (glide * block_rate)) : 1;
  n.bend = bend * get(P_bend);
  n.filter = int(get(P_filter_type));
  n.cutoff = log2f(get(P_cutoff));
  float q = get(P_reso);
  n.k1 = n.filter == 2 ? 1.85f - 0.9f * q : 1.42f - 1.38f * q;      // two filters in a row: mostly the second rings
  n.k2 = 0.77f - 0.72f * q;
  n.drive = get(P_drive);
  n.env_cutoff = get(P_env_cutoff);
  n.key_cutoff = get(P_key_cutoff);
  auto fall = [&](int p) { return expf(-4 / (get(p) * block_rate)); };
  auto rise = [&](int p) { return 1 / fmaxf(1, get(p) * block_rate); };
  n.a1 = rise(P_env1_a), n.d1 = fall(P_env1_d), n.s1 = get(P_env1_s), n.r1 = fall(P_env1_r);
  n.a2 = rise(P_env2_a), n.d2 = fall(P_env2_d), n.s2 = get(P_env2_s), n.r2 = fall(P_env2_r);
  n.env2_pos1 = get(P_env2_pos1), n.env2_pos2 = get(P_env2_pos2);

  for (int b = 0; b < blocks; b++) n.pitch[b] = n.cut[b] = n.pos1[b] = n.pos2[b] = 0, n.volume[b] = 1;
  float *phases[2] = {&lfo1, &lfo2};
  for (int i = 0; i < 2; i++) {
    const int base = i ? P_lfo2_rate : P_lfo1_rate;
    const float step = get(base) / block_rate, amount = get(base + 3);
    const int shape = int(get(base + 1)), target = int(get(base + 2));
    float &x = *phases[i];
    for (int b = 0; b < blocks; b++) {
      float y = target ? lfo(shape, x) * amount : 0;
      x += step;
      x -= floorf(x);
      switch (target) {
        case 1: n.pitch[b] += y * amount * 12; break;
        case 2: n.cut[b] += y * 4; break;
        case 3: n.pos1[b] += y; break;
        case 4: n.pos2[b] += y; break;
        case 5: n.volume[b] *= 1 - amount * 0.5f + y * 0.5f; break;
      }
    }
  }

  todo_count = 0;
  for (auto &v : voices) if (v.active()) todo[todo_count++] = &v;
  next.store(0, std::memory_order_relaxed);
  // Waking a thread costs more than one voice does.
  int helpers = int(threads.size()) < todo_count - 1 ? int(threads.size()) : todo_count - 1;
  if (helpers < 0) helpers = 0;
  slot.store(0, std::memory_order_relaxed);
  for (int i = 0; i < helpers; i++) sem_post(&wake);
  work(0);
  for (int i = 0; i < helpers; i++) while (sem_wait(&done) != 0) {}

  float goal = get(P_master);
  goal *= goal * 0.9f;
  if (level < 0) level = goal;
  const f4 rise4 = splat((goal - level) * 4 / frames);
  f4 gain = splat(level);
  for (int i = 0; i < frames / 4; i++) {
    f4 l = buffers[0].left[i], r = buffers[0].right[i];
    for (int h = 1; h <= helpers; h++) l += buffers[h].left[i], r += buffers[h].right[i];
    l = saturate(l * gain);
    r = saturate(r * gain);
    memcpy(left + i * 4, &l, 16);
    memcpy(right + i * 4, &r, 16);
    gain += rise4;
  }
  level = goal;
}
