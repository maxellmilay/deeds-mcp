"""verify_in_deeds: runs a circuit in DEEDS's own animation, on an invisible desktop, and compares it with the simulator.

DEEDS has no interface for this, so the tool works its window: it starts the animation, clicks the switches and clocks at
the positions stored in the file and reads the digits drawn in the output boxes. Everything is sent to one private DEEDS
process with window messages; the user's screen, mouse and other DEEDS windows are not involved.
"""
from __future__ import annotations

from pathlib import Path
import random
import shutil
import subprocess
import tempfile
import threading
import time

from PIL import Image

from .analysis import check_circuit
from .app import RUNS_DEEDS, mcp
from .common import new_png
from .desktop import batch_report, circuit_file, deeds_exe, hidden_process
from .pbs import BUTTON, DIPS, Circuit, show
from .sim import run_circuit

MAX_STEPS = 200


class Refused(ValueError):
    """DEEDS itself reports that the circuit cannot be simulated."""


# Centre of a part's icon in pixels inside the drawing area, from its position in the file (5 pixels per grid unit).
SWITCH, SINK = (87, 47), (77, 47)
LEVER = 81, 67  # of a dip switch; its y is that of the pin
PLAY = 403, 11  # the button that starts the animation, relative to the first toolbar


class Window:
    """The DEEDS main window of one process. Every method must run in a thread that is on the process's desktop."""

    def __init__(self, desktop: int, pid: int):
        import ctypes as C
        from ctypes import wintypes as W
        self.C, self.W, self.pid = C, W, pid
        self.user, self.gdi = user, gdi = C.WinDLL("user32", use_last_error=True), C.WinDLL("gdi32", use_last_error=True)
        self.visit = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
        for lib, name, result, args in (
                (user, "SetThreadDesktop", W.BOOL, [W.HANDLE]), (user, "EnumDesktopWindows", W.BOOL, [W.HANDLE, self.visit, W.LPARAM]),
                (user, "EnumChildWindows", W.BOOL, [W.HWND, self.visit, W.LPARAM]), (user, "GetClassNameW", C.c_int, [W.HWND, W.LPWSTR, C.c_int]),
                (user, "GetWindowThreadProcessId", W.DWORD, [W.HWND, C.POINTER(W.DWORD)]), (user, "IsWindowVisible", W.BOOL, [W.HWND]),
                (user, "GetWindowRect", W.BOOL, [W.HWND, C.POINTER(W.RECT)]), (user, "PostMessageW", W.BOOL, [W.HWND, W.UINT, W.WPARAM, W.LPARAM]),
                (user, "SetWindowPos", W.BOOL, [W.HWND, W.HWND, C.c_int, C.c_int, C.c_int, C.c_int, W.UINT]),
                (user, "ShowWindow", W.BOOL, [W.HWND, C.c_int]), (user, "GetDC", W.HDC, [W.HWND]), (user, "ReleaseDC", C.c_int, [W.HWND, W.HDC]), (user, "PrintWindow", W.BOOL, [W.HWND, W.HDC, W.UINT]),
                (gdi, "CreateCompatibleDC", W.HDC, [W.HDC]), (gdi, "CreateCompatibleBitmap", W.HBITMAP, [W.HDC, C.c_int, C.c_int]),
                (gdi, "SelectObject", W.HANDLE, [W.HDC, W.HANDLE]), (gdi, "DeleteDC", W.BOOL, [W.HDC]), (gdi, "DeleteObject", W.BOOL, [W.HANDLE]),
                (gdi, "GetDIBits", C.c_int, [W.HDC, W.HBITMAP, W.UINT, W.UINT, C.c_void_p, C.c_void_p, W.UINT])):
            f = getattr(lib, name)
            f.restype, f.argtypes = result, args
        if not user.SetThreadDesktop(desktop):
            raise C.WinError(C.get_last_error())
        self.desktop = desktop

    def _list(self, enumerate_, parent) -> list[int]:
        found: list[int] = []
        enumerate_(parent, self.visit(lambda h, _: found.append(h) or True), 0)
        return [h for h in found if self.user.IsWindowVisible(h)]

    def kind(self, h: int) -> str:
        text = self.C.create_unicode_buffer(100)
        self.user.GetClassNameW(h, text, 100)
        return text.value

    def rect(self, h: int) -> tuple[int, int, int, int]:
        r = self.W.RECT()
        self.user.GetWindowRect(h, self.C.byref(r))
        return r.left, r.top, r.right, r.bottom

    def top(self, kind: str) -> int | None:
        for h in self._list(self.user.EnumDesktopWindows, self.desktop):
            pid = self.W.DWORD()
            self.user.GetWindowThreadProcessId(h, self.C.byref(pid))
            if pid.value == self.pid and self.kind(h) == kind:
                return h
        return None

    def children(self, main: int, kind: str) -> list[int]:
        """Child windows of a class, from top to bottom."""
        return sorted((h for h in self._list(self.user.EnumChildWindows, main) if self.kind(h) == kind), key=lambda h: self.rect(h)[1])

    def click(self, h: int, x: int, y: int) -> None:
        for message, buttons in ((0x200, 0), (0x201, 1), (0x202, 0)):  # mouse move, left button down, up
            self.user.PostMessageW(h, message, buttons, (y & 0xFFFF) << 16 | x & 0xFFFF)

    def mouse(self, h: int, x: int, y: int, down: bool) -> None:
        """Press the left mouse button at x, y, or let it go."""
        for message, held in ((0x200, 0), (0x201, 1)) if down else ((0x202, 0),):
            self.user.PostMessageW(h, message, held, (y & 0xFFFF) << 16 | x & 0xFFFF)

    def resize(self, h: int, width: int, height: int) -> None:
        self.user.ShowWindow(h, 1)  # it starts maximised
        self.user.SetWindowPos(h, None, 0, 0, width, height, 0x0416)  # keep position and order; not limited to the screen size

    def picture(self, h: int) -> Image.Image:
        for _ in range(10):  # Windows sometimes refuses while it is busy
            if (im := self._picture(h)) is not None:
                return im
            time.sleep(0.2)
        raise ValueError("Could not read the DEEDS window.")

    def _picture(self, h: int) -> Image.Image | None:
        left, top, right, bottom = self.rect(h)
        w, q = right - left, bottom - top
        screen = self.user.GetDC(None)
        dc, bitmap = self.gdi.CreateCompatibleDC(screen), self.gdi.CreateCompatibleBitmap(screen, w, q)
        old = self.gdi.SelectObject(dc, bitmap)
        try:
            self.user.PrintWindow(h, dc, 0)  # flag 2 would leave out what lies beyond the edge of the screen
            self.gdi.SelectObject(dc, old)
            head = (self.C.c_uint32 * 10)(40, w, -q & 0xFFFFFFFF, 1 | 32 << 16)
            data = self.C.create_string_buffer(w * q * 4)
            if not self.gdi.GetDIBits(dc, bitmap, 0, q, data, head, 0):
                return None
        finally:
            self.gdi.DeleteDC(dc)
            self.gdi.DeleteObject(bitmap)
            self.user.ReleaseDC(None, screen)
        return Image.frombuffer("RGB", (w, q), data, "raw", "BGRX", 0, 1).copy()


