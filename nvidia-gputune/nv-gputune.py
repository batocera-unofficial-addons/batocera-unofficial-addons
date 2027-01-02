#!/usr/bin/env python3
# Drafted with Google AI assistance, reviewed and tested on hardware
# from https://github.com/tomghub/nvidia-gputune

import argparse
import ctypes
import os
import signal
import sys
import threading

NVML_PATHS = ("/usr/lib/libnvidia-ml.so.1", "libnvidia-ml.so.1")

NVML_CLOCK_GRAPHICS = 0
NVML_CLOCK_MEM = 2
NVML_TEMPERATURE_GPU = 0


class NvmlUtilization(ctypes.Structure):
    _fields_ = [
        ("gpu", ctypes.c_uint),
        ("memory", ctypes.c_uint),
    ]


def load_nvml():
    for path in NVML_PATHS:
        try:
            lib = ctypes.CDLL(path)
            break
        except OSError:
            continue
    else:
        raise RuntimeError("Could not load libnvidia-ml.so.1.")

    def opt(name, argtypes):
        fn = getattr(lib, name, None)
        if fn:
            fn.argtypes, fn.restype = argtypes, ctypes.c_int
        else:
            setattr(lib, name, None)

    lib.nvmlInit.restype = ctypes.c_int
    lib.nvmlShutdown.restype = ctypes.c_int
    lib.nvmlErrorString.argtypes = [ctypes.c_int]
    lib.nvmlErrorString.restype = ctypes.c_char_p

    lib.nvmlDeviceGetHandleByIndex_v2.argtypes = [ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p)]
    lib.nvmlDeviceGetHandleByIndex_v2.restype = ctypes.c_int
    lib.nvmlDeviceGetName.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint]
    lib.nvmlDeviceGetName.restype = ctypes.c_int

    # Power
    lib.nvmlDeviceSetPowerManagementLimit.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    lib.nvmlDeviceSetPowerManagementLimit.restype = ctypes.c_int
    lib.nvmlDeviceGetPowerManagementLimit.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)]
    lib.nvmlDeviceGetPowerManagementLimit.restype = ctypes.c_int
    lib.nvmlDeviceGetPowerManagementDefaultLimit.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)]
    lib.nvmlDeviceGetPowerManagementDefaultLimit.restype = ctypes.c_int
    lib.nvmlDeviceGetPowerManagementLimitConstraints.argtypes = [
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_uint),
        ctypes.POINTER(ctypes.c_uint),
    ]
    lib.nvmlDeviceGetPowerManagementLimitConstraints.restype = ctypes.c_int
    lib.nvmlDeviceGetPowerUsage.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)]
    lib.nvmlDeviceGetPowerUsage.restype = ctypes.c_int

    # Clocks & Sensors
    lib.nvmlDeviceGetClockInfo.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
    lib.nvmlDeviceGetClockInfo.restype = ctypes.c_int
    lib.nvmlDeviceGetMaxClockInfo.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
    lib.nvmlDeviceGetMaxClockInfo.restype = ctypes.c_int
    lib.nvmlDeviceGetTemperature.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_uint)]
    lib.nvmlDeviceGetTemperature.restype = ctypes.c_int
    lib.nvmlDeviceGetFanSpeed.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)]
    lib.nvmlDeviceGetFanSpeed.restype = ctypes.c_int
    lib.nvmlDeviceGetUtilizationRates.argtypes = [ctypes.c_void_p, ctypes.POINTER(NvmlUtilization)]
    lib.nvmlDeviceGetUtilizationRates.restype = ctypes.c_int
    lib.nvmlDeviceGetPerformanceState.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)]
    lib.nvmlDeviceGetPerformanceState.restype = ctypes.c_int

    # Optional / newer driver functions (missing on legacy drivers -> None)
    opt("nvmlDeviceSetGpuLockedClocks", [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint])
    opt("nvmlDeviceResetGpuLockedClocks", [ctypes.c_void_p])
    opt("nvmlDeviceSetGpcClkVfOffset", [ctypes.c_void_p, ctypes.c_int])
    opt("nvmlDeviceGetGpcClkVfOffset", [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)])
    opt("nvmlDeviceSetMemClkVfOffset", [ctypes.c_void_p, ctypes.c_int])
    opt("nvmlDeviceGetMemClkVfOffset", [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int)])
    opt("nvmlDeviceGetNumFans", [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint)])
    opt("nvmlDeviceGetMinMaxFanSpeed", [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint), ctypes.POINTER(ctypes.c_uint)])
    opt("nvmlDeviceSetFanSpeed_v2", [ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint])
    opt("nvmlDeviceSetDefaultFanSpeed_v2", [ctypes.c_void_p, ctypes.c_uint])

    return lib


