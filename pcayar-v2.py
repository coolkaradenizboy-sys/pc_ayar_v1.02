# -*- coding: utf-8 -*-
"""
PC Ayar Aracı v1.03  -  CMD menülü, genel PC / oyun optimizasyon aracı
Gereksinim: Windows 10/11 + Python 3.9+ (ek kütüphane gerekmez)

Yeni (v1.03):
  * Dengeli / Rekabetçi / Özel performans profilleri (gerçekten uygulanır)
  * Her ayar değiştirilmeden önce ilk değeri yedeklenir; "Her Şeyi Sıfırla"
    sadece bu aracın değiştirdiği ayarları geri alır
  * Geri yükleme noktası oluşturma, log dosyası, gelişmiş sistem bilgisi
"""
import os
import sys
import re
import json
import time
import ctypes
import subprocess
from ctypes import wintypes
from collections import Counter, OrderedDict

VERSION = "v1.03"
APP_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "PCAyarAraci")
CFG_FILE = os.path.join(APP_DIR, "ayarlar.json")
LOG_FILE = os.path.join(APP_DIR, "log.txt")
CF_NOWINDOW = 0x08000000 if os.name == "nt" else 0

COL = {
    "reset": "\033[0m", "cyan": "\033[96m", "yellow": "\033[93m",
    "green": "\033[92m", "red": "\033[91m", "gray": "\033[90m",
    "white": "\033[97m", "magenta": "\033[95m",
}


def clr(text, c):
    return f"{COL[c]}{text}{COL['reset']}"


# --------------------------------------------------------------------------
#  Genel yardımcılar
# --------------------------------------------------------------------------
CURRENT_CMD_COLOR = [None]


def enable_vt():
    try:
        k32 = ctypes.windll.kernel32
        h = k32.GetStdHandle(-11)
        mode = wintypes.DWORD()
        if k32.GetConsoleMode(h, ctypes.byref(mode)):
            k32.SetConsoleMode(h, mode.value | 0x0004)
    except Exception:
        pass


def apply_current_color():
    if CURRENT_CMD_COLOR[0]:
        os.system("color " + CURRENT_CMD_COLOR[0])


def cls():
    os.system("cls")
    apply_current_color()


def pause():
    try:
        input("\n  Devam için Enter...")
    except EOFError:
        pass


def load_cfg():
    try:
        with open(CFG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_cfg(cfg):
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        with open(CFG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def log(msg):
    try:
        os.makedirs(APP_DIR, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "  " + msg + "\n")
    except Exception:
        pass


def ask_yn(text):
    """Sadece E/e veya H/h kabul eder."""
    while True:
        try:
            a = input(f"\n  {text} (E/H): ").strip().lower()
        except EOFError:
            return False
        if a in ("e", "evet"):
            return True
        if a in ("h", "hayır", "hayir"):
            return False
        print("  Lütfen sadece 'E' (Evet) veya 'H' (Hayır) giriniz.")


def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def try_elevate():
    try:
        if getattr(sys, "frozen", False):
            params = " ".join(f'"{a}"' for a in sys.argv[1:])
        else:
            params = " ".join(f'"{a}"' for a in sys.argv)
        rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)
        return rc > 32
    except Exception:
        return False


def run_cmd(args, timeout=25):
    try:
        p = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=CF_NOWINDOW)
        return p.returncode, p.stdout.decode("utf-8", "ignore") + p.stderr.decode("utf-8", "ignore")
    except Exception as e:
        return 1, str(e)


def ps(cmd, timeout=25):
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8;" + cmd],
            stderr=subprocess.DEVNULL, timeout=timeout, creationflags=CF_NOWINDOW)
        return out.decode("utf-8", "ignore").strip()
    except Exception:
        return ""


# --------------------------------------------------------------------------
#  Banner
# --------------------------------------------------------------------------
PC_GLYPH_LEFT = [
    "██████╗  ██████╗",
    "██╔══██╗██╔════╝",
    "██████╔╝██║     ",
    "██╔═══╝ ██║     ",
    "██║     ╚██████╗",
    "╚═╝      ╚═════╝",
]

AYAR_GLYPH_RIGHT = [
    "  █████╗ ██╗   ██╗ █████╗ ██████╗ ",
    " ██╔══██╗╚██╗ ██╔╝██╔══██╗██╔══██╗",
    " ███████║ ╚████╔╝ ███████║██████╔╝",
    " ██╔══██║  ╚██╔╝  ██╔══██║██╔══██╗",
    " ██║  ██║   ██║   ██║  ██║██║  ██║",
    " ╚═╝  ╚═╝   ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═╝",
]


def banner():
    print()
    for l_row, r_row in zip(PC_GLYPH_LEFT, AYAR_GLYPH_RIGHT):
        print("  " + clr(l_row, "yellow") + clr(r_row, "cyan"))
    print()
    left_sub = f"PC AYAR ARACI {VERSION}"
    right_sub = "Instagram: @erd53_em"
    gap = max(2, 74 - len(left_sub) - len(right_sub))
    print("  " + clr(left_sub, "yellow") + (" " * gap) + clr(right_sub, "gray"))
    print()


# --------------------------------------------------------------------------
#  Kayıt defteri katmanı
# --------------------------------------------------------------------------
def _root(name):
    import winreg
    return winreg.HKEY_CURRENT_USER if name == "HKCU" else winreg.HKEY_LOCAL_MACHINE


def _rtype(t):
    import winreg
    return winreg.REG_DWORD if t == "dword" else winreg.REG_SZ


