"""Decode native one-minute PA Workload peaks without estimating split intervals."""
from collections import defaultdict
import gzip
import io
import re
import tarfile

from pa_capabilities import definitions
from pa_probe import metadata_root, records
from prepare_performance_report import field
from validate_pa import read_member, source_digest, verify_md5


QUEUE = "workload_queue_nblade"
COUNTERS = ("iops", "read_data", "write_data")
KEYS = ("archive_uuid_hi", "archive_uuid_lo")
METRIC_VERSION = "pa-window-v2.4-workload-peak"
ALIGNMENT_MS = 250


def native_windows(samples, start, end):
    ordered = sorted(samples.items())
    for (a, early), (b, late) in zip(ordered, ordered[1:]):
        if not start <= a < b <= end or not 59500 <= b - a <= 60500:
            continue
        delta = [right - left for left, right in zip(early, late)]
        if min(delta) < 0:
            continue
        yield [a, b, sum(delta[:3]), sum(delta[3:])]


def extract(path, info):
    """Identify volume Workloads by archive UUID, then difference native counters."""
    if source_digest(path) != info["source_sha256"]:
        raise ValueError("Workload PA source changed")
    identities, samples, conflicts = defaultdict(set), defaultdict(dict), set()
    with tarfile.open(fileobj=io.BytesIO(read_member(path, "performance-archives.tar"))) as archive:
        for member in archive.getmembers():
            if not member.name.endswith(".ccma.meta"):
                continue
            group = member.name.split("/ccma/", 1)[1].rsplit("/", 1)[0]
            if group not in ("kernel", "kernel/asup", "kernel/opm"):
                continue
            meta = metadata_root(archive.extractfile(member).read())
            if (meta.findtext("system/hostname"), meta.findtext("system/node_uuid")) != (
                    info["node"], info["node_uuid"]):
                raise ValueError("Workload metadata identity mismatch")
            schema = definitions(meta)
            objects = {name for name in ("workload", "workload_volume") if
                       {"data_object_name", "instance_name"} & schema.get(name, {}).keys()}
            queue = schema.get(QUEUE, {})
            if group == "kernel/opm" and all(
                key in queue and 60000 in queue[key]["periods"] and
                queue[key]["size"] == (24 if key == "iops" else 8) for key in COUNTERS
            ) and queue["iops"]["array_labels"] == ["read", "write", "other"]:
                objects.add(QUEUE)
            if not objects:
                continue
            names = {(obj, name) for obj in objects
                     for name in ("instance_name", "data_object_name", "data_object_type",
                                  "vserver_name", *COUNTERS) if name in schema[obj]}
            verify_md5(archive, member.name)
            data = gzip.decompress(archive.extractfile(member.name[:-5] + ".gz").read())
            for row in records(meta, data, objects, array_counters={(QUEUE, "iops")}, counter_names=names):
                obj, raw = row["object"], row["raw"]
                identity = tuple(raw.get(key) for key in KEYS)
                if None in identity or identity == (0, 0):
                    continue
                if obj != QUEUE:
                    name = raw.get("data_object_name")
                    kind = raw.get("data_object_type")
                    instance = raw.get("instance_name") or ""
                    if name or instance or kind:
                        identities[identity].add((name or "", kind or "", instance, raw.get("vserver_name") or ""))
                elif row["period_ms"] == 60000 and all(key in raw for key in COUNTERS):
                    stamp = row["timestamp_ms"]
                    points = samples[identity]
                    value = (*raw["iops"].values(), raw["read_data"], raw["write_data"])
                    if stamp in points and points[stamp] != value:
                        conflicts.add(identity)
                    points[stamp] = value
            del data
    return {
        "node": info["node"], "cluster_uuid": info["cluster_uuid"], "sha256": info["source_sha256"],
        "instances": [{"id": f"{key[0]:016x}{key[1]:016x}", "identities": sorted(identities[key]),
                       "conflict": key in conflicts,
                       "windows": list(native_windows(samples[key], info["requested_start_ms"],
                                                      info["requested_end_ms"]))}
                      for key in sorted(samples.keys() | identities.keys())],
    }


def synchronized_rates(node_windows):
    """Sum matched actual intervals; refuse phases that would need interpolation."""
    if not node_windows or any(not windows for windows in node_windows):
        return []
    active = [windows for windows in node_windows if any(w[2] or w[3] for w in windows)]
    if len(active) < 2:
        return [(a, b, ops * 1000 / (b - a), size * 1000 / (b - a) / 2**20)
                for a, b, ops, size in (active or node_windows)[0]]
    # Require both boundaries to match. The tolerance covers small PA clock jitter,
    # not staggered sampling. Do not add a neighbor's independent peak.
    others = [{round(w[0] / 1000): w for w in windows} for windows in active[1:]]
    rates = []
    for base in active[0]:
        start, end = base[:2]
        second = round(start / 1000)
        matched = [base]
        for index in others:
            candidates = [index[k] for k in range(second - 1, second + 2) if k in index
                          and abs(index[k][0] - start) <= ALIGNMENT_MS
                          and abs(index[k][1] - end) <= ALIGNMENT_MS]
            if len(candidates) != 1:
                break
            matched.extend(candidates)
        if len(matched) == len(active):
            rates.append((start, end,
                          sum(ops * 1000 / (b - a) for a, b, ops, _ in matched),
                          sum(size * 1000 / (b - a) / 2**20 for a, b, _, size in matched)))
    return rates


