"""What a process has used, asked from the system: on macOS, more than `wait4` tells."""
import ctypes
import os
import platform

FIELDS = ("user_time system_time pkg_idle_wkups interrupt_wkups pageins wired_size resident_size phys_footprint "
          "start_abstime exit_abstime child_user_time child_system_time child_pkg_idle_wkups child_interrupt_wkups "
          "child_pageins child_elapsed_abstime diskio_bytesread diskio_byteswritten qos_default qos_maintenance "
          "qos_background qos_utility qos_legacy qos_user_initiated qos_user_interactive billed_system_time "
          "serviced_system_time logical_writes lifetime_max_phys_footprint instructions cycles billed_energy "
          "serviced_energy interval_max_phys_footprint runnable_time").split()


class RusageV4(ctypes.Structure):
    _fields_ = [("uuid", ctypes.c_uint8 * 16)] + [(name, ctypes.c_uint64) for name in FIELDS]


class Timebase(ctypes.Structure):
    _fields_ = [("numer", ctypes.c_uint32), ("denom", ctypes.c_uint32)]


LIB = ctypes.CDLL("/usr/lib/libSystem.B.dylib") if platform.system() == "Darwin" else None
TICK = 1.0
if LIB:
    base = Timebase()
    LIB.mach_timebase_info(ctypes.byref(base))
    TICK = base.numer / base.denom


def usage(pid):
    """The counters of one process, without its children. It works until the process is reaped.
    None where the system has no such call, or once the process is gone."""
    if not LIB:
        return None
    info = RusageV4()
    if LIB.proc_pid_rusage(pid, 4, ctypes.byref(info)) != 0:
        return None
    return {
        "cpu_ms": (info.user_time + info.system_time) * TICK / 1e6,
        "instructions_m": info.instructions / 1e6,
        "footprint_mb": info.phys_footprint / 1e6,
        "peak_footprint_mb": info.lifetime_max_phys_footprint / 1e6,
        "written_kb": info.logical_writes / 1e3,
        "wakeups": info.interrupt_wkups,
    }


def finish(proc):
    """Waits for a child and returns its counters, read before the system forgets them."""
    seen = None
    if LIB:  # Python has no `waitid` on macOS: wait for the end without reaping the process
        LIB.waitid(1, proc.pid, ctypes.create_string_buffer(256), 0x4 | 0x20)
        seen = usage(proc.pid)
    _, status, rusage = os.wait4(proc.pid, 0)
    proc.returncode = os.waitstatus_to_exitcode(status)
    seen = seen or {}
    seen["tree_cpu_ms"] = (rusage.ru_utime + rusage.ru_stime) * 1000  # with the children it waited for
    return seen