def reg_read(root, path, name):
    import winreg
    try:
        access = winreg.KEY_READ | winreg.KEY_WOW64_64KEY
        with winreg.OpenKey(_root(root), path, 0, access) as k:
            val, typ = winreg.QueryValueEx(k, name)
        if isinstance(val, (bytes, bytearray)):
            return None
        return {"v": val, "t": typ}
    except OSError:
        return None


def reg_write(root, path, name, typ, val):
    import winreg
    access = winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY
    with winreg.CreateKeyEx(_root(root), path, 0, access) as k:
        winreg.SetValueEx(k, name, 0, typ, val)


def reg_delete(root, path, name):
    import winreg
    try:
        access = winreg.KEY_SET_VALUE | winreg.KEY_WOW64_64KEY
        with winreg.OpenKey(_root(root), path, 0, access) as k:
            winreg.DeleteValue(k, name)
    except OSError:
        pass


# --------------------------------------------------------------------------
#  SystemParametersInfo yardımcıları
# --------------------------------------------------------------------------
def _spi():
    f = ctypes.windll.user32.SystemParametersInfoW
    f.argtypes = [ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
    f.restype = ctypes.c_int
    return f


def spi_get_int(code):
    v = ctypes.c_int(0)
    _spi()(code, 0, ctypes.byref(v), 0)
    return v.value


def spi_set_val(code, val):
    return _spi()(code, 0, val, 3)  # SPIF_UPDATEINIFILE | SPIF_SENDCHANGE


def spi_get_mouse():
    arr = (ctypes.c_int * 3)()
    _spi()(0x0003, 0, arr, 0)
    return [arr[0], arr[1], arr[2]]


def spi_set_mouse(vals):
    arr = (ctypes.c_int * 3)(*vals)
    return _spi()(0x0004, 0, arr, 3)


class ANIMATIONINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("iMinAnimate", ctypes.c_int)]


def get_minanimate():
    ai = ANIMATIONINFO(ctypes.sizeof(ANIMATIONINFO), 0)
    _spi()(0x0048, ctypes.sizeof(ai), ctypes.byref(ai), 0)
    return ai.iMinAnimate


def set_minanimate(on):
    ai = ANIMATIONINFO(ctypes.sizeof(ANIMATIONINFO), 1 if on else 0)
    return _spi()(0x0049, ctypes.sizeof(ai), ctypes.byref(ai), 3)


# --------------------------------------------------------------------------
#  Ayar (tweak) sınıfları
#  Her ayar: snapshot() -> ilk durumu al, restore(s) -> geri yükle,
#            apply(level) -> uygula, is_on() -> şu an uygulanmış mı
# --------------------------------------------------------------------------
HIGH = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
ULT = "e9a42b02-d5df-448d-aa00-03f14749eb61"


class RegTweak:
    def __init__(self, label, items, require_existing=False, restart=False):
        self.label = label
        self.items = items  # (root, path, name, "dword"/"sz", on_value)
        self.require_existing = require_existing
        self.restart = restart

    def snapshot(self):
        return [reg_read(r, p, n) for (r, p, n, t, v) in self.items]

    def restore(self, snap):
        for (r, p, n, t, v), s in zip(self.items, snap):
            if s is None:
                reg_delete(r, p, n)
            else:
                reg_write(r, p, n, s["t"], s["v"])

    def apply(self, level=None):
        if self.require_existing:
            r, p, n, t, v = self.items[0]
            if reg_read(r, p, n) is None:
                return "skip", "Bu sistemde desteklenmiyor / ayar görünmüyor, atlandı"
        for (r, p, n, t, v) in self.items:
            reg_write(r, p, n, _rtype(t), v)
        return "ok", ("Yeniden başlatma gerekir" if self.restart else "")

    def is_on(self):
        for (r, p, n, t, v) in self.items:
            cur = reg_read(r, p, n)
            if cur is None or cur["v"] != v:
                return False
        return True


def active_scheme():
    rc, out = run_cmd(["powercfg", "/getactivescheme"])
    m = re.search(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}", out)
    return m.group(0).lower() if m else None


def set_scheme(guid):
    rc, _ = run_cmd(["powercfg", "/setactive", guid])
    return rc == 0


class PowerTweak:
    label = "Güç planı (Yüksek / Ultimate Performans)"
    restart = False

    def snapshot(self):
        return {"guid": active_scheme()}

    def restore(self, snap):
        if snap and snap.get("guid"):
            set_scheme(snap["guid"])

    def apply(self, level="high"):
        if level == "ultimate":
            if set_scheme(ULT):
                return "ok", "Ultimate Performance planı"
            run_cmd(["powercfg", "-duplicatescheme", ULT, ULT])
            if set_scheme(ULT):
                return "ok", "Ultimate Performance planı"
            if set_scheme(HIGH):
                return "ok", "Ultimate bulunamadı, Yüksek Performans kullanıldı"
        elif set_scheme(HIGH):
            return "ok", "Yüksek Performans planı"
        raise RuntimeError("Güç planı değiştirilemedi")

    def is_on(self):
        return active_scheme() in (HIGH, ULT)


SPI_BOOLS = OrderedDict([
    # ad: (GET kodu, SET kodu)
    ("menu_anim", (0x1002, 0x1003)),
    ("combo_anim", (0x1004, 0x1005)),
    ("listbox_smooth", (0x1006, 0x1007)),
    ("selection_fade", (0x1014, 0x1015)),
    ("tooltip_anim", (0x1016, 0x1017)),
    ("cursor_shadow", (0x101A, 0x101B)),
    ("drop_shadow", (0x1024, 0x1025)),
    ("client_anim", (0x1042, 0x1043)),
    ("ui_effects", (0x103E, 0x103F)),  # ana anahtar, en sonda
])
FX_PATH = r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects"
TRANSP_PATH = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"


