// The sound process. The screen (app/synth.py) starts it and talks to it in lines:
//   in:   p ID VALUE | m SLOT SOURCE TARGET AMOUNT | n NOTE VELOCITY | v VOICES | panic | quit
//   out:  ready PERIOD BUFFER REALTIME | s LOAD PEAK VOICES DROPOUTS MIDI_DEVICES MIDI_MESSAGES LEVEL | error TEXT
//         p ID VALUE: MIDI turned it. And 30 times a second while something sounds, for the pictures, in thousandths:
//         l STAGE ENV (of envelope 1, then 2) PHASE VALUE (of LFO 1, then 2) NOTE and the knobs that can be modulated, as they are now
//         w 96 points of the wave | f 48 bars of the spectrum
#include <grp.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include "alsa.h"
#include "midi.h"
#include "synth.h"
#include "wavetable.h"

static double seconds() {
  timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec + t.tv_nsec * 1e-9;
}

static bool realtime(int priority) {
  sched_param p{};
  p.sched_priority = priority;
  return pthread_setschedparam(pthread_self(), SCHED_FIFO, &p) == 0;
}

// Root is only needed to become a real-time process. After that, be the user who asked.
static bool give_up_root() {
  if (geteuid() != 0) return true;
  const char *uid = getenv("SUDO_UID"), *gid = getenv("SUDO_GID"), *name = getenv("SUDO_USER");
  if (!uid || !gid || !name || atoi(uid) == 0) return true;     // really started by root
  gid_t g = gid_t(atoi(gid));
  uid_t u = uid_t(atoi(uid));
  return initgroups(name, g) == 0 && setgid(g) == 0 && setuid(u) == 0 && setuid(0) != 0;
}

static int find(const char *id) {
  for (int p = 0; p < PARAM_COUNT; p++) if (!strcmp(PARAM[p].id, id)) return p;
  return -1;
}

static int find_target(const char *id) {
  for (int p = 0, t = 0; p < PARAM_COUNT; t += PARAM[p++].mod) if (PARAM[p].mod && !strcmp(PARAM[p].id, id)) return t;
  return -1;
}

static int find_source(const char *id) {
  for (int i = 0; i < SOURCE_COUNT; i++) if (!strcmp(SOURCE[i], id)) return i;
  return -1;
}

static void print_params() {
  printf("[");
  for (int p = 0; p < PARAM_COUNT; p++) {
    const ParamInfo &i = PARAM[p];
    printf("%s\n {\"id\": \"%s\", \"page\": \"%s\", \"label\": \"%s\", \"min\": %g, \"max\": %g, \"default\": %g, \"cc\": %d, \"kind\": \"%s\", \"mod\": %s}",
           p ? "," : "", i.id, i.page, i.label, i.lo, i.hi, i.def, i.cc, i.kind, i.mod ? "true" : "false");
  }
  printf("\n]\n");
}

// Small pictures of all waves, for the screen: [table][frame][64 points from -100 to 100]
static void print_waves() {
  for (int t = 0; t < TABLES; t++)
    for (int f = 0; f < FRAMES; f++) {
      printf("%s", f ? "," : t ? "],\n[" : "[[");
      for (int i = 0; i < 64; i++) printf("%s%d", i ? "," : "[", waves[t][f][2][i * SIZE / 64] / 300);
      printf("]");
    }
  printf("]]\n");
}

