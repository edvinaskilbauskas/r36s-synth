#include "alsa.h"
#include <dlfcn.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include "synth.h"

typedef unsigned long uframes;
typedef long sframes;
static struct {
  int (*open)(void **, const char *, int, int);
  int (*close)(void *);
  int (*malloc_)(void **);
  void (*free_)(void *);
  int (*any)(void *, void *);
  int (*access)(void *, void *, int);
  int (*format)(void *, void *, int);
  int (*channels)(void *, void *, unsigned);
  int (*rate)(void *, void *, unsigned, int);
  int (*period)(void *, void *, uframes *, int *);
  int (*buffer)(void *, void *, uframes *);
  int (*params)(void *, void *);
  sframes (*writei)(void *, const void *, uframes);
  int (*recover)(void *, int, int);
  const char *(*strerror)(int);
} a;

static bool load() {
  static bool done = false;
  if (done) return true;
  void *lib = dlopen("libasound.so.2", RTLD_NOW);
  if (!lib) return false;
  bool ok = true;
  auto get = [&](auto &f, const char *name) { *(void **)&f = dlsym(lib, name); ok = ok && f; };
  get(a.open, "snd_pcm_open");
  get(a.close, "snd_pcm_close");
  get(a.malloc_, "snd_pcm_hw_params_malloc");
  get(a.free_, "snd_pcm_hw_params_free");
  get(a.any, "snd_pcm_hw_params_any");
  get(a.access, "snd_pcm_hw_params_set_access");
  get(a.format, "snd_pcm_hw_params_set_format");
  get(a.channels, "snd_pcm_hw_params_set_channels");
  get(a.rate, "snd_pcm_hw_params_set_rate");
  get(a.period, "snd_pcm_hw_params_set_period_size_near");
  get(a.buffer, "snd_pcm_hw_params_set_buffer_size_near");
  get(a.params, "snd_pcm_hw_params");
  get(a.writei, "snd_pcm_writei");
  get(a.recover, "snd_pcm_recover");
  get(a.strerror, "snd_strerror");
  return done = ok;
}

bool Speaker::open(const char *device, unsigned want, unsigned periods) {
  if (!strcmp(device, "none")) {
    period = want;
    buffer = want * periods;
    return true;
  }
  if (!load()) { error = "ALSA is missing"; return false; }
  int e = -1;
  for (int i = 0; i < 20; i++) {        // whoever had it a moment ago may still be letting go
    if ((e = a.open(&pcm, device, 0, 1)) >= 0) break;
    usleep(100000);
  }
  if (e < 0) { pcm = nullptr; error = a.strerror(e); return false; }
  a.close(pcm);                         // that did not wait; writing should
  pcm = nullptr;
  if ((e = a.open(&pcm, device, 0, 0)) < 0) { pcm = nullptr; error = a.strerror(e); return false; }
  void *hw = nullptr;
  a.malloc_(&hw);
  uframes p = want, b = uframes(want) * periods;
  a.any(pcm, hw);
  // 3: one frame after the other. 2: signed 16 bit, little endian.
  if ((e = a.access(pcm, hw, 3)) >= 0 && (e = a.format(pcm, hw, 2)) >= 0 && (e = a.channels(pcm, hw, 2)) >= 0 &&
      (e = a.rate(pcm, hw, RATE, 0)) >= 0 && (e = a.period(pcm, hw, &p, nullptr)) >= 0 && (e = a.buffer(pcm, hw, &b)) >= 0)
    e = a.params(pcm, hw);
  a.free_(hw);
  if (e < 0) { error = a.strerror(e); close(); return false; }
  period = unsigned(p);
  buffer = unsigned(b);
  return true;
}

int Speaker::write(const int16_t *frames, unsigned count) {
  if (!pcm) {
    timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    double now = double(t.tv_sec) + double(t.tv_nsec) * 1e-9;
    due = due < now - 0.1 ? now : due + double(count) / RATE;
    if (due > now) usleep(unsigned((due - now) * 1e6));
    return 0;
  }
  while (count) {
    sframes n = a.writei(pcm, frames, count);
    if (n < 0) {
      dropouts++;
      if (a.recover(pcm, int(n), 1) < 0) return -1;
      continue;
    }
    frames += n * 2;
    count -= unsigned(n);
  }
  return dropouts;
}

void Speaker::close() {
  if (pcm) a.close(pcm);
  pcm = nullptr;
}
