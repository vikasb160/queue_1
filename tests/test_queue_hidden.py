# test_lifo.py
import os
import random
from pathlib import Path
from collections import deque
from cocotb_tools.runner import get_runner
import cocotb
from cocotb.clock import Clock
from cocotb.triggers import RisingEdge, Timer

CLOCK_PERIOD_NS = 10  # 100 MHz
MAX_RANDOM_DELAY = 10
NUM_TRANSACTIONS = 100


async def reset_dut(dut):
    """Apply reset similar to SV tb reset() task."""
    dut._log.info("Applying reset")

    # Drive safe defaults
    dut.s_valid.value = 0
    dut.s_value.value = 0
    dut.m_ready.value = 0

    # Reset sequence: 1 -> 0 -> 1 with some cycles in between
    dut.reset_n.value = 1
    for _ in range(10):
        await RisingEdge(dut.clock)

    dut.reset_n.value = 0
    for _ in range(10):
        await RisingEdge(dut.clock)

    dut.reset_n.value = 1
    for _ in range(10):
        await RisingEdge(dut.clock)

    dut._log.info("Reset complete")


async def producer(dut, expected_queue: deque):
    """
    Producer: generates NUM_TRANSACTIONS random values,
    sends them through s_value/s_valid, obeying s_ready.
    """
    bits = len(dut.s_value)   # width in bits
    max_val = (1 << bits) - 1
    sent = 0

    dut.s_valid.value = 0

    while sent < NUM_TRANSACTIONS:
        # Random idle cycles before next transfer
        delay = 0
        if MAX_RANDOM_DELAY != 0:
            # 50% chance to have zero delay, like SV "zero_delay" logic
            if random.randint(0, 1) == 0:
                delay = 0
            else:
                delay = random.randint(1, MAX_RANDOM_DELAY)

        for _ in range(delay):
            dut.s_valid.value = 0
            await RisingEdge(dut.clock)

        # Create random data and enqueue to golden queue
        value = random.randint(0, max_val)
        expected_queue.append(value)

        dut.s_value.value = value
        dut.s_valid.value = 1

        # Wait until handshake completes (s_valid & s_ready)
        while True:
            await RisingEdge(dut.clock)
            if dut.s_valid.value and dut.s_ready.value:
                # One transfer completed
                dut._log.debug(f"Producer sent value 0x{value:0X}")
                break

        sent += 1

    # Deassert valid once done
    dut.s_valid.value = 0
    dut._log.info("Producer finished sending all transactions")


async def consumer(dut, expected_queue: deque):
    """
    Consumer: drives m_ready with random gaps,
    checks that m_value matches the expected sequence
    whenever m_valid & m_ready handshakes.
    """
    received = 0
    dut.m_ready.value = 0

    while received < NUM_TRANSACTIONS:
        # Random idle cycles with m_ready deasserted
        delay = 0
        if MAX_RANDOM_DELAY != 0:
            if random.randint(0, 1) == 0:
                delay = 0
            else:
                delay = random.randint(1, MAX_RANDOM_DELAY)

        for _ in range(delay):
            dut.m_ready.value = 0
            await RisingEdge(dut.clock)

        # Now assert ready and wait for a valid transfer
        dut.m_ready.value = 1

        while True:
            await RisingEdge(dut.clock)
            if dut.m_valid.value and dut.m_ready.value:
                got = int(dut.m_value.value)
                assert len(expected_queue) > 0, (
                    f"Got data 0x{got:0X} but expected_queue is empty!"
                )
                exp = expected_queue.popleft()

                dut._log.info(
                    f"Consumer received value 0x{got:0X}, expected 0x{exp:0X}"
                )
                assert got == exp, (
                    f"Mismatch at transaction {received}: "
                    f"got 0x{got:0X}, expected 0x{exp:0X}"
                )

                received += 1
                break

        # After handshake, we'll go back up to possibly idle again

    dut.m_ready.value = 0
    dut._log.info("Consumer finished receiving all transactions")


@cocotb.test()
async def queue_randomized_test(dut):
    """
    Top-level cocotb test:
    - Starts clock
    - Resets DUT
    - Runs producer/consumer concurrently with random delays
    - Verifies FIFO ordering for NUM_TRANSACTIONS transfers
    """

    # Optional: deterministic seed via env var
    seed_env = os.getenv("SEED")
    if seed_env is not None:
        seed = int(seed_env)
    else:
        seed = 12345
    random.seed(seed)
    dut._log.info(f"Using random seed {seed}")

    # Start clock
    cocotb.start_soon(Clock(dut.clock, CLOCK_PERIOD_NS, unit="ns").start())

    # Reset DUT
    await reset_dut(dut)

    # Log parameterization if accessible (optional)
    try:
        dut._log.info(f"DUT parameters: NUMS={int(dut.NUMS)}, "
                      f"BITS={int(dut.BITS)}, "
                      f"VALID={int(dut.VALID)}, "
                      f"READY={int(dut.READY)}")
    except Exception:
        dut._log.info("Could not read DUT parameters (simulator-dependent)")

    # Python "mailbox" equivalent
    expected_queue = deque()

    # Run producer and consumer concurrently
    prod_coro = cocotb.start_soon(producer(dut, expected_queue))
    cons_coro = cocotb.start_soon(consumer(dut, expected_queue))

    await prod_coro
    await cons_coro

    dut._log.info("Queue test completed successfully")

def test_queue_hidden_runner():
    sim = os.getenv("SIM", "icarus")

    proj_path = Path(__file__).resolve().parent.parent

    sources = [proj_path / "sources/queue.v"]

    runner = get_runner(sim)
    runner.build(
        sources=sources,
        hdl_toplevel="queue",
        always=True,
    )
    runner.test(hdl_toplevel="queue", test_module="test_queue_hidden")