// ---------------------------------------------------------------- how fast is it?
static void bench(int helpers, int period) {
  struct Patch { const char *name; int unison, osc2, filter; } patches[] = {
      {"1 oscillator, no unison, low pass 24", 1, 0, 2},
      {"2 oscillators, 3 unison voices each, low pass 24", 3, 1, 2},
      {"2 oscillators, 7 unison voices each, low pass 24", 7, 1, 2}};
  const double budget = double(period) / RATE;
  printf("period %d samples = %.2f ms, %d threads\n", period, budget * 1000, helpers + 1);
  std::vector<float> l(period), r(period);
  for (auto &patch : patches) {
    printf("%s\n", patch.name);
    for (int voices : {1, 4, 8, 16, 32}) {
      Synth s(helpers);
      s.polyphony = VOICES;
      s.set(P_osc1_unison, patch.unison);
      s.set(P_osc2_unison, patch.unison);
      s.set(P_osc2_level, patch.osc2 * 0.7f);
      s.set(P_osc1_pos, 0.5f);
      s.connect(0, S_env2, T_cutoff, 0.2f), s.connect(1, S_lfo1, T_osc1_pos, 0.1f);
      s.set(P_osc2_pos, 0.55f);
      s.set(P_filter_type, patch.filter);
      for (int v = 0; v < voices; v++) s.midi({0x90, uint8_t(36 + v * 2), 100});
      double sum = 0, worst = 0;
      const int rounds = int(1.5 / budget), skip = 20;
      for (int i = 0; i < rounds; i++) {
        double t = seconds();
        s.render(l.data(), r.data(), period);
        t = seconds() - t;
        if (i >= skip) sum += t, worst = fmax(worst, t);
      }
      printf("  %2d voices: %5.1f%% of the time there is, %5.1f%% at worst\n", voices, 100 * sum / (rounds - skip) / budget, 100 * worst / budget);
      fflush(stdout);
    }
  }
}

// Notes and settings from the command line to a file of raw floats, for the tests.
// offline FILE SECONDS HELPERS PERIOD [ID=VALUE | mod=SOURCE:TARGET:AMOUNT | SECONDS:NOTE:VELOCITY | SECONDS:cc:NUMBER:VALUE | SECONDS:bend:VALUE]...
static int offline(int argc, char **argv) {
  if (argc < 4) return 2;
  const int frames = int(atof(argv[1]) * RATE), period = atoi(argv[3]);
  if (period < BLOCK || period > MAX_PERIOD || period % BLOCK) return 2;
  struct Timed { int at; Event e; };
  std::vector<Timed> events;
  Synth s(atoi(argv[2]));
  int slot = 0;
  for (int i = 4; i < argc; i++) {
    std::string word = argv[i];
    size_t eq = word.find('=');
    float at;
    int x, y;
    if (eq != std::string::npos) {
      int p = find(word.substr(0, eq).c_str());
      char from[32], to[32];
      if (word.substr(0, eq) == "mod") {
        float amount;
        if (sscanf(word.c_str() + eq + 1, "%31[^:]:%31[^:]:%f", from, to, &amount) != 3 || find_source(from) < 0 || find_target(to) < 0)
          return fprintf(stderr, "no connection %s\n", word.c_str()), 2;
        s.connect(slot++, find_source(from), find_target(to), amount);
      } else if (word.substr(0, eq) == "voices") s.polyphony = atoi(word.c_str() + eq + 1);
      else if (p < 0) return fprintf(stderr, "no setting %s\n", word.c_str()), 2;
      else s.set(p, float(atof(word.c_str() + eq + 1)));
    } else if (sscanf(argv[i], "%f:cc:%d:%d", &at, &x, &y) == 3) events.push_back({int(at * RATE), {0xB0, uint8_t(x), uint8_t(y)}});
    else if (sscanf(argv[i], "%f:bend:%d", &at, &x) == 2) events.push_back({int(at * RATE), {0xE0, uint8_t(x & 127), uint8_t(x >> 7)}});
    else if (sscanf(argv[i], "%f:%d:%d", &at, &x, &y) == 3) events.push_back({int(at * RATE), {0x90, uint8_t(x), uint8_t(y)}});
    else return fprintf(stderr, "what is %s?\n", argv[i]), 2;
  }
  FILE *f = fopen(argv[0], "wb");
  if (!f) return 1;
  std::vector<float> l(period), r(period), both(period * 2);
  size_t next = 0;
  int most = 0;
  for (int done = 0; done < frames; done += period) {
    while (next < events.size() && events[next].at <= done) s.midi(events[next++].e);
    s.render(l.data(), r.data(), period);
    most = s.active() > most ? s.active() : most;
    for (int i = 0; i < period; i++) both[i * 2] = l[i], both[i * 2 + 1] = r[i];
    fwrite(both.data(), 4, both.size(), f);
  }
  fclose(f);
  printf("voices at most %d, at the end %d\n", most, s.active());
  return 0;
}

