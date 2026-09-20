import pytest
from pathlib import Path
from uuid import uuid4

from adapters.process_lock import SingleInstanceLock


def test_single_instance_lock_blocks_second_owner_and_releases() -> None:
    path = Path(".tmp") / f"runner-{uuid4().hex}.lock"
    first = SingleInstanceLock(path)
    second = SingleInstanceLock(path)
    first.acquire()
    try:
        with pytest.raises(RuntimeError, match="another live runner"):
            second.acquire()
    finally:
        first.release()

    try:
        second.acquire()
        second.release()
    finally:
        path.unlink(missing_ok=True)
