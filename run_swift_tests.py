#!/usr/bin/env python3
"""Run Swift's 35 new save tests and the revised test_save, in source order."""

import argparse
import importlib
import os
from pathlib import Path
import sys
import time
import unittest

GROUPS = (
    ("test.unit.common.ring.test_builder", "TestRingBuilder", (
        "test_save",
        "test_save_partial_dump_does_nothing",
        "test_save_explicit_flush_failure",
        "test_save_fsync_failure",
        "test_save_rename_failure",
        "test_save_failed_first_save_resets_id",
        "test_save_cleanup_failure_keeps_original_error",
        "test_save_durability_order",
        "test_save_after_stale_temp_file",
        "test_save_relative_path",
        "test_save_repeatedly_leaves_no_temp_files",
        "test_save_to_new_path_leaves_original",
        "test_save_retry_after_failure",
        "test_save_readers_see_old_or_new_file",
        "test_save_with_concurrent_reader",
        "test_save_keeps_pickle_format",
        "test_save_does_not_change_file_mode",
        "test_first_save_mode_within_umask",
        "test_save_chmod_failure",
        "test_save_stat_failure",
    )),
    ("test.unit.common.ring.test_composite_builder", "TestCompositeRingBuilder", (
        "test_save_partial_dump_does_nothing",
        "test_save_explicit_flush_failure",
        "test_save_fsync_failure",
        "test_save_rename_failure",
        "test_save_chmod_failure",
        "test_save_stat_failure",
        "test_save_failed_first_save_creates_no_file",
        "test_save_cleanup_failure_keeps_original_error",
        "test_save_retry_after_failure",
        "test_save_durability_order",
        "test_save_readers_see_old_or_new_file",
        "test_save_after_stale_temp_file",
        "test_save_to_new_path_leaves_original",
        "test_save_repeatedly_leaves_no_temp_files",
        "test_save_does_not_change_file_mode",
        "test_first_save_mode_within_umask",
    )),
)