def digit(im: Image.Image, x: int, y: int) -> str:
    """What an output box centred at x, y shows: '0' or '1' (drawn in blue), 'X' (two red dashes) or '?'."""
    if not (12 <= x < im.width - 12 and 12 <= y < im.height - 12):
        return "?"
    box = im.crop((x - 10, y - 10, x + 11, y + 11))
    px = box.load()
    blue = [sum(1 for v in range(21) if (c := px[u, v])[2] > 200 and c[0] < 90 and c[1] < 90) for u in range(21)]
    if max(blue[9:12]) >= 11:
        return "1"
    if min(max(blue[4:7]), max(blue[14:17])) >= 6:
        return "0"
    red = sum(1 for u in range(21) for v in range(21) if (c := px[u, v])[0] > 200 and c[1] < 190 and c[2] < 190)
    return "X" if red >= 6 and not any(blue) else "?"


def default_steps(c: Circuit) -> list[dict[str, int]]:
    """Every input combination, or a random sample of 32 of them. With clocks: reset, then 16 clock cycles with random inputs."""
    rnd, names = random.Random(1), [i.name for i in c.inputs]
    if not (c.ffs or c.clocks or any(u not in c.comb_libs for u in c.libs)):
        n = len(names)
        rows = range(1 << n) if n <= 5 else [0, (1 << n) - 1, *(rnd.getrandbits(n) for _ in range(30 if n <= 20 else 14))]
        return [{name: r >> (n - 1 - k) & 1 for k, name in enumerate(names)} for r in rows]
    asynchronous = {c.ff_net(f, pin) for f in c.ffs for pin in ("pr", "clr")} | {c.lib_net(u, "CL'") for u in c.libs if u not in c.comb_libs}
    resets = [i.name for i in c.inputs if c.net(i, 0) in asynchronous]
    others = [n for n in names if n not in resets and n.upper() not in ("HIGH", "LOW")]
    steps: list[dict[str, int]] = [{**{n: 0 for n in names}, **{n: 1 for n in names if n.upper() == "HIGH"}}]
    steps += [{n: 1} for n in resets]
    for k in range(16):
        steps.append({n: rnd.getrandbits(1) for n in others})
        steps += [{ck.name: 1 for ck in c.clocks}, {ck.name: 0 for ck in c.clocks}]
        if k == 9 and resets:
            steps += [{resets[0]: 0}, {resets[0]: 1}]
    if any(u.kind.startswith("LIB_LATCH") for u in c.libs):  # latches react to the order of changes, so make one at a time
        steps = steps[:1] + [{k: v} for s in steps[1:] for k, v in s.items()]
    return [s for s in steps if s][:MAX_STEPS]