def calculate(model, evidence):
    tables = [s for s in model["sheets"] if s["name"] in ("Volume", "FlexGroup")]
    volumes = defaultdict(set)
    for table in tables:
        for row in table["rows"]:
            cluster = row["resource_id"].split("|", 1)[0]
            volumes[cluster, row["volume"]].add(row["svm"])
    instances = defaultdict(lambda: defaultdict(list))
    for source in evidence:
        for instance in source["instances"]:
            instances[source["cluster_uuid"]][instance["id"]].append((source["node"], instance))
    matches = defaultdict(list)
    for cluster, ids in instances.items():
        for key, items in ids.items():
            names, types, svms, instance_names = set(), set(), set(), set()
            for _, item in items:
                for name, kind, instance_name, svm in item["identities"]:
                    if name:
                        names.add(name)
                    if kind:
                        types.add(kind)
                    if svm:
                        svms.add(svm)
                    if instance_name:
                        instance_names.add(re.sub(r"-wid\d+$", "", instance_name))
            if types != {"volume"} or len(names) != 1 or not names.issuperset(instance_names):
                continue
            name = next(iter(names))
            valid_svms = volumes[cluster, name]
            if len(valid_svms) == 1 and (not svms or svms == valid_svms):
                matches[cluster, name, next(iter(valid_svms))].append((key, items))
            elif len(svms) == 1 and svms <= valid_svms:
                matches[cluster, name, next(iter(svms))].append((key, items))
    result = {}
    for table in tables:
        for row in table["rows"]:
            rid = row["resource_id"]
            keys = matches[rid.split("|", 1)[0], row["volume"], row["svm"]]
            detail = {"status": "Workload 1 分钟缺失或身份不唯一", "io_max": None, "iops_max": None}
            if len(keys) == 1:
                key, items = keys[0]
                observed = [(node, i) for node, i in items if i["windows"] or i["conflict"]]
                detail.update(workload_id=key, nodes=[node for node, _ in observed])
                if observed and not any(i["conflict"] for _, i in observed):
                    rates = synchronized_rates([i["windows"] for _, i in observed])
                    if rates:
                        io_peak, iops_peak = (max(rates, key=lambda w: w[j]) for j in (3, 2))
                        # A known-active native volume with only zero Workload deltas
                        # has contradictory evidence. A zero on a truly idle series is valid.
                        active = (row.get("io_avg") or 0) > 0 or (row.get("iops_avg") or 0) > 0
                        if not active or io_peak[3] or iops_peak[2]:
                            detail.update(status="Workload 1 分钟", io_max=io_peak[3],
                                          iops_max=iops_peak[2], io_window=io_peak[:2],
                                          iops_window=iops_peak[:2], intervals=len(rates))
                        else:
                            detail["status"] = "Workload 零值与卷活动冲突"
                    elif observed:
                        detail["status"] = "Workload 多节点采样窗口不对齐"
            result[rid] = detail
    return result


def apply(model, evidence):
    result = calculate(model, evidence)
    for table in model["sheets"]:
        if table["name"] not in ("Volume", "FlexGroup"):
            continue
        fields = table["fields"]
        index = next(i for i, f in enumerate(fields) if f["key"] == "iops_max") + 1
        if not any(f["key"] == "rate_source" for f in fields):
            fields.insert(index, field("rate_source", "IO / IOPS 样本来源", 49))
        for row in table["rows"]:
            detail = result[row["resource_id"]]
            base = row.get("rate_source") or ("FlexGroup 共同 5 分钟" if row.get("style") == "FlexGroup"
                                             else "Volume 原生 5 分钟")
            row.update(io_max=detail["io_max"], iops_max=detail["iops_max"],
                       rate_source=f"平均/P95 {base}；峰值 {detail['status']}")
    model["metric_version"] = METRIC_VERSION
    model["info"].extend([
        ["卷峰值", "Volume/FlexGroup 峰值 IOPS 与 IO 取有效原生约 1 分钟 Workload 最高速率。"
         "Workload IOPS 为读写及其他操作，吞吐为读写字节除以有效秒数。大卷取其直接 Workload。"
         "多节点活动仅汇总实际对齐的区间，缺失、歧义或错相显示 N/A。平均与 P95 仍为原有窗口。"],
        ["各层粒度", "Node IOPS/IO 使用 1 分钟 system；Aggr 使用自身磁盘传输和吞吐采样。"
         "仅卷 IOPS/IO 峰值切换 Workload。趋势比较时应区分历史 5 分钟峰值。"],
    ])
    return result
