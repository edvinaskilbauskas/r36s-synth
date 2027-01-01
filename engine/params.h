// Every setting of a sound: the one list that the engine, the screen, presets and MIDI go by.
// X(id, page, label, min, max, default, MIDI controller or -1, kind, can it be modulated)
// kind: l linear, e exponential (times, frequencies), i whole numbers, or the choices, split by |
#pragma once
#define WAVES "Basic|Pulse|Vocal|FM|Harmonic"
#define SHAPES "Sine|Triangle|Saw|Square|Random"
#define PARAMS \
  X(macro1, "Play", "Macro 1", 0, 1, 0, 1, "l", 0) \
  X(macro2, "Play", "Macro 2", 0, 1, 0, 16, "l", 0) \
  X(macro3, "Play", "Macro 3", 0, 1, 0, 17, "l", 0) \
  X(macro4, "Play", "Macro 4", 0, 1, 0, 18, "l", 0) \
  X(osc1_wave, "Osc 1", "Table", 0, 4, 0, -1, WAVES, 0) \
  X(osc1_pos, "Osc 1", "Position", 0, 1, 0.66f, 19, "l", 1) \
  X(osc1_level, "Osc 1", "Level", 0, 1, 0.7f, 20, "l", 1) \
  X(osc1_pan, "Osc 1", "Pan", -1, 1, 0, 21, "l", 1) \
  X(osc1_semi, "Osc 1", "Semi", -24, 24, 0, -1, "i", 1) \
  X(osc1_fine, "Osc 1", "Fine", -100, 100, 0, -1, "l", 1) \
  X(osc1_unison, "Osc 1", "Voices", 1, 7, 3, -1, "i", 0) \
  X(osc1_detune, "Osc 1", "Detune", 0, 1, 0.2f, 22, "l", 1) \
  X(osc1_width, "Osc 1", "Width", 0, 1, 0.8f, 23, "l", 0) \
  X(osc2_wave, "Osc 2", "Table", 0, 4, 1, -1, WAVES, 0) \
  X(osc2_pos, "Osc 2", "Position", 0, 1, 0.3f, 24, "l", 1) \
  X(osc2_level, "Osc 2", "Level", 0, 1, 0, 25, "l", 1) \
  X(osc2_pan, "Osc 2", "Pan", -1, 1, 0, 26, "l", 1) \
  X(osc2_semi, "Osc 2", "Semi", -24, 24, -12, -1, "i", 1) \
  X(osc2_fine, "Osc 2", "Fine", -100, 100, 4, -1, "l", 1) \
  X(osc2_unison, "Osc 2", "Voices", 1, 7, 1, -1, "i", 0) \
  X(osc2_detune, "Osc 2", "Detune", 0, 1, 0.2f, 27, "l", 1) \
  X(osc2_width, "Osc 2", "Width", 0, 1, 0.8f, 28, "l", 0) \
  X(sub_level, "Mix", "Sub", 0, 1, 0, 29, "l", 1) \
  X(sub_octave, "Mix", "Sub oct", -2, 0, -1, -1, "i", 0) \
  X(noise_level, "Mix", "Noise", 0, 1, 0, 30, "l", 1) \
  X(glide, "Mix", "Glide", 0, 2, 0, 5, "l", 0) \
  X(bend, "Mix", "Bend", 0, 24, 2, -1, "i", 0) \
  X(master, "Mix", "Volume", 0, 1, 0.6f, 7, "l", 1) \
  X(filter_type, "Filter", "Type", 0, 4, 2, -1, "Off|Low 12|Low 24|Band 12|High 12", 0) \
  X(cutoff, "Filter", "Cutoff", 20, 18000, 3000, 74, "e", 1) \
  X(reso, "Filter", "Reso", 0, 1, 0.2f, 71, "l", 1) \
  X(drive, "Filter", "Drive", 0, 1, 0, 31, "l", 1) \
  X(key_cutoff, "Filter", "Key", 0, 1, 0.3f, -1, "l", 0) \
  X(env1_a, "Env 1", "Attack", 0.001f, 10, 0.003f, 73, "e", 0) \
  X(env1_d, "Env 1", "Decay", 0.005f, 10, 0.4f, 80, "e", 0) \
  X(env1_s, "Env 1", "Sustain", 0, 1, 0.8f, 81, "l", 0) \
  X(env1_r, "Env 1", "Release", 0.005f, 10, 0.2f, 72, "e", 0) \
  X(velocity, "Env 1", "Velocity", 0, 1, 0.6f, -1, "l", 0) \
  X(env2_a, "Env 2", "Attack", 0.001f, 10, 0.003f, 82, "e", 0) \
  X(env2_d, "Env 2", "Decay", 0.005f, 10, 0.5f, 83, "e", 0) \
  X(env2_s, "Env 2", "Sustain", 0, 1, 0.2f, 84, "l", 0) \
  X(env2_r, "Env 2", "Release", 0.005f, 10, 0.3f, 85, "e", 0) \
  X(lfo1_rate, "LFO 1", "Rate", 0.02f, 30, 4, 76, "e", 0) \
  X(lfo1_shape, "LFO 1", "Shape", 0, 4, 0, -1, SHAPES, 0) \
  X(lfo1_restart, "LFO 1", "Restart", 0, 1, 1, -1, "Free|Each note", 0) \
  X(lfo2_rate, "LFO 2", "Rate", 0.02f, 30, 0.3f, 78, "e", 0) \
  X(lfo2_shape, "LFO 2", "Shape", 0, 4, 1, -1, SHAPES, 0) \
  X(lfo2_restart, "LFO 2", "Restart", 0, 1, 0, -1, "Free|Each note", 0)

// What can move a knob. LFOs go both ways from it, the others one way.
#define SOURCES "env2", "lfo1", "lfo2", "velocity", "macro1", "macro2", "macro3", "macro4"

enum Param {
#define X(id, page, label, lo, hi, def, cc, kind, mod) P_##id,
  PARAMS
#undef X
  PARAM_COUNT
};
enum Target {                           // the settings that can be modulated, T_x for P_x
#define X(id, page, label, lo, hi, def, cc, kind, mod) T_##id, T_end_##id = T_##id + mod - 1,
  PARAMS
#undef X
  TARGET_COUNT
};
enum Source { S_env2, S_lfo1, S_lfo2, S_velocity, S_macro1, SOURCE_COUNT = S_macro1 + 4 };
constexpr int SLOTS = 24;               // connections between the two

struct ParamInfo { const char *id, *page, *label; float lo, hi, def; int cc; const char *kind; bool mod; };
extern const ParamInfo PARAM[PARAM_COUNT];
extern const char *const SOURCE[SOURCE_COUNT];
