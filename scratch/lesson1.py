"""Step 1 — asyncio basics: one thread can overlap many waits.

KEY CONCEPT
    The event loop runs one task at a time and switches only at `await`.
    A task that is waiting uses no thread time, so many waits can overlap.

SIMPLE EXAMPLE
    await fake_infer("a")                                    # serial:
    await fake_infer("b")                                    #   1.0s

    await asyncio.gather(fake_infer("a"), fake_infer("b"))   # concurrent: 0.5s

DIAGRAM  (3 calls of 0.5s each, # = waiting)

    serial                             concurrent (gather)

    time  0    0.5   1.0   1.5         time  0    0.5
    p0    |#####|                      p0    |#####|
    p1          |#####|                p1    |#####|
    p2                |#####|          p2    |#####|
    total: 1.5s                        total: 0.5s

    gather returns [r0, r1, r2] in INPUT order, not finish order,
    so results[i] always belongs to prompts[i].

Run it:   .venv/bin/python scratch/lesson1.py
"""

import asyncio
import time

N = 10               # concurrent "requests"
INFER_SECONDS = 0.5  # how long each one waits


async def fake_infer(prompt: str) -> str:
    # Non-blocking wait: suspends this coroutine and frees the loop.
    # (time.sleep here would hold the thread instead — see Step 2.)
    await asyncio.sleep(INFER_SECONDS)
    return f"result:{prompt}"


async def run_serial(prompts: list[str]) -> list[str]:
    # Each call starts only after the previous one returns: no overlap.
    results: list[str] = []
    for p in prompts:
        results.append(await fake_infer(p))
    return results


async def run_concurrent(prompts: list[str]) -> list[str]:
    # gather schedules every coroutine as a Task, then waits for all of them.
    return await asyncio.gather(*(fake_infer(p) for p in prompts))


async def _timed(label: str, coro) -> list[str]:
    start = time.perf_counter()
    results = await coro
    elapsed = time.perf_counter() - start
    print(f"{label:<12} {elapsed:6.3f}s  for {len(results)} calls")
    return results


async def main() -> None:
    prompts = [f"p{i}" for i in range(N)]
    print(f"Running {N} fake inferences of {INFER_SECONDS}s each.\n")

    serial_results = await _timed("serial", run_serial(prompts))
    concurrent_results = await _timed("concurrent", run_concurrent(prompts))

    # Same answers both ways, and each result maps to its own prompt.
    assert serial_results == concurrent_results
    assert concurrent_results[4] == "result:p4"

    print(
        f"\nSerial waits back-to-back (~{N * INFER_SECONDS:.1f}s); "
        f"concurrent overlaps them (~{INFER_SECONDS:.1f}s), all on one thread."
    )
    print(f"Result for 'p4': {concurrent_results[4]!r} (input order, not finish order)")


if __name__ == "__main__":
    asyncio.run(main())
