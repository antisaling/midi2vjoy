"""Read the 8BitDo accessory through Windows Raw Input."""

import ctypes
from ctypes import wintypes
import time


KEYBOARD_IDS = ("vid_2dc8&pid_5200", "vid_2dc8&pid_5201")  # USB cable and receiver
KICK_KEYS = {(0x03, 0), (0x08, 0)}  # @ and & require Shift+2 and Shift+7
SHIFT_KEYS = {(0x2A, 0), (0x36, 0)}
KICK_PULSE_SECONDS = 0.030
WM_INPUT = 0x00FF
RID_INPUT = 0x10000003
RIDI_DEVICENAME = 0x20000007
RIDEV_REMOVE = 0x00000001
RIDEV_INPUTSINK = 0x00000100
RI_KEY_BREAK = 0x01
RI_KEY_PREFIX = 0x06
UINT_ERROR = wintypes.UINT(-1).value


class RawInputDevice(ctypes.Structure):
    _fields_ = [
        ("page", wintypes.USHORT),
        ("usage", wintypes.USHORT),
        ("flags", wintypes.DWORD),
        ("window", wintypes.HWND),
    ]


class RawInputHeader(ctypes.Structure):
    _fields_ = [
        ("kind", wintypes.DWORD),
        ("size", wintypes.DWORD),
        ("device", wintypes.HANDLE),
        ("wparam", wintypes.WPARAM),
    ]


class RawKeyboard(ctypes.Structure):
    _fields_ = [
        ("scan", wintypes.USHORT),
        ("flags", wintypes.USHORT),
        ("reserved", wintypes.USHORT),
        ("virtual_key", wintypes.USHORT),
        ("message", wintypes.UINT),
        ("extra", wintypes.ULONG),
    ]


class KeyboardInput(ctypes.Structure):
    _fields_ = [("header", RawInputHeader), ("key", RawKeyboard)]


user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.CreateWindowExW.argtypes = [
    wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID,
]
user32.CreateWindowExW.restype = wintypes.HWND
user32.DestroyWindow.argtypes = [wintypes.HWND]
user32.DestroyWindow.restype = wintypes.BOOL
user32.RegisterRawInputDevices.argtypes = [
    ctypes.POINTER(RawInputDevice), wintypes.UINT, wintypes.UINT,
]
user32.RegisterRawInputDevices.restype = wintypes.BOOL
user32.PeekMessageW.argtypes = [
    ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT,
    wintypes.UINT, wintypes.UINT,
]
user32.PeekMessageW.restype = wintypes.BOOL
user32.DefWindowProcW.argtypes = [
    wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM,
]
user32.DefWindowProcW.restype = wintypes.LPARAM
user32.GetRawInputData.argtypes = [
    wintypes.HANDLE, wintypes.UINT, wintypes.LPVOID,
    ctypes.POINTER(wintypes.UINT), wintypes.UINT,
]
user32.GetRawInputData.restype = wintypes.UINT
user32.GetRawInputDeviceInfoW.argtypes = [
    wintypes.HANDLE, wintypes.UINT, wintypes.LPVOID,
    ctypes.POINTER(wintypes.UINT),
]
user32.GetRawInputDeviceInfoW.restype = wintypes.UINT


def accessory_keyboard_name(device):
    if not device:
        return None
    length = wintypes.UINT()
    user32.GetRawInputDeviceInfoW(device, RIDI_DEVICENAME, None, ctypes.byref(length))
    if not length.value:
        return None
    name = ctypes.create_unicode_buffer(length.value)
    result = user32.GetRawInputDeviceInfoW(
        device, RIDI_DEVICENAME, name, ctypes.byref(length)
    )
    if result != UINT_ERROR:
        interface = name.value.lower().partition("#")[2].partition("#")[0]
        if interface.startswith(KEYBOARD_IDS):
            return interface


class AccessoryInput:
    def __enter__(self):
        self.pressed_keys = set()
        # A message-only window receives input while the game or lesson has focus.
        self.window = user32.CreateWindowExW(
            0, "STATIC", None, 0, 0, 0, 0, 0, wintypes.HWND(-3), None, None, None
        )
        if not self.window:
            raise ctypes.WinError(ctypes.get_last_error())
        device = RawInputDevice(1, 6, RIDEV_INPUTSINK, self.window)
        if not user32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(device)):
            error = ctypes.WinError(ctypes.get_last_error())
            user32.DestroyWindow(self.window)
            raise error
        return self

    def __exit__(self, *exc):
        device = RawInputDevice(1, 6, RIDEV_REMOVE, None)
        user32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(device))
        user32.DestroyWindow(self.window)

    def events(self):
        message = wintypes.MSG()
        while user32.PeekMessageW(ctypes.byref(message), self.window, WM_INPUT, WM_INPUT, 1):
            data = KeyboardInput()
            size = wintypes.UINT(ctypes.sizeof(data))
            result = user32.GetRawInputData(
                message.lParam, RID_INPUT, ctypes.byref(data), ctypes.byref(size),
                ctypes.sizeof(RawInputHeader),
            )
            user32.DefWindowProcW(self.window, WM_INPUT, message.wParam, message.lParam)
            if result >= ctypes.sizeof(data) and result != UINT_ERROR:
                name = accessory_keyboard_name(data.header.device)
                if name:
                    key = data.key
                    yield name, (key.scan, key.flags & RI_KEY_PREFIX), not (key.flags & RI_KEY_BREAK)

    def kicks(self):
        for name, key, pressed in self.events():
            if key not in SHIFT_KEYS and key not in KICK_KEYS:
                continue
            source_key = (name, key)
            if not pressed:
                self.pressed_keys.discard(source_key)
            elif source_key not in self.pressed_keys:
                self.pressed_keys.add(source_key)
                if key in KICK_KEYS and any((name, shift) in self.pressed_keys for shift in SHIFT_KEYS):
                    yield key


def probe():
    with AccessoryInput() as accessory:
        print("Listening for 8BitDo key events. Press Ctrl+C to exit.", flush=True)
        while True:
            for name, (scan, prefix), pressed in accessory.events():
                action = "down" if pressed else "up"
                print(f"{time.strftime('%H:%M:%S')} {name} scan=0x{scan:02x} prefix=0x{prefix:02x} {action}", flush=True)
            time.sleep(0.001)


if __name__ == "__main__":
    try:
        probe()
    except KeyboardInterrupt:
        pass
