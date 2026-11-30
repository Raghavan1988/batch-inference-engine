"""Step 1 — asyncio basics: one thread can overlap many waits.

KEY CONCEPT
    The event loop runs one task at a time and switches only at `await`.
    Waiting (an `await`) overlaps across tasks. CPU work (no `await`) does not:
    it holds the thread, so it runs one task after another.

SIMPLE EXAMPLE
    10 requests arrive together. Each does 50ms of CPU work, then awaits 500ms.

        async def fake_infer(prompt):
            busy(0.05)                  # CPU work: holds the thread
            await asyncio.sleep(0.5)    # waiting: frees the thread

        await asyncio.gather(*(fake_infer(p) for p in prompts))

    How long for all 10?   NOT 10 x 550ms = 5.5s (that is the serial answer).
    It is  N x cpu + wait  =  10 x 50ms + 500ms  =  1000ms.

DIAGRAM  (C = CPU work, # = waiting, times in ms)

    time   0    50   100        450  500  550  600        950  1000
    p0     |CCCC|####################################|
    p1          |CCCC|####################################|
    ...
    p9                          |CCCC|#########################|

    CPU blocks sit end to end: 10 x 50ms = 500ms before the last wait starts.
    Waits overlap: each one still takes only 500ms.

    first request done at  550ms
    last request done at  1000ms   <- the tail a p99 SLO sees

    gather returns results in INPUT order, not finish order,
    so results[i] always belongs to prompts[i].

Run it:   .venv/bin/python scratch/lesson1.py
"""

import asyncio
import time

N = 10               # requests arriving together
CPU_SECONDS = 0.05   # CPU work per request (holds the thread)
WAIT_SECONDS = 0.5   # awaitable wait per request (frees the thread)


def busy(seconds: float) -> None:
    # Spin the CPU without yielding: stands in for parsing, tokenizing, etc.
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        pass


async def fake_infer(prompt: str, cpu: float, t0: float) -> tuple[str, float]:
    busy(cpu)                         # no await: the loop cannot switch here
    await asyncio.sleep(WAIT_SECONDS)  # await: the loop runs other tasks
    return f"result:{prompt}", time.perf_counter() - t0


async def run_serial(prompts: list[str], cpu: float) -> list[tuple[str, float]]:
    # Each call starts only after the previous one returns: nothing overlaps.
    t0 = time.perf_counter()
    outcomes = []
    for p in prompts:
        outcomes.append(await fake_infer(p, cpu, t0))
    return outcomes


async def run_concurrent(prompts: list[str], cpu: float) -> list[tuple[str, float]]:
    # gather schedules every coroutine as a Task, then waits for all of them.
    t0 = time.perf_counter()
    #return [await fake_infer(p, cpu, t0) for p in prompts]
    return await asyncio.gather(*(fake_infer(p, cpu, t0) for p in prompts))


def report(label: str, outcomes: list[tuple[str, float]]) -> list[str]:
    done_ms = [t * 1000 for _, t in outcomes]
    print(
        f"  {label:<28} total {max(done_ms):5.0f}ms   "
        f"first done {done_ms[0]:5.0f}ms   last done {done_ms[-1]:5.0f}ms"
    )
    return [result for result, _ in outcomes]


async def main() -> None:
    prompts = [f"p{i}" for i in range(N)]

    print(f"\n{N} requests, waiting only ({WAIT_SECONDS * 1000:.0f}ms each)\n")
    serial = report("serial", await run_serial(prompts, cpu=0))
    concurrent = report("concurrent (gather)", await run_concurrent(prompts, cpu=0))

    # Same answers both ways, and each result maps to its own prompt.
    assert serial == concurrent
    assert concurrent[4] == "result:p4"

    print(
        f"\n{N} requests, {CPU_SECONDS * 1000:.0f}ms CPU work "
        f"+ {WAIT_SECONDS * 1000:.0f}ms wait each\n"
    )
    report("concurrent (gather)", await run_concurrent(prompts, cpu=CPU_SECONDS))

    predicted = (N * CPU_SECONDS + WAIT_SECONDS) * 1000
    print(
        f"\n  predicted: N x cpu + wait = {N} x {CPU_SECONDS * 1000:.0f}ms "
        f"+ {WAIT_SECONDS * 1000:.0f}ms = {predicted:.0f}ms"
    )


if __name__ == "__main__":
    asyncio.run(main())
