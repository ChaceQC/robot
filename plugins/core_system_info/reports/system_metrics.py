from __future__ import annotations

import os
import time
from dataclasses import dataclass
from datetime import datetime

import psutil


START_TIME = time.time()


@dataclass(frozen=True, slots=True)
class SystemReportMetrics:
    time: str
    pid: int
    uptime: str
    sys_cpu: str
    proc_cpu: str
    sys_mem_perc: str
    sys_mem_used: str
    sys_mem_total: str
    proc_mem: str
    threads: int
    cpu_p_end: float
    cpu_o_end: float
    mem_p_end: float
    mem_o_end: float


def format_uptime(uptime_sec: float) -> str:
    hours, minutes = divmod(int(uptime_sec // 60), 60)
    seconds = int(uptime_sec % 60)
    return f"{hours:02d}时{minutes:02d}分{seconds:02d}秒"


def collect_system_report_metrics(*, start_time: float = START_TIME) -> SystemReportMetrics:
    sys_mem = psutil.virtual_memory()
    proc = psutil.Process(os.getpid())

    with proc.oneshot():
        sys_cpu_total = psutil.cpu_percent(interval=0.5)
        proc_cpu = proc.cpu_percent()
        other_cpu = max(0, sys_cpu_total - proc_cpu)

        mem_total = sys_mem.total
        proc_mem_val = proc.memory_info().rss
        proc_mem_perc = (proc_mem_val / mem_total) * 100
        other_mem_perc = sys_mem.percent - proc_mem_perc

        return SystemReportMetrics(
            time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            pid=os.getpid(),
            uptime=format_uptime(time.time() - start_time),
            sys_cpu=f"{sys_cpu_total:.1f}",
            proc_cpu=f"{proc_cpu:.1f}",
            sys_mem_perc=f"{sys_mem.percent:.1f}",
            sys_mem_used=f"{sys_mem.used / 1024 ** 3:.2f} GB",
            sys_mem_total=f"{sys_mem.total / 1024 ** 3:.2f} GB",
            proc_mem=f"{proc_mem_val / 1024 ** 2:.2f} MB",
            threads=proc.num_threads(),
            cpu_p_end=proc_cpu * 3.6,
            cpu_o_end=(proc_cpu + other_cpu) * 3.6,
            mem_p_end=proc_mem_perc * 3.6,
            mem_o_end=(proc_mem_perc + other_mem_perc) * 3.6,
        )
