"""The few SDL2 and SDL2_ttf calls we need, through ctypes. dArkOS has both libraries."""

import ctypes as C
import ctypes.util
import os
from collections import OrderedDict

P, I, U32, U8 = C.c_void_p, C.c_int, C.c_uint32, C.c_uint8


class Rect(C.Structure):
    _fields_ = [("x", I), ("y", I), ("w", I), ("h", I)]


class Color(C.Structure):
    _fields_ = [("r", U8), ("g", U8), ("b", U8), ("a", U8)]


class Surface(C.Structure):
    _fields_ = [("flags", U32), ("format", P), ("w", I), ("h", I)]


class Guid(C.Structure):
    _fields_ = [("data", U8 * 16)]


def _load(name, soname):
    for candidate in (soname, ctypes.util.find_library(name)):
        try:
            if candidate:
                return C.CDLL(candidate)
        except OSError:
            pass
    raise SystemExit("Missing library: %s" % soname)


sdl = _load("SDL2-2.0", "libSDL2-2.0.so.0")
ttf = _load("SDL2_ttf-2.0", "libSDL2_ttf-2.0.so.0")


def _sig(lib, name, res, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = res, list(args)
    return fn


Init = _sig(sdl, "SDL_Init", I, U32)
Quit = _sig(sdl, "SDL_Quit", None)
GetError = _sig(sdl, "SDL_GetError", C.c_char_p)
SetHint = _sig(sdl, "SDL_SetHint", I, C.c_char_p, C.c_char_p)
GetTicks = _sig(sdl, "SDL_GetTicks", U32)
CreateWindow = _sig(sdl, "SDL_CreateWindow", P, C.c_char_p, I, I, I, I, U32)
CreateRenderer = _sig(sdl, "SDL_CreateRenderer", P, P, I, U32)
LogicalSize = _sig(sdl, "SDL_RenderSetLogicalSize", I, P, I, I)
SetDrawColor = _sig(sdl, "SDL_SetRenderDrawColor", I, P, U8, U8, U8, U8)
Clear = _sig(sdl, "SDL_RenderClear", I, P)
FillRect = _sig(sdl, "SDL_RenderFillRect", I, P, C.POINTER(Rect))
DrawLines = _sig(sdl, "SDL_RenderDrawLines", I, P, P, I)
Copy = _sig(sdl, "SDL_RenderCopy", I, P, P, C.POINTER(Rect), C.POINTER(Rect))
Present = _sig(sdl, "SDL_RenderPresent", None, P)
ReadPixels = _sig(sdl, "SDL_RenderReadPixels", I, P, P, U32, P, I)
TextureFromSurface = _sig(sdl, "SDL_CreateTextureFromSurface", P, P, C.POINTER(Surface))
TextureColor = _sig(sdl, "SDL_SetTextureColorMod", I, P, U8, U8, U8)
DestroyTexture = _sig(sdl, "SDL_DestroyTexture", None, P)
FreeSurface = _sig(sdl, "SDL_FreeSurface", None, C.POINTER(Surface))
WaitEvent = _sig(sdl, "SDL_WaitEventTimeout", I, P, I)
PollEvent = _sig(sdl, "SDL_PollEvent", I, P)
ShowCursor = _sig(sdl, "SDL_ShowCursor", I, I)
NumJoysticks = _sig(sdl, "SDL_NumJoysticks", I)
IsController = _sig(sdl, "SDL_IsGameController", I, I)
OpenController = _sig(sdl, "SDL_GameControllerOpen", P, I)
AddMapping = _sig(sdl, "SDL_GameControllerAddMapping", I, C.c_char_p)
DeviceGuid = _sig(sdl, "SDL_JoystickGetDeviceGUID", Guid, I)
TtfInit = _sig(ttf, "TTF_Init", I)
OpenFont = _sig(ttf, "TTF_OpenFont", P, C.c_char_p, I)
SizeText = _sig(ttf, "TTF_SizeUTF8", I, P, C.c_char_p, C.POINTER(I), C.POINTER(I))
RenderText = _sig(ttf, "TTF_RenderUTF8_Blended", C.POINTER(Surface), P, C.c_char_p, Color)

# The button layout of the RK3326 handhelds, for pads missing from the database.
FALLBACK_PAD = ("%s,pad,x:b2,a:b1,b:b0,y:b3,back:b12,start:b13,dpleft:b10,dpdown:b9,"
                "dpright:b11,dpup:b8,leftshoulder:b4,lefttrigger:b6,rightshoulder:b5,"
                "righttrigger:b7,leftstick:b14,rightstick:b15,leftx:a0,lefty:a1,"
                "rightx:a2,righty:a3,platform:Linux,")
W, H = 640, 480


class Screen:
    def __init__(self, title, fonts, windowed):
        if Init(0x20 | 0x2000) != 0 or TtfInit() != 0:          # video, game controller
            raise SystemExit("SDL failed to start: %s" % GetError().decode())
        self.window = CreateWindow(title.encode(), 0x2FFF0000, 0x2FFF0000, W, H, 4 | (0 if windowed else 0x1001))
        self.ren = self.window and (CreateRenderer(self.window, -1, 4 | 2) or CreateRenderer(self.window, -1, 1))
        if not self.ren:
            raise SystemExit("Cannot open the screen: %s" % GetError().decode())
        LogicalSize(self.ren, W, H)
        if not windowed:
            ShowCursor(0)
        self.folder, self.fonts, self.textures = fonts, {}, OrderedDict()
        for i in range(NumJoysticks()):
            self.add_pad(i)

    def add_pad(self, index):
        if not IsController(index):
            AddMapping((FALLBACK_PAD % "".join("%02x" % b for b in DeviceGuid(index).data)).encode())
        OpenController(index)

    def font(self, px, bold):
        if (px, bold) not in self.fonts:
            path = os.path.join(self.folder, "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
            self.fonts[px, bold] = OpenFont(path.encode(), px)
            if not self.fonts[px, bold]:
                raise SystemExit("Missing font: %s" % path)
        return self.fonts[px, bold]

    def measure(self, text, px, bold=False):
        w, h = I(), I()
        SizeText(self.font(px, bold), text.encode("utf-8", "replace"), C.byref(w), C.byref(h))
        return w.value

    def text(self, x, y, text, px, color, bold=False, right=False):
        """right: x is where the text ends."""
        if not text.strip():
            return
        key = (text, px, bold)
        hit = self.textures.pop(key, None)
        if not hit:
            surf = RenderText(self.font(px, bold), text.encode("utf-8", "replace"), Color(255, 255, 255, 255))
            if not surf:
                return
            hit = (TextureFromSurface(self.ren, surf), surf.contents.w, surf.contents.h)
            FreeSurface(surf)
            if len(self.textures) > 250:
                DestroyTexture(self.textures.popitem(last=False)[1][0])
        self.textures[key] = hit        # the newest again
        TextureColor(hit[0], *color)
        Copy(self.ren, hit[0], None, C.byref(Rect(int(x) - (hit[1] if right else 0), int(y), hit[1], hit[2])))

    def fill(self, x, y, w, h, color):
        SetDrawColor(self.ren, color[0], color[1], color[2], 255)
        FillRect(self.ren, C.byref(Rect(int(x), int(y), int(w), int(h))))

    def lines(self, points, color):
        SetDrawColor(self.ren, color[0], color[1], color[2], 255)
        for down in (0, 1):             # two pixels thick
            flat = [v for x, y in points for v in (int(x), int(y) + down)]
            DrawLines(self.ren, (I * len(flat))(*flat), len(points))

    def clear(self, color):
        SetDrawColor(self.ren, color[0], color[1], color[2], 255)
        Clear(self.ren)

    def show(self):
        Present(self.ren)

    def pixels(self):
        """The picture as RGB bytes, for the tests."""
        buf = C.create_string_buffer(W * H * 3)
        ReadPixels(self.ren, None, 0x17101803, buf, W * 3)
        return buf.raw


KEYS = {0x4000004F: "right", 0x40000050: "left", 0x40000051: "down", 0x40000052: "up", 13: "a", 27: "b",
        0x4000004B: "l1", 0x4000004E: "r1", 0x4000003A: "start", 0x4000003B: "y", 0x4000003C: "x",
        0x4000003D: "select", 45: "l2", 61: "r2"}               # Page Up/Down, F1 to F4, - and =
PAD = {0: "a", 1: "b", 2: "x", 3: "y", 4: "select", 6: "start", 9: "l1", 10: "r1",
       11: "up", 12: "down", 13: "left", 14: "right"}
REPEAT = {"up", "down", "left", "right"}


class Input:
    """Turns SDL events into (name, state). state: how often it came while held, from 0; None: let go."""

    def __init__(self, screen):
        self.screen, self.buf = screen, C.create_string_buffer(128)
        self.down, self.held = set(), {}

    def _set(self, name, pressed, out):
        if pressed and name not in self.down:
            self.down.add(name)
            out.append(("quit", 0) if {"start", "select"} <= self.down else (name, 0))
            if name in REPEAT:
                self.held = {name: [GetTicks() + 350, 1]}
        elif not pressed and name in self.down:
            self.down.discard(name)
            self.held.pop(name, None)
            out.append((name, None))

    def get(self, wait):
        out = []
        more = WaitEvent(self.buf, min(wait, 30) if self.held else wait)
        while more:
            b = self.buf.raw
            kind = int.from_bytes(b[0:4], "little")
            if kind == 0x100:
                out.append(("quit", 0))
            elif kind in (0x651, 0x652) and b[12] in PAD:
                self._set(PAD[b[12]], kind == 0x651, out)
            elif kind == 0x650 and b[12] in (4, 5):             # the triggers
                value = int.from_bytes(b[16:18], "little", signed=True)
                if value > 16000 or value < 8000:
                    self._set("l2" if b[12] == 4 else "r2", value > 16000, out)
            elif kind == 0x653:
                self.screen.add_pad(int.from_bytes(b[8:12], "little"))
            elif kind in (0x300, 0x301) and not b[13]:          # keys; their own repeat is not ours
                name = KEYS.get(int.from_bytes(b[20:24], "little"))
                if name:
                    self._set(name, kind == 0x300, out)
            more = PollEvent(self.buf)
        now = GetTicks()
        for name, entry in self.held.items():
            if now >= entry[0]:
                out.append((name, entry[1]))
                entry[0], entry[1] = now + 45, entry[1] + 1
        return out
