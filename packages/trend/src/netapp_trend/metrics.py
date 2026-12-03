from dataclasses import asdict, dataclass
import re


def label(value):
    return re.sub(r"\s+", " ", str(value).strip())


@dataclass(frozen=True)
class Metric:
    name: str
    header: str
    unit: str
    basis: str = "not_declared"
    calibration: str = "source_declared_experimental"

    def to_dict(self):
        return asdict(self)


BASE = [
    Metric("throughput_mean", "平均 IO MiB/s", "MiB/s"),
    Metric("throughput_peak", "峰值 IO MiB/s", "MiB/s"),
    Metric("iops_mean", "平均 IOPS", "ops/s"),
    Metric("iops_peak", "峰值 IOPS", "ops/s"),
    Metric("latency_mean", "平均延迟 ms", "ms"),
    Metric("latency_peak", "峰值延迟 ms", "ms"),
]
MIX = [
    Metric("read_throughput_mean", "平均读 IO MiB/s", "MiB/s"),
    Metric("write_throughput_mean", "平均写 IO MiB/s", "MiB/s"),
    Metric("read_latency_mean", "平均读延迟 ms", "ms"),
    Metric("write_latency_mean", "平均写延迟 ms", "ms"),
    Metric("read_iops", "Read IOPS", "ops/s", "操作结构共同 分钟"),
    Metric("write_iops", "Write IOPS", "ops/s", "操作结构共同 分钟"),
    Metric("other_iops", "Other IOPS", "ops/s", "操作结构共同 分钟"),
    Metric("read_operation_share", "读操作占比 Read/(Read+Write)", "ratio", "读写操作共同 分钟"),
    Metric("write_operation_share", "写操作占比 Write/(Read+Write)", "ratio", "读写操作共同 分钟"),
    Metric("read_byte_share", "读数据量占比", "ratio", "读写数据共同 分钟"),
    Metric("write_byte_share", "写数据量占比", "ratio", "读写数据共同 分钟"),
    Metric("read_io_size", "平均 Read IO KiB", "KiB/op", "操作结构共同 分钟"),
    Metric("write_io_size", "平均 Write IO KiB", "KiB/op", "操作结构共同 分钟"),
    Metric("other_latency", "Other 延迟 ms", "ms", "操作结构共同 分钟"),
    Metric("latency_interval_p95", "区间延迟 P95 ms", "ms"),
    Metric("high_latency_minutes", "高延迟 >10ms 分钟", "minute"),
    Metric("high_latency_longest_minutes", "高延迟最长 分钟", "minute"),
]
NETWORK = [
    Metric("throughput_mean", "平均 IO MiB/s", "MiB/s", "带宽比有效 时长 分钟"),
    Metric("throughput_peak", "峰值 IO MiB/s", "MiB/s", "带宽比有效 时长 分钟"),
    Metric("port_latency", "端口延迟 ms", "ms", calibration="counter_unverified"),
    Metric("combined_utilization_mean", "平均合计 带宽比", "ratio", "带宽比有效 时长 分钟"),
    Metric("combined_utilization_peak", "峰值合计 带宽比", "ratio", "带宽比有效 时长 分钟"),
    Metric("link_speed", "链路速度 Gb/s", "Gb/s"),
    Metric("rx_throughput_mean", "平均接收 MiB/s", "MiB/s"),
    Metric("tx_throughput_mean", "平均发送 MiB/s", "MiB/s"),
    Metric("rx_utilization_mean", "平均 RX 使用率", "ratio"),
    Metric("tx_utilization_mean", "平均 TX 使用率", "ratio"),
    Metric("rx_throughput_peak", "原生 RX 峰值 MiB/s", "MiB/s"),
    Metric("tx_throughput_peak", "原生 TX 峰值 MiB/s", "MiB/s"),
    Metric("rx_utilization_peak", "RX 峰值利用率", "ratio"),
    Metric("tx_utilization_peak", "TX 峰值利用率", "ratio"),
    Metric("rx_high_minutes", "RX 高利用 分钟", "minute"),
    Metric("tx_high_minutes", "TX 高利用 分钟", "minute"),
    Metric("rx_high_longest_minutes", "RX 高利用最长 分钟", "minute"),
    Metric("tx_high_longest_minutes", "TX 高利用最长 分钟", "minute"),
] + [Metric(name + "_increment", name + " 窗口增量", "count") for name in (
    "rx_discards", "rx_errors", "rx_no_buffers", "rx_total_discards", "tx_discards", "tx_errors"
)]
REGISTRY = {
    "nodes": BASE + [
        Metric("cpu_mean", "平均 CPU 使用率", "ratio"),
        Metric("cpu_peak", "峰值 CPU 使用率", "ratio"),
        Metric("cpu_interval_p95", "CPU 区间 P95", "ratio"),
        Metric("cpu_high_threshold", "CPU 高负载阈值", "ratio"),
        Metric("cpu_high_minutes", "CPU 高负载 分钟", "minute"),
        Metric("cpu_high_longest_minutes", "高负载最长 分钟", "minute"),
    ],
    "volumes": BASE + MIX,
    "fg_members": BASE + MIX + [
        Metric("iops_peer_ratio", "IOPS / 其他成员均值", "multiple"),
        Metric("throughput_peer_ratio", "吞吐 / 其他成员均值", "multiple"),
        Metric("hotspot_minutes", "相对热点 分钟", "minute"),
        Metric("hotspot_longest_minutes", "相对热点最长 分钟", "minute"),
    ],
    "fg_groups": [
        Metric("iops_mean", "大卷平均 IOPS", "ops/s", "共同有效 分钟"),
        Metric("throughput_mean", "大卷平均 MiB/s", "MiB/s", "共同有效 分钟"),
        Metric("received_members", "实收成员数", "count"),
        Metric("common_members", "共同有效成员数", "count"),
        Metric("coverage", "共同覆盖", "ratio"),
        Metric("hottest_iops_share", "最热 IOPS 占比", "ratio", "共同有效 分钟"),
        Metric("hottest_throughput_share", "最热吞吐占比", "ratio", "共同有效 分钟"),
        Metric("iops_max_mean_ratio", "最大/平均 IOPS", "multiple", "共同有效 分钟"),
        Metric("throughput_max_mean_ratio", "最大/平均吞吐", "multiple", "共同有效 分钟"),
        Metric("iops_cv", "成员 IOPS CV", "dimensionless", "共同有效 分钟"),
        Metric("throughput_cv", "成员吞吐 CV", "dimensionless", "共同有效 分钟"),
        Metric("skew_minutes", "成员偏斜 分钟", "minute"),
        Metric("skew_longest_minutes", "成员偏斜最长 分钟", "minute"),
        Metric("slowest_member_latency_mean", "该成员平均 ms", "ms"),
        Metric("slowest_member_high_latency_minutes", "该成员高延迟 分钟", "minute"),
    ],
    "fg_nodes": [
        Metric("member_count", "本节点成员数", "count"),
        Metric("iops_mean", "节点成员合计 IOPS", "ops/s", "共同 分钟"),
        Metric("throughput_mean", "节点成员合计 MiB/s", "MiB/s", "共同 分钟"),
        Metric("iops_share", "大卷 IOPS 占比", "ratio", "共同 分钟"),
        Metric("throughput_share", "大卷吞吐占比", "ratio", "共同 分钟"),
        Metric("iops_per_member", "每成员平均 IOPS", "ops/s", "共同 分钟"),
        Metric("throughput_per_member", "每成员平均 MiB/s", "MiB/s", "共同 分钟"),
        Metric("iops_normalized", "每成员IOPS/全组每成员", "multiple", "共同 分钟"),
        Metric("throughput_normalized", "每成员吞吐/全组每成员", "multiple", "共同 分钟"),
    ],
    "network_ports": NETWORK,
    "fabricpool": [
        Metric("throughput_mean", "平均 IO MiB/s", "MiB/s", "共同有效 分钟"),
        Metric("iops_mean", "平均 IOPS", "ops/s", "共同有效 分钟"),
        Metric("latency_mean", "云端平均延迟 ms", "ms", "共同有效 分钟", "pending_same_window_calibration"),
    ],
    "aggregates": BASE + [
        Metric("disk_utilization_mean", "平均磁盘 利用率", "ratio"),
        Metric("disk_utilization_peak", "峰值磁盘 利用率", "ratio"),
        Metric("disk_latency_mean", "磁盘层平均 延迟 ms", "ms"),
    ] + [spec for spec in MIX if spec.name in {
        "read_operation_share", "write_operation_share", "read_byte_share", "write_byte_share"
    }],
    "protocols": [
        Metric("iops_mean", "平均 IOPS", "ops/s", "IOPS有效 分钟"),
        Metric("throughput_mean", "平均 IO MiB/s", "MiB/s", "IO有效 分钟"),
        Metric("latency_mean", "协议平均延迟 ms", "ms", "延迟有效 分钟", "pending_source_specific_calibration"),
    ],
    "hotspot_ranking": [],
}
ATTRIBUTES = {
    label(value) for value in """
集群|节点|采样日期|资源 ID|数据备注|窗口开始 UTC+08:00|窗口结束 UTC+08:00|
SVM|逻辑卷|卷类型|成员数|所属节点|有效时长 分钟|有效开始 UTC+08:00|有效结束 UTC+08:00|
读写操作共同 分钟|读写数据共同 分钟|操作结构共同 分钟|有效覆盖|
Zombie 块数 wvblk_zombie_blks|待回收数据量 TiB (1024制)|Zombie 采样时点 UTC+08:00|
FlexGroup 大卷|成员卷|相对热点标记|Aggregate|大卷资源 ID|
卷|观察结论|共同有效 分钟|共同 分钟|最热 IOPS 成员|最热吞吐成员|平均最慢成员|承载节点|
端口|端口用途（Role）|链路状态|带宽比有效 时长 分钟|错误计数有效 分钟(最短)|
所属 IFGRP|ASUP 端口类型|用途配置时点 +08:00|用途来源（非PA同窗）|
方向|PA存储句柄|PA实例|归属确认|说明|协议|操作|类别|Counter依据|口径说明|
IOPS有效 分钟|延迟有效 分钟|IO有效 分钟|操作/延迟共同 分钟|IO有效时长 分钟|
排名维度|排名|平均 IOPS|平均 MiB/s|WAFL 平均延迟 ms
""".replace("\n", "").split("|") if value.strip()
}