// ---------------------------------------------------------------- the real thing
static std::atomic<bool> quit{false};
static std::atomic<float> load{0}, worst{0}, loudest{0};
static std::atomic<int> dropouts{0}, sounding{0};

static void play(Synth &s, Speaker &out, unsigned period) {
  flush_denormals();
  std::vector<float> l(period), r(period);
  std::vector<int16_t> both(period * 2);
  const double budget = double(period) / RATE;
  double average = 0;
  while (!quit) {
    double t = seconds();
    s.render(l.data(), r.data(), int(period));
    float top = 0;
    for (unsigned i = 0; i < period; i++) {
      top = fmaxf(top, fmaxf(fabsf(l[i]), fabsf(r[i])));
      both[i * 2] = int16_t(l[i] * 32700);      // never past 1: render() ends with saturate()
      both[i * 2 + 1] = int16_t(r[i] * 32700);
    }
    t = (seconds() - t) / budget;
    average += (t - average) * 0.02;
    load = float(average);
    if (t > worst) worst = float(t);
    if (top > loudest) loudest = top;
    sounding = s.active();
    int lost = out.write(both.data(), period);
    if (lost < 0) { quit = true; printf("error the sound device is gone\n"); break; }
    dropouts = lost;
  }
}

// The latest sound as 96 points: three turns of the newest note, from where the wave goes up, so that the picture stands still.
static void print_sound(Synth &s) {
  constexpr int MOST = Synth::HEARD / 2, POINTS = 96;
  static float sound[MOST];
  const unsigned end = s.heard_at.load(std::memory_order_acquire);
  for (int i = 0; i < MOST; i++) sound[i] = s.heard[(end - MOST + unsigned(i)) % Synth::HEARD].load(std::memory_order_relaxed);
  float turn = RATE / fmaxf(s.live.hz.load(), 20);
  while (turn < 60) turn *= 2;
  const float length = fminf(3 * turn, MOST / 2.f);
  int from = MOST - int(length) - 2;
  const int stop = from - int(turn) * 2 > 1 ? from - int(turn) * 2 : 1;
  float steepest = 0;
  for (int i = from; i > stop; i--) {
    float up = sound[i + 1] - sound[i - 1];
    if (sound[i - 1] < 0 && sound[i] >= 0 && up > steepest * 1.02f) steepest = up, from = i;
  }
  char line[2048];
  int n = sprintf(line, "w");
  for (int i = 0; i < POINTS; i++) {
    float at = float(from) + length * float(i) / POINTS;
    int k = int(at);
    n += sprintf(line + n, " %d", int((sound[k] + (sound[k + 1] - sound[k]) * (at - float(k))) * 1000));
  }
  printf("%s\n", line);
  int bars[BARS];
  spectrum(sound + MOST - SIZE, bars);
  n = sprintf(line, "f");
  for (int b : bars) n += sprintf(line + n, " %d", b);
  printf("%s\n", line);
}

static void print_live(Synth &s) {
  char line[1024];
  int n = sprintf(line, "l");
  auto add = [&](float x) { n += sprintf(line + n, " %d", int(lrintf(x * 1000))); };
  for (int i = 0; i < 2; i++) n += sprintf(line + n, " %d", s.live.stage[i].load()), add(s.live.env[i]);
  for (int i = 0; i < 2; i++) add(s.live.phase[i]), add(s.live.lfo[i]);
  n += sprintf(line + n, " %d", int(lrintf(69 + 12 * log2f(fmaxf(s.live.hz, 8) / 440))));
  for (auto &x : s.live.now) add(x);
  printf("%s\n", line);
}

