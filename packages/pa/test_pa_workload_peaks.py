import unittest

from pa_workload_peaks import apply, calculate, native_windows, synchronized_rates


def volume(name, svm="svm", style="FlexVol"):
    return {"resource_id": f"cluster|volume|{svm}|{name}", "volume": name, "svm": svm,
            "style": style, "iops_avg": 20, "iops_max": 25, "io_avg": 1, "io_max": 2}


def model(*rows):
    return {"sheets": [{"name": "Volume", "rows": rows,
                        "fields": [{"key": "iops_max"}, {"key": "io_max"}]}], "info": []}


def source(node, name, windows, wid="id", svm=""):
    return {"node": node, "cluster_uuid": "cluster", "instances": [{
        "id": wid, "identities": [(name, "volume", name + "-wid3", svm)],
        "conflict": False, "windows": windows,
    }]}


class WorkloadPeakTests(unittest.TestCase):
    def test_native_deltas_reject_gap_reset_and_outside_window(self):
        samples = {
            0: (1, 1, 1, 1, 1),
            60000: (3, 4, 5, 6, 7),
            180000: (4, 5, 6, 7, 8),
            240000: (1, 6, 7, 8, 9),
            300000: (3, 7, 9, 10, 11),
        }
        self.assertEqual(list(native_windows(samples, 0, 300000)),
                         [[0, 60000, 9, 11], [240000, 300000, 5, 4]])
        self.assertEqual(list(native_windows(samples, 1000, 299000)), [])

    def test_sums_matching_intervals_before_taking_maximum(self):
        first = [[0, 60000, 6000, 0], [60000, 120000, 600, 0]]
        second = [[5, 60005, 600, 0], [60005, 120005, 9000, 0]]
        self.assertEqual(max(row[2] for row in synchronized_rates([first, second])), 160)
        staggered = [[10000, 70000, 9000, 0]]
        self.assertEqual(synchronized_rates([first, staggered]), [])

    def test_parent_peak_uses_direct_workload_and_does_not_change_mean(self):
        parent = volume("group", style="FlexGroup")
        child = volume("group__0001")
        book = model(parent, child)
        sources = [source("one", "group", [[0, 60000, 1800, 60 * 2**20],
                                           [60000, 120000, 1200, 120 * 2**20]]),
                   source("one", "group__0001", [[0, 60000, 3600, 0]], wid="member")]
        proof = apply(book, sources)
        self.assertEqual((parent["iops_max"], parent["io_max"], child["iops_max"]), (30, 2, 60))
        self.assertEqual(parent["iops_avg"], 20)
        self.assertEqual(proof[parent["resource_id"]]["io_window"], (60000, 120000))

    def test_duplicate_volume_names_need_svm_evidence(self):
        left, right = volume("shared", "left"), volume("shared", "right")
        book = model(left, right)
        windows = [[0, 60000, 6000, 0]]
        unknown = calculate(book, [source("one", "shared", windows)])
        self.assertTrue(all(p["iops_max"] is None for p in unknown.values()))
        known = calculate(book, [source("one", "shared", windows, svm="right")])
        self.assertEqual(known[right["resource_id"]]["iops_max"], 100)
        self.assertIsNone(known[left["resource_id"]]["iops_max"])

    def test_missing_and_zero_conflict_do_not_fall_back_to_five_minutes(self):
        active, idle = volume("active"), volume("idle")
        idle.update(iops_avg=0, io_avg=0)
        windows = [[0, 60000, 0, 0]]
        proof = apply(model(active, idle), [source("one", "active", windows),
                                           source("one", "idle", windows, wid="idle-id")])
        self.assertIsNone(active["iops_max"])
        self.assertEqual(idle["iops_max"], 0)
        self.assertEqual(proof[active["resource_id"]]["status"], "Workload 零值与卷活动冲突")


if __name__ == "__main__":
    unittest.main()