def check_rc(lib, rc, action):
    if rc != 0:
        err = lib.nvmlErrorString(rc)
        msg = err.decode("utf-8", errors="replace") if err else f"Code {rc}"
        hint = " (Run with sudo?)" if "permission" in msg.lower() else ""
        raise RuntimeError(f"{action} failed: {msg}{hint}")


def call_nvml(lib, fn, *args, action="NVML"):
    if fn is None:
        raise RuntimeError(f"{action} failed: Not supported by this driver")
    check_rc(lib, fn(*args), action)


def query_val(fn, *args):
    """Run an NVML query safely and return True on success."""
    return fn is not None and fn(*args) == 0


def get_fan_info(lib, handle):
    num_fans = ctypes.c_uint()
    min_fan = ctypes.c_uint()
    max_fan = ctypes.c_uint()

    count = num_fans.value if query_val(lib.nvmlDeviceGetNumFans, handle, ctypes.byref(num_fans)) else 1
    if query_val(lib.nvmlDeviceGetMinMaxFanSpeed, handle, ctypes.byref(min_fan), ctypes.byref(max_fan)):
        return count, min_fan.value, max_fan.value
    return count, 0, 100


def set_fans_speed(lib, handle, num_fans, speed):
    for fan_idx in range(num_fans):
        call_nvml(lib, lib.nvmlDeviceSetFanSpeed_v2, handle, fan_idx, speed, action=f"SetFanSpeed(fan={fan_idx})")


def reset_fans_default(lib, handle, num_fans):
    for fan_idx in range(num_fans):
        call_nvml(lib, lib.nvmlDeviceSetDefaultFanSpeed_v2, handle, fan_idx, action=f"ResetFanSpeed(fan={fan_idx})")


def parse_fan_curve(spec):
    points = []
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if ":" not in part:
            raise ValueError(f"Invalid curve point '{part}', expected TEMP:SPEED (e.g. 60:40)")
        t_str, s_str = part.split(":", 1)
        temp = int(t_str.strip())
        speed = int(s_str.strip())
        if not (0 <= speed <= 100):
            raise ValueError(f"Fan speed must be 0..100, got {speed}")
        points.append((temp, speed))
    if not points:
        raise ValueError("Fan curve cannot be empty")
    points.sort(key=lambda x: x[0])
    return points


def interpolate_fan_speed(temp, curve):
    if temp <= curve[0][0]:
        return curve[0][1]
    if temp >= curve[-1][0]:
        return curve[-1][1]
    for i in range(len(curve) - 1):
        t1, s1 = curve[i]
        t2, s2 = curve[i + 1]
        if t1 <= temp <= t2:
            if t2 == t1:
                return s2
            ratio = (temp - t1) / (t2 - t1)
            return round(s1 + ratio * (s2 - s1))
    return curve[-1][1]


