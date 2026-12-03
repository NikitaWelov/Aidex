"""Точка входа AIDEX."""
import os
import sys


def main() -> int:
    # у оконного exe нет консоли, а библиотеки пишут в stdout/stderr
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))
    if "--selftest" in sys.argv:
        from aidex.selftest import run
    else:
        from aidex.ui import run
    return run()


if __name__ == "__main__":
    sys.exit(main())
