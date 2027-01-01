// The few calls of ALSA we need, found at run time: nothing of the console is needed to build for it.
#pragma once
#include <cstdint>
struct Speaker {
  bool open(const char *device, unsigned period, unsigned periods);
  int write(const int16_t *frames, unsigned count);     // waits until there is room; the number of dropouts so far
  void close();
  unsigned period = 0, buffer = 0;
  const char *error = "";
 private:
  void *pcm = nullptr;
  int dropouts = 0;
  double due = 0;                       // for the device "none", which only keeps time: for the tests
};