def play(w: Window, c: Circuit, steps: list[dict[str, int]], expected: list[dict[str, str]], seconds: float, out_png: str) -> tuple[list[dict[str, str]], bool]:
    """Run the animation. Returns the outputs after each step (element 0 is the state before the first one) and whether DEEDS warned."""
    end = time.monotonic() + seconds

    def wait(what, limit: float, message: str):
        stop = time.monotonic() + limit
        while not (got := what()):
            if time.monotonic() > stop:
                raise ValueError(message)
            time.sleep(0.05)
        return got

    log: list[dict[str, str]] = []
    main = wait(lambda: w.top("TDeedsDcsMainForm"), 15, "DEEDS did not open its window.")
    canvas = wait(lambda: w.children(main, "TScrollBox"), 5, "Could not find the drawing area of DEEDS.")[-1]
    time.sleep(0.8)
    size = 5 * max(p.x for p in c.outputs) + 200, 5 * max(p.y for p in c.outputs + c.inputs + c.clocks) + 200

    if size[0] * size[1] > 40_000_000:
        raise ValueError("The circuit is too large.")

    def look() -> Image.Image:
        im = w.picture(canvas)
        if len(log) and im.height < size[1] and w.children(main, "TStringGrid"):  # DEEDS has opened its list of warnings below
            left, top, right, bottom = w.rect(main)
            w.resize(main, right - left, bottom - top + size[1] - im.height + 20)
            time.sleep(0.3)
            im = w.picture(canvas)
        return im

    def outputs(im: Image.Image) -> dict[str, str]:
        return {o.name: digit(im, 5 * o.x + SINK[0], 5 * o.y + SINK[1]) for o in c.outputs}

    def spot(p) -> tuple[int, int]:
        """Where to click a switch, button, clock or one switch of a dip switch."""
        dx, dy = LEVER if p.code in DIPS else SWITCH
        return 5 * p.x + dx, 5 * p.y + dy

    def icon(im: Image.Image, p) -> bytes:
        x, y = spot(p)
        return im.crop((x - 12, y - 12, x + 20, y + 12)).tobytes()

    stop = time.monotonic() + 20
    while True:  # a click is lost while DEEDS is still busy opening the file; once the animation runs, the button is disabled
        w.click(w.children(main, "TToolBar")[0], *PLAY)
        time.sleep(0.4)
        w.resize(main, max(700, size[0] + 60), size[1] + 260)  # the drawing area is about 20 x 175 pixels smaller
        again = time.monotonic() + 2
        while "?" in outputs(im := look()).values() and time.monotonic() < again:
            if w.top("TMessageForm"):
                raise Refused("It opens, but DEEDS found errors in the circuit and refuses to simulate it.")
            time.sleep(0.1)
        if "?" not in outputs(im).values():
            break
        if time.monotonic() > stop:
            raise ValueError("Could not read the outputs in the DEEDS window. Its zoom or its toolbars may have been changed.")
    if c.clocks:  # clocks must only move when clicked
        before = icon(im, c.clocks[0])
        for _ in range(12):
            time.sleep(0.1)
            if icon(look(), c.clocks[0]) != before:
                raise ValueError("The automatic clock of DEEDS is on. Turn it off in DEEDS (the button next to the speed) and try again.")

    def settled(want: dict[str, str]) -> tuple[Image.Image, dict[str, str]]:
        """The outputs once they agree with the simulator, or after a second in which they did not."""
        stop = time.monotonic() + 1
        im = look()
        got = outputs(im)
        while True:
            last, im = got, look()
            got = outputs(im)
            if got == last and (got == want or time.monotonic() > stop) or time.monotonic() > stop + 1:
                return im, got

    level = {p.name: 0 for p in c.inputs + c.clocks}
    parts = {p.name: p for p in c.inputs + c.clocks}
    im, got = settled(expected[0])
    log.append(got)
    idle = {p.name: icon(im, p) for p in c.inputs if p.code == BUTTON}

    def push(p, value: int) -> None:
        """A push-button is 1 while it is held down. If something else is clicked meanwhile, it looks released but stays at 1, and DEEDS
        ignores the release; it also ignores one that follows the press at once. So press it again, and hold it briefly."""
        w.mouse(canvas, *spot(p), True)
        wait(lambda: icon(look(), p) != idle[p.name], 4, f"DEEDS did not react to pressing {p.name}.")
        time.sleep(0.1)
        if not value:
            w.mouse(canvas, *spot(p), False)
            wait(lambda: icon(look(), p) == idle[p.name], 4, f"DEEDS did not react to releasing {p.name}.")

    for step, want in zip(steps, expected[1:]):
        for name, value in step.items():
            if value == level[name]:
                continue
            p, before = parts[name], icon(im, parts[name])
            if p.code == BUTTON:
                push(p, value)
                level[name] = value
                continue
            for _ in range(2):
                w.click(canvas, *spot(p))
                stop = time.monotonic() + 4  # patient, because a second click after a slow first one would undo it
                while (changed := icon(look(), p) != before) is False and time.monotonic() < stop:
                    time.sleep(0.02)
                if changed:
                    break
            else:
                raise ValueError(f"DEEDS did not react to a click on {name}.")
            level[name] = value
        im, got = settled(want)
        log.append(got)
        if time.monotonic() > end:
            break
    if out_png:
        im.crop((0, 0, *size)).save(out_png)
    return log, bool(w.children(main, "TStringGrid"))


