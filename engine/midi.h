// MIDI from USB devices and, over the network, from tools/midi-bridge.py on a PC.
#pragma once
#include <atomic>
#include "synth.h"

// Bytes to messages. One for each source, because each has its own running status.
struct MidiParser {
  uint8_t status = 0, data[2] = {0, 0};
  int have = 0;
  bool feed(uint8_t byte, Event &out);
};

// A packet: "RSY1", session (4 bytes), number of the first message (4), count (1), then 3 bytes for each.
// Messages are sent again in the packets after, so a lost packet does not leave a note hanging.
struct NetMidi {
  uint32_t session = 0, next = 0;
  bool known = false;
  int read(const uint8_t *data, int size, Event *out, int room);      // how many new messages
};

constexpr int PORT = 5777;
constexpr int NET_MAX = 32;

class MidiInput {
 public:
  MidiInput(Synth &synth, bool network) : synth(synth), network(network) {}
  void run(std::atomic<bool> &quit);    // on a thread of its own
  std::atomic<int> devices{0};
  std::atomic<unsigned> messages{0}, packets{0};
 private:
  void push(const Event &e);
  Synth &synth;
  bool network;
};