class VisualTweak:
    label = "Görsel efektler"
    restart = False

    def snapshot(self):
        return {
            "spi": {k: spi_get_int(g) for k, (g, s) in SPI_BOOLS.items()},
            "minanimate": get_minanimate(),
            "fx": reg_read("HKCU", FX_PATH, "VisualFXSetting"),
            "transp": reg_read("HKCU", TRANSP_PATH, "EnableTransparency"),
        }

    def _set_all(self, spi_val, minanim, fx, transp):
        keys = list(SPI_BOOLS.keys())
        if spi_val:  # açarken ana anahtar önce
            keys = ["ui_effects"] + [k for k in keys if k != "ui_effects"]
        for k in keys:
            spi_set_val(SPI_BOOLS[k][1], 1 if spi_val else 0)
        set_minanimate(minanim)
        reg_write("HKCU", FX_PATH, "VisualFXSetting", _rtype("dword"), fx)
        reg_write("HKCU", TRANSP_PATH, "EnableTransparency", _rtype("dword"), transp)

    def restore(self, snap):
        spi = snap["spi"]
        order = ["ui_effects"] + [k for k in SPI_BOOLS if k != "ui_effects"]
        for k in order:
            if k in spi:
                spi_set_val(SPI_BOOLS[k][1], 1 if spi[k] else 0)
        set_minanimate(snap["minanimate"])
        for name, key in (("VisualFXSetting", "fx"), ("EnableTransparency", "transp")):
            path = FX_PATH if key == "fx" else TRANSP_PATH
            s = snap.get(key)
            if s is None:
                reg_delete("HKCU", path, name)
            else:
                reg_write("HKCU", path, name, s["t"], s["v"])

    def apply(self, level="perf"):
        if level == "best":
            self._set_all(True, True, 1, 1)
            return "ok", "Tüm efektler açık (oturumu kapatıp açınca tam oturur)"
        if level == "balanced":
            # sadece şeffaflık + pencere animasyonları kapalı, gerisi olduğu gibi
            set_minanimate(False)
            spi_set_val(SPI_BOOLS["client_anim"][1], 0)
            reg_write("HKCU", TRANSP_PATH, "EnableTransparency", _rtype("dword"), 0)
            reg_write("HKCU", FX_PATH, "VisualFXSetting", _rtype("dword"), 3)
            return "ok", "Şeffaflık ve pencere animasyonları kapalı"
        self._set_all(False, False, 2, 0)
        return "ok", "En iyi performans efekt ayarı (oturumu kapatıp açınca tam oturur)"

    def is_on(self):
        cur = reg_read("HKCU", FX_PATH, "VisualFXSetting")
        return bool(cur and cur["v"] == 2)


FARE_HIZ_6_11 = 10  # Windows'ta kaydırıcının 6. çentiği (11 çentikten) = iç değer 10


class MouseTweak:
    label = "Fare: hız 6/11, ivme (pointer precision) kapalı"
    restart = False

    def snapshot(self):
        return {"speed": spi_get_int(0x0070), "accel": spi_get_mouse()}

    def restore(self, snap):
        spi_set_val(0x0071, int(snap["speed"]))
        spi_set_mouse(snap["accel"])

    def apply(self, level=None):
        spi_set_val(0x0071, FARE_HIZ_6_11)
        spi_set_mouse([0, 0, 0])
        return "ok", ""

    def is_on(self):
        return spi_get_int(0x0070) == FARE_HIZ_6_11 and spi_get_mouse()[2] == 0


