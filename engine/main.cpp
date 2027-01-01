// The sound process. The screen (app/synth.py) starts it and talks to it in lines:
//   in:   p ID VALUE | n NOTE VELOCITY | v VOICES | panic | quit
//   out:  ready PERIOD BUFFER REALTIME | s LOAD PEAK VOICES DROPOUTS MIDI_DEVICES MIDI_MESSAGES LEVEL | error TEXT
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

static void print_params() {
  printf("[");
  for (int p = 0; p < PARAM_COUNT; p++) {
    const ParamInfo &i = PARAM[p];
    printf("%s\n {\"id\": \"%s\", \"page\": \"%s\", \"label\": \"%s\", \"min\": %g, \"max\": %g, \"default\": %g, \"cc\": %d, \"kind\": \"%s\"}",
           p ? "," : "", i.id, i.page, i.label, i.lo, i.hi, i.def, i.cc, i.kind);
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
// offline FILE SECONDS HELPERS PERIOD [ID=VALUE | SECONDS:NOTE:VELOCITY | SECONDS:cc:NUMBER:VALUE | SECONDS:bend:VALUE]...
static int offline(int argc, char **argv) {
  if (argc < 4) return 2;
  const int frames = int(atof(argv[1]) * RATE), period = atoi(argv[3]);
  if (period < BLOCK || period > MAX_PERIOD || period % BLOCK) return 2;
  struct Timed { int at; Event e; };
  std::vector<Timed> events;
  Synth s(atoi(argv[2]));
  for (int i = 4; i < argc; i++) {
    std::string word = argv[i];
    size_t eq = word.find('=');
    float at;
    int x, y;
    if (eq != std::string::npos) {
      int p = find(word.substr(0, eq).c_str());
      if (word.substr(0, eq) == "voices") s.polyphony = atoi(word.c_str() + eq + 1);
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

static void listen(Synth &s) {          // to the screen
  char line[256], id[64];
  float value;
  int a, b;
  while (!quit && fgets(line, sizeof line, stdin)) {
    if (sscanf(line, "p %63s %f", id, &value) == 2) s.set(find(id), value);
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
  while (!quit) {
    usleep(100000);
    printf("s %.3f %.3f %d %d %d %u %.3f\n", load.load(), worst.exchange(0), sounding.load(), dropouts.load(),
           midi.devices.load(), midi.messages.load(), loudest.exchange(0));
  }
  player.join();
  notes.join();
  out.close();
  fflush(stdout);
  _exit(0);
}
