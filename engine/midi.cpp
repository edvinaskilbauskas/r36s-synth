#include "midi.h"
#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include <string>

bool MidiParser::feed(uint8_t byte, Event &out) {
  if (byte >= 0xF8) return false;       // clock and the like, even in the middle of a message
  if (byte & 0x80) {
    status = byte < 0xF0 ? byte : 0;    // the rest of a sysex is skipped
    have = 0;
    return false;
  }
  if (!status) return false;
  data[have++] = byte;
  bool one = (status & 0xE0) == 0xC0;   // program change and pressure
  if (have < (one ? 1 : 2)) return false;
  have = 0;
  out = {status, data[0], one ? uint8_t(0) : data[1]};
  return true;
}

static uint32_t number(const uint8_t *p) { return uint32_t(p[0]) << 24 | p[1] << 16 | p[2] << 8 | p[3]; }

int NetMidi::read(const uint8_t *d, int size, Event *out, int room) {
  if (size < 13 || memcmp(d, "RSY1", 4) != 0) return 0;
  uint32_t from = number(d + 4), first = number(d + 8);
  int count = d[12], got = 0;
  if (count > NET_MAX || size != 13 + count * 3) return 0;
  if (!known || from != session) known = true, session = from, next = first;
  for (int i = 0; i < count; i++) {
    const uint8_t *m = d + 13 + i * 3;
    if (int32_t(first + i - next) < 0) continue;        // had it already
    if (m[0] < 0x80 || m[0] >= 0xF0 || m[1] > 127 || m[2] > 127 || got == room) continue;
    out[got++] = {m[0], m[1], m[2]};
  }
  if (int32_t(first + count - next) > 0) next = first + count;
  return got;
}

void MidiInput::push(const Event &e) {
  messages++;
  synth.from_midi.push(e);
}

void MidiInput::run(std::atomic<bool> &quit) {
  constexpr int MOST = 8;
  struct { int fd; std::string name; MidiParser parser; } open_[MOST];
  int count = 0;
  time_t looked = 0;
  int net = -1;
  NetMidi packetsIn;
  if (network) {
    net = socket(AF_INET, SOCK_DGRAM | SOCK_CLOEXEC | SOCK_NONBLOCK, 0);
    sockaddr_in at{};
    at.sin_family = AF_INET;
    at.sin_port = htons(PORT);
    at.sin_addr.s_addr = htonl(INADDR_ANY);
    if (net >= 0 && bind(net, (sockaddr *)&at, sizeof at) != 0) { close(net); net = -1; }
  }
  while (!quit) {
    timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    if (now.tv_sec != looked) {         // once a second: has something been plugged in?
      looked = now.tv_sec;
      if (DIR *dir = opendir("/dev/snd")) {
        while (dirent *entry = readdir(dir)) {
          std::string name = entry->d_name;
          bool known = name.compare(0, 5, "midiC") != 0;
          for (int i = 0; i < count; i++) known = known || open_[i].name == name;
          if (known || count == MOST) continue;
          int fd = open(("/dev/snd/" + name).c_str(), O_RDONLY | O_NONBLOCK | O_CLOEXEC);
          if (fd < 0) continue;
          open_[count].fd = fd;
          open_[count].name = name;
          open_[count++].parser = MidiParser();
        }
        closedir(dir);
      }
      devices = count;
    }
    pollfd wait[MOST + 1];
    for (int i = 0; i < count; i++) wait[i] = {open_[i].fd, POLLIN, 0};
    wait[count] = {net, POLLIN, 0};
    if (poll(wait, nfds_t(count + 1), 500) <= 0) continue;
    uint8_t buf[256];
    if (wait[count].revents & POLLIN) {
      Event got[NET_MAX];
      sockaddr_in who{};
      socklen_t size = sizeof who;
      for (ssize_t n; (n = recvfrom(net, buf, sizeof buf, 0, (sockaddr *)&who, &size)) > 0; size = sizeof who) {
        if (n == 4 && !memcmp(buf, "RSY?", 4)) {        // a bridge looks for us
          sendto(net, "RSY!", 4, 0, (sockaddr *)&who, size);
          continue;
        }
        packets++;
        int events = packetsIn.read(buf, int(n), got, NET_MAX);
        for (int i = 0; i < events; i++) push(got[i]);
      }
    }
    for (int i = count - 1; i >= 0; i--) {
      if (!wait[i].revents) continue;
      ssize_t n = ::read(open_[i].fd, buf, sizeof buf);
      Event e;
      for (ssize_t k = 0; k < n; k++) if (open_[i].parser.feed(buf[k], e)) push(e);
      if (n > 0 || (n < 0 && errno == EAGAIN && !(wait[i].revents & (POLLERR | POLLHUP | POLLNVAL)))) continue;
      close(open_[i].fd);               // unplugged: nothing will ever end its notes
      open_[i] = open_[--count];
      push({0xB0, 123, 0});
    }
  }
  for (int i = 0; i < count; i++) close(open_[i].fd);
  if (net >= 0) close(net);
}