GFX_FSE = r"System\GameConfigStore"
TWEAKS = OrderedDict([
    ("power", PowerTweak()),
    ("gamemode", RegTweak("Oyun Modu açık", [
        ("HKCU", r"Software\Microsoft\GameBar", "AllowAutoGameMode", "dword", 1),
        ("HKCU", r"Software\Microsoft\GameBar", "AutoGameModeEnabled", "dword", 1),
    ])),
    ("gamedvr", RegTweak("Game Bar / arka plan kaydı (GameDVR) kapalı", [
        ("HKCU", GFX_FSE, "GameDVR_Enabled", "dword", 0),
        ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\GameDVR", "AppCaptureEnabled", "dword", 0),
        ("HKCU", r"Software\Microsoft\GameBar", "UseNexusForGameBarEnabled", "dword", 0),
        ("HKLM", r"SOFTWARE\Policies\Microsoft\Windows\GameDVR", "AllowGameDVR", "dword", 0),
    ])),
    ("visual", VisualTweak()),
    ("bgapps", RegTweak("Arka plan uygulamaları kapalı", [
        ("HKLM", r"SOFTWARE\Policies\Microsoft\Windows\AppPrivacy", "LetAppsRunInBackground", "dword", 2),
        ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\BackgroundAccessApplications", "GlobalUserDisabled", "dword", 1),
        ("HKCU", r"Software\Microsoft\Windows\CurrentVersion\Search", "BackgroundAppGlobalToggle", "dword", 0),
    ])),
    ("throttling", RegTweak("Güç kısıtlaması (power throttling) kapalı", [
        ("HKLM", r"SYSTEM\CurrentControlSet\Control\Power\PowerThrottling", "PowerThrottlingOff", "dword", 1),
    ])),
    ("prio", RegTweak("İşlemci önceliği: ön plan uygulamaya öncelik", [
        ("HKLM", r"SYSTEM\CurrentControlSet\Control\PriorityControl", "Win32PrioritySeparation", "dword", 38),
    ])),
    ("sysresp", RegTweak("Multimedya sistem yanıtı (SystemResponsiveness) = 0", [
        ("HKLM", r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Multimedia\SystemProfile", "SystemResponsiveness", "dword", 0),
    ])),
    ("hags", RegTweak("Donanım hızlandırmalı GPU zamanlaması", [
        ("HKLM", r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers", "HwSchMode", "dword", 2),
    ], require_existing=True, restart=True)),
    ("fso", RegTweak("Tam ekran optimizasyonları kapalı", [
        ("HKCU", GFX_FSE, "GameDVR_FSEBehaviorMode", "dword", 2),
        ("HKCU", GFX_FSE, "GameDVR_HonorUserFSEBehaviorMode", "dword", 1),
        ("HKCU", GFX_FSE, "GameDVR_FSEBehavior", "dword", 2),
        ("HKCU", GFX_FSE, "GameDVR_DXGIHonorFSEWindowsCompatible", "dword", 1),
    ])),
    ("mouse", MouseTweak()),
])

PROFILES = {
    "dengeli": {
        "title": "Dengeli",
        "set": {"power": "high", "gamemode": 1, "gamedvr": 1, "visual": "balanced", "mouse": 1},
    },
    "rekabetci": {
        "title": "Rekabetçi",
        "set": {"power": "ultimate", "gamemode": 1, "gamedvr": 1, "visual": "perf",
                "bgapps": 1, "throttling": 1, "prio": 1, "sysresp": 1,
                "hags": 1, "fso": 1, "mouse": 1},
    },
    "grafik": {
        "title": "En İyi Grafik",
        "set": {"visual": "best"},
    },
}
CUSTOM_LEVELS = {"power": "ultimate", "visual": "perf"}


# --------------------------------------------------------------------------
#  Yedekleme / uygulama
# --------------------------------------------------------------------------
def snapshot_all():
    snap = {}
    for key, t in TWEAKS.items():
        try:
            snap[key] = t.snapshot()
        except Exception:
            snap[key] = None
    return snap


def restore_all(snap):
    errors = []
    for key, s in snap.items():
        t = TWEAKS.get(key)
        if t is None or s is None:
            continue
        try:
            t.restore(s)
        except Exception as e:
            errors.append(f"{t.label}: {e}")
    return errors


def ensure_original(cfg):
    """İlk açılışta bir kez, değişiklik yapılmadan önceki durumu saklar."""
    if "original_v2" not in cfg:
        cfg["original_v2"] = snapshot_all()
        cfg["original_v2_time"] = time.strftime("%Y-%m-%d %H:%M:%S")
        save_cfg(cfg)
        log("İlk durum yedeği alındı")


def apply_set(cfg, wanted):
    ensure_original(cfg)
    restart = False
    print()
    for key, level in wanted.items():
        t = TWEAKS[key]
        try:
            status, msg = t.apply(level if isinstance(level, str) else None)
            if status == "ok":
                print("  " + clr("✓ ", "green") + t.label + (clr("  (" + msg + ")", "gray") if msg else ""))
                log(f"Uygulandı: {t.label} {msg}")
                if t.restart:
                    restart = True
            else:
                print("  " + clr("– ", "yellow") + t.label + clr("  (" + msg + ")", "gray"))
                log(f"Atlandı: {t.label} {msg}")
        except PermissionError:
            print("  " + clr("✗ ", "red") + t.label + clr("  (yönetici izni yok)", "gray"))
        except Exception as e:
            print("  " + clr("✗ ", "red") + t.label + clr(f"  ({e})", "gray"))
            log(f"HATA: {t.label} {e}")
    print()
    if restart:
        print("  " + clr("Not: GPU zamanlaması için bilgisayarı yeniden başlatman gerekir.", "yellow"))
    print("  " + clr("İpucu: görsel efektler tam oturması için oturumu kapatıp açmanı isteyebilir.", "gray"))


# --------------------------------------------------------------------------
#  Sistem bilgisi
# --------------------------------------------------------------------------
_SYS_CACHE = {}

PS_SYSINFO = r"""
$o=[ordered]@{
 cpu=(Get-CimInstance Win32_Processor | Select-Object -First 1).Name
 mbm=(Get-CimInstance Win32_BaseBoard | Select-Object -First 1).Manufacturer
 mbp=(Get-CimInstance Win32_BaseBoard | Select-Object -First 1).Product
 gpus=@(Get-CimInstance Win32_VideoController | ForEach-Object { @{n=$_.Name; d=$_.DriverVersion; a=$_.AdapterRAM} })
 vram=@(Get-ItemProperty 'HKLM:\SYSTEM\ControlSet001\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*' -ErrorAction SilentlyContinue | Where-Object { $_.'HardwareInformation.qwMemorySize' } | ForEach-Object { @{n=$_.DriverDesc; m=[uint64]$_.'HardwareInformation.qwMemorySize'} })
 ram=@(Get-CimInstance Win32_PhysicalMemory | ForEach-Object { @{c=[uint64]$_.Capacity; s=$_.Speed; cs=$_.ConfiguredClockSpeed} })
 disks=@(Get-PhysicalDisk | ForEach-Object { @{n=$_.FriendlyName; s=[uint64]$_.Size; t=[string]$_.MediaType; b=[string]$_.BusType} })
}
$o | ConvertTo-Json -Depth 4 -Compress
"""


def _lst(x):
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


def get_sysinfo():
    if _SYS_CACHE:
        return _SYS_CACHE
    info = {"cpu": "Bulunamadı", "mb": "Bulunamadı", "gpus": [], "ram_gb": 0,
            "ram_text": "Bulunamadı", "disks": []}
    try:
        raw = ps(PS_SYSINFO, timeout=40)
        d = json.loads(raw) if raw else {}
    except Exception:
        d = {}
    if d.get("cpu"):
        info["cpu"] = str(d["cpu"]).strip()
    mb = f"{d.get('mbm') or ''} {d.get('mbp') or ''}".strip()
    if mb:
        info["mb"] = mb
    vram = {str(v.get("n")): v.get("m") for v in _lst(d.get("vram"))}
    for g in _lst(d.get("gpus")):
        name = str(g.get("n") or "").strip()
        mem = vram.get(name) or (g.get("a") if (g.get("a") or 0) > 0 else None)
        gb = f"{round(mem / 1024**3)} GB" if mem else ""
        info["gpus"].append({"name": name, "driver": g.get("d") or "", "vram": gb})
    mods = _lst(d.get("ram"))
    if mods:
        total = sum(int(m.get("c") or 0) for m in mods)
        info["ram_gb"] = round(total / 1024**3)
        speeds = Counter((m.get("cs") or m.get("s") or 0) for m in mods)
        sp = ", ".join(f"{v} x {k} MHz" for k, v in speeds.items() if k) or "hız okunamadı"
        sizes = Counter(round(int(m.get("c") or 0) / 1024**3) for m in mods)
        sz = " + ".join(f"{v} x {k} GB" for k, v in sizes.items())
        info["ram_text"] = f"{info['ram_gb']} GB  ({sz}, {sp})"
    for dk in _lst(d.get("disks")):
        size = round(int(dk.get("s") or 0) / 1000**3)
        parts = [f"{size} GB"]
        if dk.get("t") and dk["t"] not in ("Unspecified", "0"):
            parts.append(dk["t"])
        if dk.get("b") and dk["b"] not in ("Unknown", "0"):
            parts.append(dk["b"])
        info["disks"].append(f"{dk.get('n')} ({', '.join(parts)})")
    _SYS_CACHE.update(info)
    return _SYS_CACHE


def screen_sysinfo():
    cls(); banner()
    print(clr("  SİSTEM BİLGİSİ", "cyan")); print()
    print("  Okunuyor...")
    info = get_sysinfo()
    cls(); banner()
    print(clr("  SİSTEM BİLGİSİ", "cyan")); print()
    print(f"  İşlemci   : {info['cpu']}")
    print(f"  Anakart   : {info['mb']}")
    if info["gpus"]:
        for i, g in enumerate(info["gpus"]):
            lead = "  Ekran K.  : " if i == 0 else "              "
            extra = f"  {g['vram']}" if g["vram"] else ""
            drv = f"  (sürücü {g['driver']})" if g["driver"] else ""
            print(f"{lead}{g['name']}{extra}{drv}")
    else:
        print("  Ekran K.  : Bulunamadı")
    print(f"  RAM       : {info['ram_text']}")
    if info["disks"]:
        for i, dk in enumerate(info["disks"]):
            lead = "  Depolama  : " if i == 0 else "              "
            print(lead + dk)
    else:
        print("  Depolama  : Bulunamadı")
    pause()


# --------------------------------------------------------------------------
#  Ekran
# --------------------------------------------------------------------------
class DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", ctypes.c_wchar * 32),
        ("dmSpecVersion", wintypes.WORD),
        ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD),
        ("dmDriverExtra", wintypes.WORD),
        ("dmFields", wintypes.DWORD),
        ("dmPositionX", ctypes.c_long),
        ("dmPositionY", ctypes.c_long),
        ("dmDisplayOrientation", wintypes.DWORD),
        ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", ctypes.c_short),
        ("dmDuplex", ctypes.c_short),
        ("dmYResolution", ctypes.c_short),
        ("dmTTOption", ctypes.c_short),
        ("dmCollate", ctypes.c_short),
        ("dmFormName", ctypes.c_wchar * 32),
        ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD),
        ("dmPelsWidth", wintypes.DWORD),
        ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD),
        ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD),
        ("dmICMIntent", wintypes.DWORD),
        ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD),
        ("dmReserved1", wintypes.DWORD),
        ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD),
        ("dmPanningHeight", wintypes.DWORD),
    ]