def run_fan_curve(lib, handle, curve, interval=2.0, hysteresis=2):
    if not lib.nvmlDeviceSetFanSpeed_v2 or not lib.nvmlDeviceSetDefaultFanSpeed_v2:
        raise RuntimeError("Fan control requires NVIDIA driver 515+")

    num_fans, min_fan, max_fan = get_fan_info(lib, handle)
    stop_event = threading.Event()

    def stop_handler(signum, frame):
        stop_event.set()

    prev_sigint = signal.signal(signal.SIGINT, stop_handler)
    prev_sigterm = signal.signal(signal.SIGTERM, stop_handler)

    print(
        f"Starting fan curve on {num_fans} fan(s) (allowed range: {min_fan}–{max_fan} %): "
        + ", ".join(f"{t}°C->{s}%" for t, s in curve)
    )
    print("Press Ctrl+C to stop and restore automatic fan control.")

    last_temp = None
    last_speed = None
    temp = ctypes.c_uint()

    try:
        while not stop_event.is_set():
            check_rc(lib, lib.nvmlDeviceGetTemperature(handle, NVML_TEMPERATURE_GPU, ctypes.byref(temp)), "GetTemperature")
            cur_temp = temp.value

            # React immediately when temp rises; apply hysteresis when temp drops
            should_update = (
                last_temp is None
                or cur_temp > last_temp
                or (last_temp - cur_temp) >= hysteresis
            )

            if should_update:
                raw_target = interpolate_fan_speed(cur_temp, curve)
                if raw_target == 0:
                    if last_speed != 0:
                        reset_fans_default(lib, handle, num_fans)
                        print(f"Temp: {cur_temp} °C -> Fan control set to auto (Zero-RPM)")
                        last_speed = 0
                else:
                    target = max(min_fan, min(max_fan, raw_target))
                    if target != last_speed:
                        set_fans_speed(lib, handle, num_fans, target)
                        print(f"Temp: {cur_temp} °C -> Fan speed set to {target} %")
                        last_speed = target
                last_temp = cur_temp

            stop_event.wait(interval)
    finally:
        signal.signal(signal.SIGINT, prev_sigint)
        signal.signal(signal.SIGTERM, prev_sigterm)
        print("\nRestoring automatic fan control...")
        for fan_idx in range(num_fans):
            query_val(lib.nvmlDeviceSetDefaultFanSpeed_v2, handle, fan_idx)
        print("Automatic fan control restored.")