@mcp.tool(title="Verify in DEEDS", annotations=RUNS_DEEDS)
def verify_in_deeds(path: str, steps: list[dict[str, int]] = [], out_png: str = "", max_seconds: int = 45) -> dict:
    """Test a circuit in the real DEEDS program: does it open, is it wired completely, and does its animation do what the
    simulator says? Use this before giving a .pbs file to the user. Windows with DEEDS only; it runs out of sight, on a copy.

    steps: switch and clock values to apply one after another, as in simulate, e.g. [{"R": 0}, {"R": 1, "D": 1}, {"CLK": 1},
    {"CLK": 0}]. All switches and clocks start at 0, as in DEEDS. Without steps, it tries every input combination (a sample
    above 5 inputs); a circuit with clocks is reset and then clocked 16 times with random inputs. At most 200 steps.
    verdict: "pass", "fail" or "incomplete" (see why). mismatches lists the steps where DEEDS and the simulator differ;
    X means unknown, which DEEDS shows as "--". The comparison finds circuits that DEEDS treats differently from the
    simulator; compare deeds_outputs with what the user asked for to know that the design itself is right.
    deeds_warning appears if DEEDS warned about unknown signals on the way (normal before a reset).
    out_png: optional new file for a picture of the DEEDS drawing after the last step.
    """
    exe, target = deeds_exe(), circuit_file(path)
    c = Circuit(target)
    issues = check_circuit(target)["issues"]
    result = {"verdict": "fail", "opens_in_deeds": False, "wiring_problems": issues}
    if batch_report(exe, target, 15) is None:
        return result | {"why": "DEEDS could not load the file."}
    result["opens_in_deeds"] = True
    if c.unsupported:
        return result | {"verdict": "incomplete", "why": "It opens, but the simulator does not support: " + ", ".join(sorted({p.title for p in c.unsupported}))}
    if not c.outputs:
        return result | {"verdict": "incomplete", "why": "It opens, but it has no outputs to read."}
    names = [p.name for p in c.inputs + c.clocks]
    picture = str(new_png(out_png)) if out_png else ""
    if len(set(names)) < len(names) or len({o.name for o in c.outputs}) < len(c.outputs):
        raise ValueError("Two switches or two outputs have the same name; use rename_labels first.")
    steps = steps or default_steps(c)
    if len(steps) > MAX_STEPS:
        raise ValueError(f"At most {MAX_STEPS} steps")
    for s in steps:
        for name, v in s.items():
            if name not in names or v not in (0, 1):
                raise ValueError(f"Bad step value {name}={v}. Switches and clocks: {', '.join(names)}; values 0 or 1")
    start = {n: 0 for n in names}
    expected = [{k: show(v) for k, v in e["outputs"].items()} for e in run_circuit(c, [start, *steps])]
    done: dict = {}

    def work(desktop: int, pid: int) -> None:
        try:
            done["log"], done["warned"] = play(Window(desktop, pid), c, steps, expected, max_seconds, picture)
        except Refused as e:
            done["refused"] = str(e)
        except (OSError, ValueError) as e:
            done["error"] = str(e)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        copy = shutil.copy(target, tmp)
        with hidden_process(subprocess.list2cmdline([exe, str(copy)])) as (desktop, pid, _):
            thread = threading.Thread(target=work, args=(desktop, pid), daemon=True)  # a desktop is set per thread
            thread.start()
            thread.join(max_seconds + 40)
    if "refused" in done:
        return result | {"why": done["refused"]}
    if "log" not in done:
        return result | {"verdict": "incomplete", "why": "It opens, but the animation could not be tested: " + done.get("error", "DEEDS did not respond.")}
    log = done["log"]
    rows = [{"step": k, "applied": s, "deeds": got, "simulator": want}
            for k, (s, got, want) in enumerate(zip([start, *steps], log, expected))]
    # Where only the simulator says "unknown", DEEDS has picked a value, which is not a contradiction.
    wrong = [r for r in rows if any(r["simulator"][o] != "X" and v != r["simulator"][o] for o, v in r["deeds"].items())]
    unknown = sorted({o for r in rows[-1:] for o, v in r["deeds"].items() if v == "X"})
    complete = len(log) == len(steps) + 1
    why = (f"DEEDS and the simulator differ in {len(wrong)} of {len(rows)} steps." if wrong else
           "Some pins are not connected; see wiring_problems." if issues else
           f"Outputs still unknown at the end: {', '.join(unknown)}." if unknown else
           f"Stopped after {len(log) - 1} of {len(steps)} steps, because max_seconds was reached." if not complete else
           f"Opened in DEEDS, and all outputs matched the simulator in all {len(rows)} steps.")
    return result | {
        "verdict": "fail" if wrong or issues else "incomplete" if unknown or not complete else "pass", "why": why,
        "steps_run": len(log) - 1, "mismatches": wrong[:20], "deeds_outputs": [{"applied": r["applied"], "outputs": r["deeds"]} for r in rows],
        **({"deeds_warning": "One or more invalid input signals (Unknown or High Z)"} if done["warned"] else {}),
        **({"picture": picture} if picture else {}),
    }