static void listen(Synth &s) {          // to the screen
  char line[256], id[64], to[64];
  float value;
  int a, b;
  while (!quit && fgets(line, sizeof line, stdin)) {
    if (sscanf(line, "p %63s %f", id, &value) == 2) s.set(find(id), value);
    else if (sscanf(line, "m %d %63s %63s %f", &a, id, to, &value) == 4) s.connect(a, find_source(id), find_target(to), value);
    else if (sscanf(line, "n %d %d", &a, &b) == 2) s.from_screen.push({0x90, uint8_t(a & 127), uint8_t(b & 127)});
    else if (sscanf(line, "v %d", &a) == 1) s.polyphony = a < 1 ? 1 : a > VOICES ? VOICES : a;
    else if (!strncmp(line, "panic", 5)) s.from_screen.push({0xB0, 120, 0});
    else if (!strncmp(line, "quit", 4)) break;
  }
  quit = true;
}

int main(int argc, char **argv) {
  setvbuf(stdout, nullptr, _IOLBF, 0);
  std::string device = "hw:0,0";
  int period = 128, periods = 3, helpers = 2;   // one core stays free for the screen and the system
  bool network = true, measure = false;
  for (int i = 1; i < argc; i++) {
    std::string w = argv[i];
    auto value = [&] { return i + 1 < argc ? argv[++i] : ""; };
    if (w == "--params") return print_params(), 0;
    if (w == "--waves") return make_waves(), print_waves(), 0;
    if (w == "--offline") return make_waves(), flush_denormals(), offline(argc - i - 1, argv + i + 1);
    if (w == "--bench") measure = true;
    else if (w == "--device") device = value();
    else if (w == "--period") period = atoi(value());
    else if (w == "--periods") periods = atoi(value());
    else if (w == "--helpers") helpers = atoi(value());
    else if (w == "--no-network") network = false;
    else return fprintf(stderr, "unknown option %s\n", argv[i]), 2;
  }
  if (period < BLOCK || period > MAX_PERIOD || period % BLOCK || periods < 2 || periods > 16 || helpers < 0 || helpers > 3)
    return fprintf(stderr, "a number is out of range\n"), 2;
  signal(SIGPIPE, SIG_IGN);

  // Threads take over what their maker may do, so: real time first, then the threads.
  rlimit all{RLIM_INFINITY, RLIM_INFINITY};
  const bool lock = setrlimit(RLIMIT_MEMLOCK, &all) == 0;      // without that, locking would make the threads below fail
  bool fast = realtime(70);
  if (!give_up_root()) { printf("error cannot give up root\n"); return 1; }
  make_waves();
  if (lock) mlockall(MCL_CURRENT | MCL_FUTURE);
  flush_denormals();
  if (measure) { bench(helpers, period); return 0; }

  Speaker out;
  if (!out.open(device.c_str(), unsigned(period), unsigned(periods))) { printf("error no sound: %s\n", out.error); return 1; }
  if (out.period < unsigned(BLOCK) || out.period > unsigned(MAX_PERIOD) || out.period % BLOCK) { printf("error this sound device wants %u samples at a time\n", out.period); return 1; }
  static Synth synth(helpers);
  static MidiInput midi(synth, network);
  printf("ready %u %u %d\n", out.period, out.buffer, fast);
  std::thread player([&] { play(synth, out, out.period); });
  std::thread notes([&] { if (fast) realtime(60); midi.run(quit); });
  std::thread words([&] { sched_param p{}; pthread_setschedparam(pthread_self(), SCHED_OTHER, &p); listen(synth); });
  words.detach();                       // it may wait for a line that never comes
  sched_param p{};
  pthread_setschedparam(pthread_self(), SCHED_OTHER, &p);
  for (int tick = 0, after = 0; !quit; tick++) {
    usleep(33000);
    for (uint64_t bits = synth.touched.exchange(0); bits; bits &= bits - 1) {
      int p = __builtin_ctzll(bits);
      printf("p %s %.6g\n", PARAM[p].id, synth.get(p));
    }
    if (sounding || after > 0) {        // and a few after the end, for the pictures to come to rest
      after = sounding ? 4 : after - 1;
      print_live(synth);
      print_sound(synth);
    }
    if (tick % 3) continue;
    printf("s %.3f %.3f %d %d %d %u %.3f\n", load.load(), worst.exchange(0), sounding.load(), dropouts.load(),
           midi.devices.load(), midi.messages.load(), loudest.exchange(0));
  }
  player.join();
  notes.join();
  out.close();
  fflush(stdout);
  _exit(0);
}