def _display_api():
    u = ctypes.windll.user32
    u.EnumDisplaySettingsW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(DEVMODEW)]
    u.EnumDisplaySettingsW.restype = wintypes.BOOL
    u.ChangeDisplaySettingsW.argtypes = [ctypes.POINTER(DEVMODEW), wintypes.DWORD]
    u.ChangeDisplaySettingsW.restype = ctypes.c_long
    return u


def _current_dm():
    u = _display_api()
    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(DEVMODEW)
    if not u.EnumDisplaySettingsW(None, 0xFFFFFFFF, ctypes.byref(dm)):  # ENUM_CURRENT_SETTINGS
        return None
    return dm


def get_modes(cur):
    u = _display_api()
    freqs = set()
    i = 0
    while True:
        dm = DEVMODEW()
        dm.dmSize = ctypes.sizeof(DEVMODEW)
        if not u.EnumDisplaySettingsW(None, i, ctypes.byref(dm)):
            break
        if (dm.dmPelsWidth == cur.dmPelsWidth and dm.dmPelsHeight == cur.dmPelsHeight
                and dm.dmBitsPerPel == cur.dmBitsPerPel and dm.dmDisplayFrequency > 1):
            freqs.add(int(dm.dmDisplayFrequency))
        i += 1
    return sorted(freqs)


