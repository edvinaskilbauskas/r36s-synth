// Every setting of a sound: the one list that the engine, the screen, presets and MIDI go by.
// X(id, page, label, min, max, default, MIDI controller or -1, kind)
// kind: l linear, e exponential (times, frequencies), i whole numbers, or the choices, split by |
#pragma once
#define WAVES "Basic|Pulse|Vocal|FM|Harmonic"
#define TARGETS "Off|Pitch|Cutoff|Osc 1 position|Osc 2 position|Volume"
#define SHAPES "Sine|Triangle|Saw|Square"
#define PARAMS \
  X(osc1_wave, "Osc 1", "Wavetable", 0, 4, 0, -1, WAVES) \
  X(osc1_pos, "Osc 1", "Position", 0, 1, 0.66f, 1, "l") \
  X(osc1_level, "Osc 1", "Level", 0, 1, 0.7f, 20, "l") \
  X(osc1_pan, "Osc 1", "Pan", -1, 1, 0, 21, "l") \
  X(osc1_semi, "Osc 1", "Semitones", -24, 24, 0, -1, "i") \
  X(osc1_fine, "Osc 1", "Fine (cents)", -100, 100, 0, -1, "l") \
  X(osc1_unison, "Osc 1", "Unison voices", 1, 7, 3, -1, "i") \
  X(osc1_detune, "Osc 1", "Unison detune", 0, 1, 0.2f, 22, "l") \
  X(osc1_width, "Osc 1", "Unison width", 0, 1, 0.8f, 23, "l") \
  X(osc2_wave, "Osc 2", "Wavetable", 0, 4, 1, -1, WAVES) \
  X(osc2_pos, "Osc 2", "Position", 0, 1, 0.3f, 24, "l") \
  X(osc2_level, "Osc 2", "Level", 0, 1, 0, 25, "l") \
  X(osc2_pan, "Osc 2", "Pan", -1, 1, 0, 26, "l") \
  X(osc2_semi, "Osc 2", "Semitones", -24, 24, -12, -1, "i") \
  X(osc2_fine, "Osc 2", "Fine (cents)", -100, 100, 4, -1, "l") \
  X(osc2_unison, "Osc 2", "Unison voices", 1, 7, 1, -1, "i") \
  X(osc2_detune, "Osc 2", "Unison detune", 0, 1, 0.2f, 27, "l") \
  X(osc2_width, "Osc 2", "Unison width", 0, 1, 0.8f, 28, "l") \
  X(sub_level, "Sub/Noise", "Sub level", 0, 1, 0, 29, "l") \
  X(sub_octave, "Sub/Noise", "Sub octave", -2, 0, -1, -1, "i") \
  X(noise_level, "Sub/Noise", "Noise level", 0, 1, 0, 30, "l") \
  X(glide, "Sub/Noise", "Glide (s)", 0, 2, 0, 5, "l") \
  X(master, "Sub/Noise", "Master volume", 0, 1, 0.6f, 7, "l") \
  X(filter_type, "Filter", "Type", 0, 4, 2, -1, "Off|Low 12|Low 24|Band 12|High 12") \
  X(cutoff, "Filter", "Cutoff (Hz)", 20, 18000, 3000, 74, "e") \
  X(reso, "Filter", "Resonance", 0, 1, 0.2f, 71, "l") \
  X(drive, "Filter", "Drive", 0, 1, 0, 31, "l") \
  X(env_cutoff, "Filter", "Envelope 2 (octaves)", -8, 8, 2, 75, "l") \
  X(key_cutoff, "Filter", "Key tracking", 0, 1, 0.3f, -1, "l") \
  X(env1_a, "Env 1 volume", "Attack (s)", 0.001f, 10, 0.003f, 73, "e") \
  X(env1_d, "Env 1 volume", "Decay (s)", 0.005f, 10, 0.4f, 80, "e") \
  X(env1_s, "Env 1 volume", "Sustain", 0, 1, 0.8f, 81, "l") \
  X(env1_r, "Env 1 volume", "Release (s)", 0.005f, 10, 0.2f, 72, "e") \
  X(velocity, "Env 1 volume", "Velocity", 0, 1, 0.6f, -1, "l") \
  X(env2_a, "Env 2", "Attack (s)", 0.001f, 10, 0.003f, 82, "e") \
  X(env2_d, "Env 2", "Decay (s)", 0.005f, 10, 0.5f, 83, "e") \
  X(env2_s, "Env 2", "Sustain", 0, 1, 0.2f, 84, "l") \
  X(env2_r, "Env 2", "Release (s)", 0.005f, 10, 0.3f, 85, "e") \
  X(env2_pos1, "Env 2", "To osc 1 position", -1, 1, 0, 86, "l") \
  X(env2_pos2, "Env 2", "To osc 2 position", -1, 1, 0, 87, "l") \
  X(lfo1_rate, "LFOs", "LFO 1 rate (Hz)", 0.02f, 30, 4, 76, "e") \
  X(lfo1_shape, "LFOs", "LFO 1 shape", 0, 3, 0, -1, SHAPES) \
  X(lfo1_target, "LFOs", "LFO 1 target", 0, 5, 0, -1, TARGETS) \
  X(lfo1_amount, "LFOs", "LFO 1 amount", 0, 1, 0.2f, 77, "l") \
  X(lfo2_rate, "LFOs", "LFO 2 rate (Hz)", 0.02f, 30, 0.3f, 78, "e") \
  X(lfo2_shape, "LFOs", "LFO 2 shape", 0, 3, 1, -1, SHAPES) \
  X(lfo2_target, "LFOs", "LFO 2 target", 0, 5, 0, -1, TARGETS) \
  X(lfo2_amount, "LFOs", "LFO 2 amount", 0, 1, 0.2f, 79, "l") \
  X(bend, "LFOs", "Pitch bend range", 0, 24, 2, -1, "i")

enum Param {
#define X(id, page, label, lo, hi, def, cc, kind) P_##id,
  PARAMS
#undef X
  PARAM_COUNT
};
struct ParamInfo { const char *id, *page, *label; float lo, hi, def; int cc; const char *kind; };
extern const ParamInfo PARAM[PARAM_COUNT];
