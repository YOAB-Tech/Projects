"""Sample the search worker without retaining engines, parameters or price data."""

from contextlib import contextmanager
import csv
import gc
from threading import Event, Thread
from time import perf_counter, process_time

import psutil


MIB = 1024 ** 2


class TrialMemory:
    """One sidecar per search, keyed by the run number in candidates.jsonl."""

    def __init__(self, directory, enabled):
        self.path = directory / "trial_memory.csv"
        self.enabled = enabled

    def _disable(self, error):
        self.enabled = False
        print(f"[Memory] Sampling disabled ({error})", flush=True)

    @contextmanager
    def measure(self, run):
        if not self.enabled:
            yield
            return

        stop = Event()
        peak = child_peak = child_count = 0
        available = None
        gc_start = gc_time = 0.0

        def on_gc(phase, info):
            nonlocal gc_start, gc_time
            if phase == "start":
                gc_start = perf_counter()
            elif gc_start:
                gc_time += perf_counter() - gc_start
                gc_start = 0.0

        def sample():
            nonlocal peak, child_peak, child_count, available
            info = worker.memory_info()
            peak = max(peak, info.rss)
            free = psutil.virtual_memory().available
            available = free if available is None else min(available, free)
            children = worker.children(recursive=True)
            child_count = max(child_count, len(children))
            total = 0
            for child in children:
                try:
                    total += child.memory_info().rss
                except psutil.NoSuchProcess:
                    continue
            child_peak = max(child_peak, total)
            return info

        def monitor():
            try:
                while not stop.wait(0.2):
                    sample()
            except (psutil.Error, OSError, RuntimeError) as error:
                self._disable(error)

        try:
            worker = psutil.Process()
            before = sample()
            thread = Thread(target=monitor, name="trial-memory", daemon=True)
            thread.start()
        except (psutil.Error, OSError, RuntimeError) as error:
            self._disable(error)
            yield
            return

        gc.callbacks.append(on_gc)
        start, cpu = perf_counter(), process_time()
        try:
            yield
        finally:
            elapsed, used = perf_counter() - start, process_time() - cpu
            gc.callbacks.remove(on_gc)
            stop.set()
            thread.join()
            if self.enabled:
                try:
                    after = sample()
                    # Windows counts soft and hard faults together.
                    faults = (after.num_page_faults - before.num_page_faults
                              if hasattr(before, "num_page_faults") else "")
                    row = dict(
                        run=run, elapsed_s=round(elapsed, 5), cpu_s=round(used, 5),
                        rss_start_mib=round(before.rss / MIB, 2), rss_peak_mib=round(peak / MIB, 2),
                        rss_end_mib=round(after.rss / MIB, 2), child_count=child_count,
                        child_peak_mib=round(child_peak / MIB, 2),
                        available_min_mib=round(available / MIB, 2),
                        gc_ms=round(gc_time * 1000, 2), page_faults=faults,
                    )
                    with self.path.open("a", newline="", encoding="utf8") as stream:
                        writer = csv.DictWriter(stream, fieldnames=row)
                        if not stream.tell():
                            writer.writeheader()
                        writer.writerow(row)
                    if elapsed >= 5 or available < 2 * 1024 ** 3:
                        print(f"[Memory] Trial {run} · peak {peak / MIB:.0f} MiB · "
                              f"children {child_peak / MIB:.0f} MiB · free {available / MIB:.0f} MiB · "
                              f"GC {gc_time:.2f}s", flush=True)
                except (psutil.Error, OSError, RuntimeError, csv.Error) as error:
                    self._disable(error)