def set_refresh(hz):
    u = _display_api()
    dm = _current_dm()
    if dm is None:
        return False
    dm.dmDisplayFrequency = hz
    dm.dmFields |= 0x400000  # DM_DISPLAYFREQUENCY
    if u.ChangeDisplaySettingsW(ctypes.byref(dm), 2) != 0:  # CDS_TEST
        return False
    return u.ChangeDisplaySettingsW(ctypes.byref(dm), 1) == 0  # CDS_UPDATEREGISTRY


def screen_display():
    cls(); banner()
    print(clr("  EKRAN AYARLARI (ana monitör)", "cyan")); print()
    cur = _current_dm()
    if cur is None:
        print("  Ekran bilgisi okunamadı.")
        pause(); return
    freqs = get_modes(cur)
    hz = int(cur.dmDisplayFrequency)
    print(f"  Çözünürlük : {cur.dmPelsWidth} x {cur.dmPelsHeight}")
    print(f"  Yenileme   : {hz} Hz")
    print("  Desteklenen Hz: " + (", ".join(str(f) for f in freqs) or "?"))
    if freqs and max(freqs) > hz:
        mx = max(freqs)
        print()
        print(clr(f"  Uyarı: Monitör {mx} Hz destekliyor ama {hz} Hz'de çalışıyor.", "yellow"))
        if ask_yn(f"{mx} Hz'e ayarlansın mı?"):
            if set_refresh(mx):
                print(f"\n  Tamam, {mx} Hz ayarlandı.")
                log(f"Ekran Hz {hz} -> {mx}")
            else:
                print("\n  Ayarlanamadı.")
    pause()


# --------------------------------------------------------------------------
#  Fare
# --------------------------------------------------------------------------
def get_cursor_details():
    scheme = "Varsayılan"
    cur = reg_read("HKCU", r"Control Panel\Cursors", "")
    if cur and cur["v"]:
        scheme = str(cur["v"])
    base = reg_read("HKCU", r"Control Panel\Cursors", "CursorBaseSize")
    size = f"{base['v']} px" + (" (standart)" if base["v"] == 32 else "") if base else "Standart (32 px)"
    csize = reg_read("HKCU", r"Software\Microsoft\Accessibility", "CursorSize")
    if csize:
        size += f"  |  Erişilebilirlik boyutu: {csize['v']}/15"
    ctype = reg_read("HKCU", r"Software\Microsoft\Accessibility", "CursorType")
    names = {0: "Beyaz", 1: "Siyah", 2: "Ters renk", 3: "Ters renk", 6: "Özel renk"}
    if ctype:
        val = names.get(ctype["v"], str(ctype["v"]))
        if ctype["v"] == 6:
            cc = reg_read("HKCU", r"Software\Microsoft\Accessibility", "CursorColor")
            if cc:
                bgr = cc["v"] & 0xFFFFFF
                val += f" (#{bgr & 0xFF:02X}{(bgr >> 8) & 0xFF:02X}{(bgr >> 16) & 0xFF:02X})"
    else:
        val = "Standart (Beyaz/Sistem)"
    return scheme, size, val


def screen_mouse(cfg):
    while True:
        cls(); banner()
        scheme, size, color = get_cursor_details()
        print(clr("  FARE VE İŞARETÇİ BİLGİLERİ", "cyan")); print()
        print(f"  İmleç Teması / Şeması : {scheme}")
        print(f"  İmleç Boyutu          : {size}")
        print(f"  İmleç Renk Durumu     : {color}")
        try:
            print(f"  Fare hızı (çentik)    : {spi_get_int(0x0070) // 2 + 0 if False else spi_get_int(0x0070)}"
                  f"   |  İvme: {'Açık' if spi_get_mouse()[2] else 'Kapalı'}")
        except Exception:
            pass
        print()
        print("  [1] Fare hızını ve ivmesini optimize et (6/11, İvme Kapalı)")
        print("  [2] Fare Ayarlarını Eski Haline Getir (Windows Varsayılanı)")
        print("  [3] Kullanıcı Fare Ayarlarını Yedekle")
        print("  [4] Kullanıcı Fare Ayarlarını Uygula")
        print("  [0] Geri")
        c = input("\n  Seçim: ").strip()
        if c == "0":
            return
        ensure_original(cfg)
        m = TWEAKS["mouse"]
        if c == "1":
            if ask_yn("Fare hızı 6/11 ve ivme kapalı olarak ayarlansın mı?"):
                m.apply(); log("Fare optimize edildi")
                print("\n  Fare hızı ve ivme optimize edildi.")
            pause()
        elif c == "2":
            if ask_yn("Fare ayarları Windows varsayılanına döndürülsün mü?"):
                spi_set_val(0x0071, 10); spi_set_mouse([6, 10, 1]); log("Fare Windows varsayılanı")
                print("\n  Fare ayarları Windows varsayılanına döndürüldü.")
            pause()
        elif c == "3":
            if ask_yn("Mevcut fare ayarlarınız yedeklensin mi?"):
                cfg["mouse_backup"] = m.snapshot(); save_cfg(cfg)
                print("\n  Fare ayarlarınız başarıyla yedeklendi.")
            pause()
        elif c == "4":
            if "mouse_backup" not in cfg:
                print("\n  Daha önce kaydedilmiş bir fare yedeği bulunamadı!")
            elif ask_yn("Yedeklenen fare ayarlarınız uygulansın mı?"):
                m.restore(cfg["mouse_backup"])
                print("\n  Yedeklenen fare ayarlarınız başarıyla uygulandı.")
            pause()


