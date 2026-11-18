from __future__ import annotations

from plugins.core_system_info.reports.system_metrics import SystemReportMetrics


def render_system_report_html(metrics: SystemReportMetrics, style: str) -> str:
    css_variables = (
        f"--cpu-p-end: {metrics.cpu_p_end}deg; "
        f"--cpu-o-end: {metrics.cpu_o_end}deg; "
        f"--mem-p-end: {metrics.mem_p_end}deg; "
        f"--mem-o-end: {metrics.mem_o_end}deg;"
    )

    return f"""
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
        <meta charset="UTF-8">
        <style>
{style}
        </style>
    </head>
    <body style="{css_variables}">
        <div class="card">
            <div class="header">
                <h2>设备运行状态报告</h2>
            </div>
            <div class="content">
                <div class="legend">
                    <div class="legend-item"><div class="dot" style="background:#a855f7"></div>程序占用</div>
                    <div class="legend-item"><div class="dot" style="background:#3b82f6"></div>其他已用</div>
                    <div class="legend-item"><div class="dot" style="background:#e5e7eb"></div>空闲未用</div>
                </div>

                <div class="charts-container">
                    <div class="chart-box">
                        <div class="pie-wrapper cpu-pie">
                            <div class="pie-inner">
                                <span class="perc-val">{metrics.sys_cpu}%</span>
                                <span class="perc-label">CPU 总负载</span>
                            </div>
                        </div>
                        <div style="font-size:12px; color:#666">系统 CPU 概览</div>
                    </div>
                    <div class="chart-box">
                        <div class="pie-wrapper mem-pie">
                            <div class="pie-inner">
                                <span class="perc-val">{metrics.sys_mem_perc}%</span>
                                <span class="perc-label">内存总占用</span>
                            </div>
                        </div>
                        <div style="font-size:12px; color:#666">系统内存概览</div>
                    </div>
                </div>

                <div class="stats-grid">
                    <div class="stat-box blue-line">
                        <div class="label">当前时间</div>
                        <div class="value">{metrics.time}</div>
                    </div>
                    <div class="stat-box orange-line">
                        <div class="label">进程运行时长</div>
                        <div class="value">{metrics.uptime}</div>
                    </div>
                    <div class="stat-box purple-line">
                        <div class="label">本程序 CPU 占用</div>
                        <div class="value">{metrics.proc_cpu}%</div>
                    </div>
                    <div class="stat-box purple-line">
                        <div class="label">本程序内存占用</div>
                        <div class="value">{metrics.proc_mem}</div>
                    </div>
                    <div class="stat-box blue-line">
                        <div class="label">系统内存详情</div>
                        <div class="value">{metrics.sys_mem_used} / {metrics.sys_mem_total}</div>
                    </div>
                    <div class="stat-box blue-line">
                        <div class="label">进程 PID / 线程数</div>
                        <div class="value">{metrics.pid} / {metrics.threads}</div>
                    </div>
                </div>
            </div>
            <div class="footer">
                [Bot] | © 2026 版权所有
            </div>
        </div>
    </body>
    </html>
    """
