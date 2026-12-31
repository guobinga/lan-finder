"""CI test runner: GUI layout tests need a real display/DPI, so the
headless GitHub runner skips them; they are run locally instead."""
import sys
import unittest

GUI_MARKERS = ("row_buttons", "scroll_buttons", "multiple_sizes",
               "controls_visible", "display")


def flatten(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from flatten(item)
        else:
            yield item


def main():
    discovered = unittest.TestLoader().discover("tests")
    tests = [t for t in flatten(discovered)
             if not any(m in t.id() for m in GUI_MARKERS)]
    skipped = sum(1 for t in flatten(discovered)) - len(tests)
    print(f"Running {len(tests)} non-GUI tests, skipping {skipped} GUI tests")
    result = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(tests))
    sys.exit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    main()