# --------------------------------------------------------------------------
#  Performans menüsü
# --------------------------------------------------------------------------
def create_restore_point():
    print("\n  Geri yükleme noktası oluşturuluyor (birkaç saniye sürebilir)...")
    out = ps("Checkpoint-Computer -Description 'PC Ayar Aracı' -RestorePointType MODIFY_SETTINGS "
             "-ErrorAction Stop; 'OK'", timeout=90)
    if out.endswith("OK"):
        print("  " + clr("Geri yükleme noktası oluşturuldu.", "green"))
        log("Geri yükleme noktası oluşturuldu")
    else:
        print("  " + clr("Oluşturulamadı.", "red") +
              " Sistem Koruması kapalı olabilir veya son 24 saatte zaten bir nokta oluşturulmuş olabilir.")


def screen_custom(cfg):
    keys = list(TWEAKS.keys())
    chosen = set(cfg.get("custom", []))
    while True:
        cls(); banner()
        print(clr("  ÖZEL PROFİL  (numara yaz = aç/kapat)", "green")); print()
        for i, k in enumerate(keys, 1):
            box = clr("[x]", "green") if k in chosen else "[ ]"
            print(f"  {i:>2}. {box} {TWEAKS[k].label}")
        print()
        print("  [U] Seçilenleri uygula     [T] Hepsini seç     [S] Hepsini kaldır     [0] Geri")
        c = input("\n  Seçim: ").strip().lower()
        if c == "0":
            cfg["custom"] = sorted(chosen); save_cfg(cfg)
            return
        if c == "t":
            chosen = set(keys)
        elif c == "s":
            chosen = set()
        elif c == "u":
            if not chosen:
                print("\n  Hiçbir ayar seçilmedi.")
            elif ask_yn("Seçilen ayarlar uygulansın mı?"):
                apply_set(cfg, OrderedDict((k, CUSTOM_LEVELS.get(k, 1)) for k in keys if k in chosen))
                cfg["custom"] = sorted(chosen); cfg["active_profile"] = "ozel"; save_cfg(cfg)
            pause()
        elif c.isdigit() and 1 <= int(c) <= len(keys):
            k = keys[int(c) - 1]
            chosen.symmetric_difference_update({k})


def do_reset_all(cfg):
    if "original_v2" not in cfg:
        print("\n  Orijinal sistem yedeği bulunamadı!")
        return
    errs = restore_all(cfg["original_v2"])
    cfg.pop("active_profile", None); save_cfg(cfg)
    log("Her şey sıfırlandı")
    if errs:
        print("\n  " + clr("Sıfırlama sırasında bazı hatalar oluştu:", "red"))
        for e in errs:
            print("   - " + e)
    else:
        print("\n  " + clr("Sistem orijinal başlangıç ayarlarına çekildi.", "green"))


def screen_performance(cfg):
    while True:
        cls(); banner()
        print(clr("  PC PERFORMANS AYARLARI", "green")); print()
        print("  Mevcut durum:")
        for k, t in TWEAKS.items():
            try:
                on = t.is_on()
            except Exception:
                on = False
            dot = clr("●", "green") if on else clr("○", "gray")
            print(f"    {dot} {t.label}")
        print()
        print("  [1] Dengeli     (Yüksek Perf. planı, Oyun Modu, Game Bar kapalı, şeffaflık kapalı, fare)")
        print("  [2] Rekabetçi   (Dengeli + Ultimate plan, tüm efektler kapalı, arka plan/kısıtlama/öncelik, GPU zamanlama)")
        print("  [3] Özel        (ayarları tek tek seç)")
        print("  [4] En İyi Grafik (görsel efektler tamamen açık)")
        print("  " + clr("[5] Her Şeyi Sıfırla (bu aracın değiştirdiği her şeyi geri al)", "red"))
        print("  [6] Ayarlarımı Kaydet (şu anki durumu yedekler)")
        print("  [7] Kayıtlı Ayarlarımı Geri Yükle")
        print("  [8] Geri yükleme noktası oluştur")
        print("  [0] Geri")
        c = input("\n  Seçim: ").strip()
        if c == "0":
            return
        elif c in ("1", "2", "4"):
            key = {"1": "dengeli", "2": "rekabetci", "4": "grafik"}[c]
            p = PROFILES[key]
            if ask_yn(f"{p['title']} profili uygulansın mı?"):
                apply_set(cfg, OrderedDict((k, v) for k, v in p["set"].items()))
                cfg["active_profile"] = key; save_cfg(cfg)
            pause()
        elif c == "3":
            screen_custom(cfg)
        elif c == "5":
            if ask_yn("Her şeyi sıfırlamak istiyor musun? (Orijinal ayarlara dönülecek)"):
                do_reset_all(cfg)
            pause()
        elif c == "6":
            if ask_yn("Mevcut performans ve sistem ayarlarınız yedeklensin mi?"):
                cfg["user_backup"] = snapshot_all(); save_cfg(cfg)
                print("\n  Ayarlarınız başarıyla yedeklendi.")
            pause()
        elif c == "7":
            if "user_backup" not in cfg:
                print("\n  Kayıtlı yedek bulunamadı!")
            elif ask_yn("Yedeklenen performans ve sistem ayarlarınız geri getirilsin mi?"):
                errs = restore_all(cfg["user_backup"])
                print("\n  " + (clr("Yedekten geri yükleme tamamlandı.", "green") if not errs
                                else clr("Geri yükleme sırasında hata oluştu.", "red")))
            pause()
        elif c == "8":
            if ask_yn("Geri yükleme noktası oluşturulsun mu?"):
                create_restore_point()
            pause()


