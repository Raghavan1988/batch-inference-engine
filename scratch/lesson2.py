"""Step 2 — the blocking trap + executors.

KEY CONCEPT
    A blocking call made on the event-loop thread freezes every task.
    Offload it instead:
      - to a THREAD  if the call releases the GIL (sleep, I/O, GPU compute)
      - to a PROCESS if it is pure-Python CPU work (which holds the GIL)

SIMPLE EXAMPLE
    result = blocking_infer(p)                            # freezes the loop
    result = await asyncio.to_thread(blocking_infer, p)   # loop stays free

DIAGRAM  (3 calls, # = busy, . = free)

    1. FREEZE: blocking call on the loop thread
       loop thread  |##p0##|##p1##|##p2##|      1.5s, nothing else can run

    2. FIX: asyncio.to_thread
       loop thread  |......|                    free to serve other tasks
       worker 1     |##p0##|
       worker 2     |##p1##|
       worker 3     |##p2##|                    0.5s

    3. GIL: CPU-bound Python
       threads      |#p0#|#p1#|#p2#|            one shared GIL: they take turns
       processes    |#p0#|                      one GIL each: real parallelism
                    |#p1#|
                    |#p2#|

    The GPU call behaves like case 2: generate() releases the GIL, so one
    thread is enough, and the model stays single-copy in VRAM.

Run it:   .venv/bin/python scratch/lesson2.py
"""

import asyncio
import os
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

N = 10               # concurrent "requests" for demos 1 and 2
INFER_SECONDS = 0.5  # how long each fake inference blocks

N_CPU_TASKS = min(8, os.cpu_count() or 4)  # parallel CPU jobs for demo 3
CPU_WORK = 8_000_000                       # loop iterations per CPU job


def blocking_infer(prompt: str) -> str:
    # Stand-in for the GPU call: holds its thread but releases the GIL.
    time.sleep(INFER_SECONDS)
    return f"result:{prompt}"


def cpu_bound(n: int) -> int:
    # Pure-Python loop: holds the GIL throughout.
    # Top-level so ProcessPoolExecutor can pickle it.
    total = 0
    for i in range(n):
        total += i * i
    return total


async def demo_freeze(prompts: list[str]) -> list[str]:
    async def one(p: str) -> str:
        # No await: runs to completion before the loop can switch.
        return blocking_infer(p)

    return await asyncio.gather(*(one(p) for p in prompts))


async def demo_offload(prompts: list[str]) -> list[str]:
    # to_thread runs the call on the default thread pool and returns an awaitable.
    return await asyncio.gather(*(asyncio.to_thread(blocking_infer, p) for p in prompts))


async def demo_cpu(executor, n_tasks: int, work: int) -> list[int]:
    # run_in_executor lets us choose the pool: threads or processes.
    loop = asyncio.get_running_loop()
    return await asyncio.gather(
        *(loop.run_in_executor(executor, cpu_bound, work) for _ in range(n_tasks))
    )


async def timed(label: str, coro) -> tuple[float, object]:
    start = time.perf_counter()
    result = await coro
    elapsed = time.perf_counter() - start
    print(f"  {label:<38} {elapsed:6.3f}s")
    return elapsed, result


async def main() -> None:
    prompts = [f"p{i}" for i in range(N)]

    print(f"\n[Demos 1 & 2]  {N} blocking calls of {INFER_SECONDS}s each\n")
    t_freeze, r1 = await timed("1. blocking call on the loop thread", demo_freeze(prompts))
    t_offl, r2 = await timed("2. offloaded via asyncio.to_thread", demo_offload(prompts))
    assert r1 == r2 and r2[3] == "result:p3"  # same results, same order
    print(f"     -> offloading was ~{t_freeze / t_offl:.0f}x faster.\n")

    # Baseline: one CPU job on its own.
    s = time.perf_counter()
    cpu_bound(CPU_WORK)
    one_cpu = time.perf_counter() - s
    serial_est = N_CPU_TASKS * one_cpu

    print(
        f"[Demo 3]  {N_CPU_TASKS} CPU-bound jobs (~{one_cpu:.3f}s each) "
        f"on {os.cpu_count()} cores; serial would be ~{serial_est:.2f}s\n"
    )
    with ThreadPoolExecutor() as tpe:
        job = demo_cpu(tpe, N_CPU_TASKS, CPU_WORK)
        t_thr, _ = await timed("3a. CPU-bound on threads (shared GIL)", job)
    with ProcessPoolExecutor() as ppe:
        job = demo_cpu(ppe, N_CPU_TASKS, CPU_WORK)
        t_proc, _ = await timed("3b. CPU-bound on processes (own GILs)", job)
    print(
        f"     -> threads:   {serial_est / t_thr:.1f}x vs serial (no real speedup)\n"
        f"        processes: {serial_est / t_proc:.1f}x vs serial (real parallelism)"
    )


if __name__ == "__main__":
    asyncio.run(main())