DETAILS = [
    ("test_save", "Saves and reloads the builder twice, checking that its state stays the same and no temporary files remain.",
     "Both loads return the same state. No temporary files remain."),
    ("test_save_partial_dump_does_nothing", "Interrupts the pickle write halfway and checks that the original builder stays intact during and after the failure.",
     "The original builder stays intact during and after the partial pickle write."),
    ("test_save_explicit_flush_failure", "Forces flush() to fail and checks that Swift reports the error, preserves the original builder and removes the temporary file.",
     "The flush error reaches the caller. The old builder remains and the temporary file is removed."),
    ("test_save_fsync_failure", "Forces fsync() to fail and checks that Swift discards the temporary file without replacing the saved builder.",
     "The sync error leaves the old builder intact and no temporary file behind."),
    ("test_save_rename_failure", "Forces the rename to fail and checks that the old builder remains readable and the temporary file is removed.",
     "The rename fails without changing the builder or leaving a temporary file."),
    ("test_save_failed_first_save_resets_id", "Fails the first save and checks that Swift resets the new builder ID and leaves the directory empty.",
     "The builder ID resets to None and the directory stays empty."),
    ("test_save_cleanup_failure_keeps_original_error", "Makes both fsync() and temporary file cleanup fail and checks that the caller receives the original fsync() error.",
     "The original fsync error reaches the caller even when cleanup fails."),
    ("test_save_durability_order", "Checks that Swift serializes, flushes, syncs and closes the file before renaming it, then syncs the directory and preserves partition mappings.",
     "Serialization, flush, file sync, close, rename and directory sync occur in order. Partition mappings match."),
    ("test_save_after_stale_temp_file", "Leaves a stale temporary file in place and checks that a later save succeeds without altering it.",
     "The new save succeeds and the stale file stays unchanged."),
    ("test_save_relative_path", "Saves using only a filename and checks that the expected version loads from the current directory with no temporary files left.",
     "The builder loads from the current directory with the expected version."),
    ("test_save_repeatedly_leaves_no_temp_files", "Saves the builder ten times and checks that temporary files do not accumulate.",
     "Ten saves leave no temporary files."),
    ("test_save_to_new_path_leaves_original", "Saves an updated builder to a different path and checks that the original file stays unchanged.",
     "The new path contains the update and the original stays unchanged."),
    ("test_save_retry_after_failure", "Retries a failed save and checks that the new version replaces the old one successfully.",
     "The retry installs the updated builder."),
    ("test_save_readers_see_old_or_new_file", "Loads the builder immediately before and after the rename and checks that each read returns the corresponding complete version.",
     "Readers load the old version before rename and the new version afterward."),
    ("test_save_with_concurrent_reader", "Runs a reader thread during 20 saves and checks that each loaded state is complete and the reader observes an update.",
     "The reader sees complete states during 20 saves and observes an update."),
    ("test_save_keeps_pickle_format", "Checks that the file contains exactly one protocol 2 pickle matching the builder dictionary, with no trailing bytes.",
     "The file contains one protocol 2 pickle matching the builder and no extra bytes."),
    ("test_save_does_not_change_file_mode", "Saves three updates at each of five permission modes and checks that the mode and builder ID stay unchanged as the version advances.",
     "Five modes survive three updates each. The ID stays fixed as versions advance."),
    ("test_first_save_mode_within_umask", "Checks that a new builder grants no permissions beyond those allowed by umasks 0022, 0077 and 0277.",
     "New permissions respect umasks 0022, 0077 and 0277."),
    ("test_save_chmod_failure", "Simulates a failure to apply permissions with chmod() and checks that the original builder survives and the temporary file is removed.",
     "The chmod error leaves the original intact and no temporary file behind."),
    ("test_save_stat_failure", "Simulates a failure to read permissions with stat() and checks that Swift reports the error without replacing the original builder.",
     "The stat error reaches the caller and the original stays unchanged."),
    ("test_save_partial_dump_does_nothing", "Interrupts the JSON write halfway and checks that the original bytes, metadata and partition mappings remain intact.",
     "The original JSON bytes, metadata and partition mappings survive the partial write."),
    ("test_save_explicit_flush_failure", "Forces flush() to fail and checks that the original composite file remains usable and Swift removes the temporary file.",
     "The flush failure preserves the composite and removes the temporary file."),
    ("test_save_fsync_failure", "Forces fsync() to fail and checks that Swift preserves the saved metadata and partition mappings.",
     "The sync failure preserves metadata and partition mappings."),
    ("test_save_rename_failure", "Forces the rename to fail and checks that the previous composite file remains intact and the temporary file is removed.",
     "The failed rename leaves the old composite intact and removes the temporary file."),
    ("test_save_chmod_failure", "Makes chmod() fail and checks that Swift stops the save before replacing the original composite file.",
     "The chmod failure prevents replacement of the composite file."),
    ("test_save_stat_failure", "Makes stat() fail and checks that Swift reports the error and preserves the existing composite metadata.",
     "The stat error reaches the caller and the saved metadata stays unchanged."),
    ("test_save_failed_first_save_creates_no_file", "Interrupts the first JSON save and checks that neither a destination file nor a temporary file remains.",
     "Neither the destination nor a temporary file remains after the failed first save."),
    ("test_save_cleanup_failure_keeps_original_error", "Makes fsync() and cleanup both fail and checks that Swift reports the sync error and leaves only the failed attempt’s temporary file alongside the original files.",
     "The caller receives the fsync error. Only the failed attempt’s temporary file is added."),
    ("test_save_retry_after_failure", "Retries a failed replacement and checks that Swift installs the updated composite metadata.",
     "The retry installs the updated composite metadata."),
    ("test_save_durability_order", "Checks the order of serialization, flush, file sync, close, rename and directory sync, then verifies the JSON and partition mappings.",
     "File sync precedes rename and directory sync follows it. JSON and partition mappings match."),
    ("test_save_readers_see_old_or_new_file", "Reads the composite file on both sides of the rename and checks that the old version appears before it and the new version afterward.",
     "The old version loads before rename and the new version loads afterward."),
    ("test_save_after_stale_temp_file", "Checks that a stale temporary file remains untouched when Swift saves and reloads updated composite metadata.",
     "The update loads successfully and the stale file stays unchanged."),
    ("test_save_to_new_path_leaves_original", "Saves a copy in another directory and verifies the new metadata while checking that the original file and mappings stay unchanged.",
     "The copy contains the update. The original file and mappings stay unchanged."),
    ("test_save_repeatedly_leaves_no_temp_files", "Saves the composite builder ten times and checks that no temporary files accumulate.",
     "Ten composite saves leave no temporary files."),
    ("test_save_does_not_change_file_mode", "Checks that three successive updates preserve each of five exact permission modes while the saved version advances.",
     "Five permission modes survive three updates each as the saved version advances."),
    ("test_first_save_mode_within_umask", "Checks that a new composite file grants no more permissions than an ordinary file created under umask 0022.",
     "The new file grants no more access than a regular file under umask 0022."),
]