# --------------------------------------------------------------------------
#  CMD teması
# --------------------------------------------------------------------------
THEMES = [
    ("Klasik Siyah Tema (Siyah Arka Plan, Beyaz Yazı)", "07", "Klasik Siyah Tema"),
    ("Beyaz Tema (Beyaz Arka Plan, Siyah Yazı)", "F0", "Beyaz Tema"),
    ("Hacker Teması (Siyah Arka Plan, Yeşil Yazı - En Belirgin!)", "0A", "Hacker Teması"),
    ("Gece Mavisi Tema (Mavi Arka Plan, Beyaz Yazı)", "1F", "Gece Mavisi Tema"),
    ("Sarı/Siyah Matrix Teması (Siyah Arka Plan, Sarı Yazı)", "0E", "Sarı Matrix Teması"),
]


def screen_cmd_theme(cfg):
    cls(); banner()
    print(clr("  CMD ARAYÜZÜ TEMA AYARLARI", "cyan")); print()
    for i, (txt, _, _) in enumerate(THEMES, 1):
        print(f"  [{i}] {txt}")
    print("  [6] Varsayılan Windows CMD Temasına Dön")
    print("  [0] Geri")
    c = input("\n  Seçim: ").strip()
    if c.isdigit() and 1 <= int(c) <= 5:
        txt, code, name = THEMES[int(c) - 1]
        if ask_yn(f"{name} uygulansın mı?"):
            CURRENT_CMD_COLOR[0] = code
            cfg["cmd_color"] = code; save_cfg(cfg)
            apply_current_color()
            print(f"\n  {name} uygulandı.")
            pause()
    elif c == "6":
        if ask_yn("Varsayılan CMD temasına dönülsün mü?"):
            CURRENT_CMD_COLOR[0] = None
            cfg.pop("cmd_color", None); save_cfg(cfg)
            os.system("color")
            print("\n  Varsayılan tema yüklendi.")
            pause()


# --------------------------------------------------------------------------
#  Ana menü
# --------------------------------------------------------------------------
def main():
    if os.name != "nt":
        print("Bu araç sadece Windows için.")
        return
    os.system("chcp 65001 >nul")
    os.system("title PC Ayar Aracı")
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    enable_vt()
    if not is_admin():
        if try_elevate():
            return
        print(clr("  Uyarı: Yönetici izni alınamadı, bazı ayarlar uygulanamayabilir.", "yellow"))
        time.sleep(2)

    cfg = load_cfg()
    CURRENT_CMD_COLOR[0] = cfg.get("cmd_color")
    cls()
    print("\n  Sistem bilgisi okunuyor...")
    info = get_sysinfo()
    ensure_original(cfg)

    while True:
        cls(); banner()
        gpu = info["gpus"][0]["name"] if info["gpus"] else "GPU ?"
        sep = clr("  |  ", "gray")
        print("  " + clr(info["cpu"], "white") + sep + clr(gpu, "cyan") + sep + clr(f"{info['ram_gb']} GB RAM", "yellow"))
        prof = PROFILES.get(cfg.get("active_profile", ""), {}).get("title") or \
            ("Özel" if cfg.get("active_profile") == "ozel" else None)
        if prof:
            print("  " + clr("Aktif profil: ", "gray") + clr(prof, "green"))
        print("  " + clr("─" * 74, "gray"))
        print()
        print("  [1] Sistem Bilgisi (İşlemci, Anakart, Ekran Kartı, RAM, Depolama)")
        print("  [2] Ekran Ayarları (Çözünürlük, Hz)")
        print("  [3] Fare ve İşaretçi Bilgileri (Hız, Renk, Boyut, Yedekleme)")
        print("  " + clr("[4] PC Performans Ayarları (Dengeli / Rekabetçi / Özel)", "green"))
        print("  [5] CMD Arayüzü Tema Ayarları (Siyah, Beyaz ve Diğerleri)")
        print("  " + clr("[6] Kral Her Şeyi Eski Haline Getir (Orijinal Başlangıç Ayarları)", "red"))
        print("  [0] Çıkış")
        try:
            c = input("\n  Seçim: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        try:
            if c == "0":
                break
            elif c == "1":
                screen_sysinfo()
            elif c == "2":
                screen_display()
            elif c == "3":
                screen_mouse(cfg)
            elif c == "4":
                screen_performance(cfg)
            elif c == "5":
                screen_cmd_theme(cfg)
            elif c == "6":
                if ask_yn("Bilgisayarındaki tüm ayarlar orijinal/eski haline döndürülsün mü?"):
                    do_reset_all(cfg)
                    CURRENT_CMD_COLOR[0] = None
                    cfg.pop("cmd_color", None); save_cfg(cfg)
                    os.system("color")
                pause()
        except KeyboardInterrupt:
            continue
        except Exception as e:
            print(clr(f"\n  Beklenmeyen hata: {e}", "red"))
            log(f"HATA (menü): {e}")
            pause()


if __name__ == "__main__":
    main()
