"""Wait for something in a running network, instead of guessing how long it takes."""

import time


def wait_for(ready, seconds=10) -> None:
    deadline = time.monotonic() + seconds
    while not ready():
        assert time.monotonic() < deadline, f"Nothing happened in {seconds} seconds"
        time.sleep(0.02)