def read_batocera_fan_curve(conf_path="/userdata/system/batocera.conf"):
    try:
        with open(conf_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                if k.strip() == "nv_gputune.fan_curve":
                    return v.strip()
    except OSError:
        pass
    return None


def get_active_fan_curve(pidfile="/var/run/nv_gputune.pid"):
    pids = []
    try:
        with open(pidfile, "r", encoding="utf-8") as f:
            pid = f.read().strip()
            if pid.isdigit():
                pids.append(pid)
    except OSError:
        pass
    if not pids:
        try:
            pids = [e for e in os.listdir("/proc") if e.isdigit()]
        except OSError:
            pass
    for pid in pids:
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                args = [a.decode("utf-8", errors="replace") for a in f.read().split(b"\x00") if a]
            if not any("nv-gputune" in a for a in args):
                continue
            for i, arg in enumerate(args):
                if arg == "--fan-curve" and i + 1 < len(args):
                    return args[i + 1]
                if arg.startswith("--fan-curve="):
                    return arg.split("=", 1)[1]
        except OSError:
            continue
    return None


def print_status(lib, handle, gpu_index):
    name_buf = ctypes.create_string_buffer(96)
    gpu_name = name_buf.value.decode("utf-8", errors="replace") if query_val(lib.nvmlDeviceGetName, handle, name_buf, 96) else "unknown GPU"

    gfx_clk = ctypes.c_uint()
    cur_off = ctypes.c_int()
    mem_clk = ctypes.c_uint()
    mem_off = ctypes.c_int()
    max_gfx_clk = ctypes.c_uint()
    max_mem_clk = ctypes.c_uint()
    pwr_mw = ctypes.c_uint()
    lim_mw = ctypes.c_uint()
    def_mw = ctypes.c_uint()
    min_mw = ctypes.c_uint()
    max_mw = ctypes.c_uint()
    temp = ctypes.c_uint()
    fan = ctypes.c_uint()
    pstate = ctypes.c_int()
    util = NvmlUtilization()

    gfx_str = f"{gfx_clk.value} MHz" if query_val(lib.nvmlDeviceGetClockInfo, handle, NVML_CLOCK_GRAPHICS, ctypes.byref(gfx_clk)) else "N/A"
    off_str = f"{cur_off.value:+d} MHz" if query_val(lib.nvmlDeviceGetGpcClkVfOffset, handle, ctypes.byref(cur_off)) else "N/A"
    mem_str = f"{mem_clk.value} MHz" if query_val(lib.nvmlDeviceGetClockInfo, handle, NVML_CLOCK_MEM, ctypes.byref(mem_clk)) else "N/A"
    mem_off_str = f"{mem_off.value:+d} MHz" if query_val(lib.nvmlDeviceGetMemClkVfOffset, handle, ctypes.byref(mem_off)) else "N/A"
    max_gfx_str = f"{max_gfx_clk.value} MHz" if query_val(lib.nvmlDeviceGetMaxClockInfo, handle, NVML_CLOCK_GRAPHICS, ctypes.byref(max_gfx_clk)) else "N/A"
    max_mem_str = f"{max_mem_clk.value} MHz" if query_val(lib.nvmlDeviceGetMaxClockInfo, handle, NVML_CLOCK_MEM, ctypes.byref(max_mem_clk)) else "N/A"

    pwr_str = f"{pwr_mw.value / 1000:.1f} W" if query_val(lib.nvmlDeviceGetPowerUsage, handle, ctypes.byref(pwr_mw)) else "N/A"
    lim_str = f"{lim_mw.value / 1000:.1f} W" if query_val(lib.nvmlDeviceGetPowerManagementLimit, handle, ctypes.byref(lim_mw)) else "N/A"
    def_str = f"{def_mw.value / 1000:.1f} W" if query_val(lib.nvmlDeviceGetPowerManagementDefaultLimit, handle, ctypes.byref(def_mw)) else "N/A"
    range_str = (
        f"{min_mw.value / 1000:.0f}–{max_mw.value / 1000:.0f} W"
        if query_val(lib.nvmlDeviceGetPowerManagementLimitConstraints, handle, ctypes.byref(min_mw), ctypes.byref(max_mw))
        else "N/A"
    )

    temp_str = f"{temp.value} °C" if query_val(lib.nvmlDeviceGetTemperature, handle, NVML_TEMPERATURE_GPU, ctypes.byref(temp)) else "N/A"
    fan_str = f"{fan.value} %" if query_val(lib.nvmlDeviceGetFanSpeed, handle, ctypes.byref(fan)) else "N/A"
    num_fans, min_fan, max_fan = get_fan_info(lib, handle)
    pstate_str = f"P{pstate.value}" if query_val(lib.nvmlDeviceGetPerformanceState, handle, ctypes.byref(pstate)) else "N/A"
    util_str = (
        f"{util.gpu} % (Mem-Ctrl: {util.memory} %)"
        if query_val(lib.nvmlDeviceGetUtilizationRates, handle, ctypes.byref(util))
        else "N/A"
    )

    print(f"=== GPU {gpu_index}: {gpu_name} ===")
    print(f"Load        : {util_str} | P-State: {pstate_str}")
    print(f"GPU-Clock   : {gfx_str} (Max: {max_gfx_str}) | VRAM-Clock: {mem_str} (Max: {max_mem_str})")
    print(f"Offsets     : Core: {off_str} | Memory: {mem_off_str}")
    print(f"Power       : {pwr_str} / Limit: {lim_str} (Standard: {def_str}, Range: {range_str})")
    print(f"Temperature : {temp_str} | Fan-speed: {fan_str} (Fans: {num_fans}, Range: {min_fan}–{max_fan} %)")

    active_curve = get_active_fan_curve()
    cfg_curve = read_batocera_fan_curve()
    if active_curve:
        curve_str = f"active ({active_curve})"
        if cfg_curve and cfg_curve != active_curve:
            curve_str += f" [batocera.conf: {cfg_curve} -> restart service]"
    elif cfg_curve:
        curve_str = f"inactive (batocera.conf: {cfg_curve})"
    else:
        curve_str = "auto / none"

    print(f"Fan-curve   : {curve_str}")


def configure_gpu(
    gpu_index=0,
    power_watts=None,
    min_clock=None,
    max_clock=None,
    offset_mhz=None,
    mem_offset_mhz=None,
    fan_speed=None,
    fan_curve=None,
    interval=2.0,
    reset=False,
    status=False,
):
    lib = load_nvml()
    check_rc(lib, lib.nvmlInit(), "nvmlInit")

    try:
        handle = ctypes.c_void_p()
        check_rc(lib, lib.nvmlDeviceGetHandleByIndex_v2(gpu_index, ctypes.byref(handle)), "GetHandle")

        if reset:
            default_mw = ctypes.c_uint()
            if query_val(lib.nvmlDeviceGetPowerManagementDefaultLimit, handle, ctypes.byref(default_mw)):
                rc = lib.nvmlDeviceSetPowerManagementLimit(handle, default_mw.value)
                if rc not in (0, 3):
                    check_rc(lib, rc, "ResetPowerLimit")
            query_val(lib.nvmlDeviceResetGpuLockedClocks, handle)
            query_val(lib.nvmlDeviceSetGpcClkVfOffset, handle, 0)
            query_val(lib.nvmlDeviceSetMemClkVfOffset, handle, 0)
            num_fans, _, _ = get_fan_info(lib, handle)
            for fan_idx in range(num_fans):
                query_val(lib.nvmlDeviceSetDefaultFanSpeed_v2, handle, fan_idx)
            print("Reset ready (reverted Powerlimit/Clocks/Offsets/Fans where supported).")

        if power_watts is not None:
            limit_mw = int(round(power_watts * 1000))
            check_rc(lib, lib.nvmlDeviceSetPowerManagementLimit(handle, limit_mw), "SetPowerLimit")
            cur_mw = ctypes.c_uint()
            check_rc(lib, lib.nvmlDeviceGetPowerManagementLimit(handle, ctypes.byref(cur_mw)), "GetPowerLimit")
            print(f"Powerlimit changed: {cur_mw.value / 1000:.1f} W ({cur_mw.value} mW)")

        if min_clock is not None and max_clock is not None:
            if min_clock == 0 and max_clock == 0:
                call_nvml(lib, lib.nvmlDeviceResetGpuLockedClocks, handle, action="ResetLockedClocks")
                print("Clockspeed lock removed (default)")
            else:
                if max_clock == 0:
                    hw_max = ctypes.c_uint()
                    check_rc(
                        lib,
                        lib.nvmlDeviceGetMaxClockInfo(handle, NVML_CLOCK_GRAPHICS, ctypes.byref(hw_max)),
                        "GetMaxClock",
                    )
                    max_clock = hw_max.value
                call_nvml(lib, lib.nvmlDeviceSetGpuLockedClocks, handle, min_clock, max_clock, action="SetLockedClocks")
                print(f"Clockspeed limited to: {min_clock} - {max_clock} MHz")

        if offset_mhz is not None:
            call_nvml(lib, lib.nvmlDeviceSetGpcClkVfOffset, handle, offset_mhz, action="SetOffset")
            cur_off = ctypes.c_int()
            if query_val(lib.nvmlDeviceGetGpcClkVfOffset, handle, ctypes.byref(cur_off)):
                print(f"Core-Offset changed: {cur_off.value:+d} MHz")
            else:
                print(f"Core-Offset changed: {offset_mhz:+d} MHz")

        if mem_offset_mhz is not None:
            call_nvml(lib, lib.nvmlDeviceSetMemClkVfOffset, handle, mem_offset_mhz, action="SetMemOffset")
            cur_mem_off = ctypes.c_int()
            if query_val(lib.nvmlDeviceGetMemClkVfOffset, handle, ctypes.byref(cur_mem_off)):
                print(f"Mem-Offset changed: {cur_mem_off.value:+d} MHz")
            else:
                print(f"Mem-Offset changed: {mem_offset_mhz:+d} MHz")

        if fan_speed is not None:
            num_fans, min_fan, max_fan = get_fan_info(lib, handle)
            clamped = max(min_fan, min(max_fan, fan_speed))
            if clamped != fan_speed:
                print(f"Note: requested {fan_speed} % clamped to allowed range ({min_fan}–{max_fan} %)")
            set_fans_speed(lib, handle, num_fans, clamped)
            print(f"Fan speed fixed to {clamped} % on {num_fans} fan(s) (use --reset to restore auto)")

        if status:
            print_status(lib, handle, gpu_index)

        if fan_curve is not None:
            run_fan_curve(lib, handle, fan_curve, interval=interval)
    finally:
        lib.nvmlShutdown()


def main():
    parser = argparse.ArgumentParser(description="Nvidia GPU Tuning & Monitoring over NVML")
    parser.add_argument("-g", "--gpu", type=int, default=0, help="GPU-Index (Default: 0)")
    parser.add_argument("-p", "--power", type=float, help="Powerlimit in Watt (e.g. 100)")
    parser.add_argument(
        "-c",
        "--clocks",
        type=int,
        nargs=2,
        metavar=("MIN", "MAX"),
        help="Limit min/max GPU clock in MHz (e.g. 300 1860)",
    )
    parser.add_argument("-o", "--offset", type=int, help="Core-Offset in MHz (e.g. 100)")
    parser.add_argument("-m", "--mem-offset", type=int, help="Memory-Offset in MHz (e.g. 500 or -200)")
    parser.add_argument("-f", "--fan", type=int, help="Set fixed fan speed in %% (use --reset to restore auto)")
    parser.add_argument(
        "--fan-curve",
        type=str,
        help="Run continuous fan curve TEMP:SPEED pairs (e.g. 50:30,70:45,85:75,95:100)",
    )
    parser.add_argument("--interval", type=float, default=2.0, help="Fan curve polling interval in seconds (Default: 2.0)")
    parser.add_argument("-r", "--reset", action="store_true", help="Reset all settings (including fans) to defaults")
    parser.add_argument("-s", "--status", action="store_true", help="Show actual values from sensors")

    args = parser.parse_args()

    if args.fan is not None and args.fan_curve is not None:
        parser.error("Use either --fan or --fan-curve, not both.")

    parsed_curve = None
    if args.fan_curve is not None:
        try:
            parsed_curve = parse_fan_curve(args.fan_curve)
        except ValueError as e:
            parser.error(str(e))

    no_action = not any([
        args.power is not None,
        args.clocks is not None,
        args.offset is not None,
        args.mem_offset is not None,
        args.fan is not None,
        parsed_curve is not None,
        args.reset,
        args.status,
    ])
    show_status = args.status or no_action
    min_clk, max_clk = args.clocks if args.clocks else (None, None)

    try:
        configure_gpu(
            gpu_index=args.gpu,
            power_watts=args.power,
            min_clock=min_clk,
            max_clock=max_clk,
            offset_mhz=args.offset,
            mem_offset_mhz=args.mem_offset,
            fan_speed=args.fan,
            fan_curve=parsed_curve,
            interval=args.interval,
            reset=args.reset,
            status=show_status,
        )
        if no_action:
            print("\n(Show all options: ./nv-gputune.py -h)")
    except RuntimeError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()