def report(path, results):
    lines = ["# Swift unit tests", ""]
    i = 0
    for _, cls, names in GROUPS:
        lines.extend([f"## {cls}", "", "| # | Test | Expected output | Actual output | Result |",
                      "|---:|---|---|---|---|"])
        for name in names:
            key, description, expected = DETAILS[i]
            assert key == name
            status, actual = results.get(i, ("NOT RUN", "Pending"))
            actual = actual.replace("|", "&#124;").replace("\n", " ")
            lines.append(f"| {i+1} | `{name}()`<br>{description} | {expected} | {actual} | **{status}** |")
            i += 1
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--swift-src", type=Path, help="Path to EC528_swift")
    parser.add_argument("--delay", type=float, default=2.5,
                        help="Seconds between tests (default: 2.5, use 0 to disable)")
    args = parser.parse_args()
    if not 0 <= args.delay < float("inf"):
        parser.error("--delay must be finite and nonnegative")
    roots = [args.swift_src] if args.swift_src else [Path.cwd(), Path(__file__).resolve().parent]
    root = next((p.resolve() for p in roots
                 if (p / "test/unit/common/ring/test_builder.py").is_file()), None)
    if root is None:
        parser.error("Run from EC528_swift or specify --swift-src /path/to/EC528_swift")
    os.chdir(root)
    sys.path.insert(0, str(root))

    tests = []
    for module, cls, names in GROUPS:
        case = getattr(importlib.import_module(module), cls)
        for name in names:
            if not hasattr(case, name):
                parser.error(f"{cls}.{name} is missing. Check your Swift branch.")
            tests.append(case(name))

    results = {}
    path = root / "Swift_Unit_Tests.md"
    report(path, results)
    passed = failed = skipped = 0
    for i, test in enumerate(tests):
        label = f"{type(test).__name__}.{test._testMethodName}"
        print(f"[{i+1:02d}/{len(tests)}] {label} is running", flush=True)
        print(f"Expected output: {DETAILS[i][2]}", flush=True)
        result = unittest.TestResult()
        unittest.TestSuite([test]).run(result)
        problems = result.errors + result.failures
        if problems:
            failed += 1
            status = "ERROR" if result.errors else "FAIL"
            actual = problems[0][1].strip().splitlines()[-1]
        elif result.skipped or result.expectedFailures:
            skipped += 1
            status = "SKIPPED" if result.skipped else "EXPECTED FAILURE"
            actual = result.skipped[0][1] if result.skipped else result.expectedFailures[0][1].strip().splitlines()[-1]
        elif not result.wasSuccessful() or result.testsRun != 1:
            failed += 1
            status = "FAIL"
            actual = "Unexpected success" if result.unexpectedSuccesses else "Test did not run"
        else:
            passed += 1
            status = "PASS"
            actual = "All assertions passed."
        results[i] = status, actual
        print(f"Actual output:   {actual}", flush=True)
        print(f"Result:          [ {status} ]", flush=True)
        for _, trace in problems:
            print(trace, flush=True)
        print(flush=True)
        report(path, results)
        if i + 1 < len(tests) and args.delay:
            time.sleep(args.delay)

    print(f"Total: {len(tests)} | Passed: {passed} | Failed/errors: {failed} | Skipped: {skipped}")
    print(f"Report: {path}")
    return int(failed > 0)


if __name__ == "__main__":
    sys.exit(main())


