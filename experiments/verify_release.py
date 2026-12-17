"""Verify the frozen release trees in the submission using only the Python standard library."""

import argparse
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs/results"


def require(condition, name):
    if not condition:
        raise ValueError(f"Evidence mismatch in {name}")


def read(path):
    return json.loads(path.read_bytes())


def git_object(kind, body):
    """Match Git's SHA-1 object format. Individual files also have independent SHA-256 records."""
    header = f"{kind} {len(body)}\0".encode()
    return hashlib.sha1(header + body, usedforsecurity=False).digest()


def release_tree(directory):
    """All original trees contain plain directories and regular mode 100644 files."""
    entries = []
    for path in directory.iterdir():
        require(not path.is_symlink(), path.name)
        name = path.name.encode("utf-8")
        if path.is_dir():
            sort_key, mode, oid = name + b"/", b"40000", release_tree(path)
        else:
            require(path.is_file(), path.name)
            sort_key, mode, oid = name, b"100644", git_object("blob", path.read_bytes())
        entries.append((sort_key, mode + b" " + name + b"\0" + oid))
    return git_object("tree", b"".join(data for _, data in sorted(entries)))


def check_ledgers():
    index = read(RESULTS / "release-index.json")
    verdicts = read(ROOT / "docs/evidence/paired-midtest-human-verdicts.json")["tasks"]
    returns = read(RESULTS / "mid-returns.json")
    summary = read(RESULTS / "mid-paired.json")
    require(returns["suite_fingerprint"] == summary["suite_fingerprint"], "mid-test suite")
    require(len(index["mid"]) == len(verdicts) == summary["rates"]["denominator"], "scope")
    branches = []
    for release, task, trace, row in zip(
        index["mid"], verdicts, returns["tasks"], summary["tasks"], strict=True
    ):
        label = release["folder"]
        body = release["commit_body"].encode()
        require(git_object("commit", body).hex() == release["commit"], label)
        require(body.startswith(f"tree {release['tree']}\n".encode()), label)
        require(release["commit"] == trace["frozen_release"] == task["frozen_commit"], label)
        require(release["scenario"] == trace["scenario"] == task["scenario_id"], label)
        require(release["task"] == trace["task_id"] == task["task_id"], label)
        require(trace["position"] == row["position"], label)
        require(trace["verdict"] == row["verdict"] == task["acceptance"]["verdict"], label)
        require(trace["requests"] == row["requests_used"], label)
        require(trace["wall_seconds"] == row["wall_seconds"], label)
        require(trace["wait_seconds"] == row["human_wait_seconds"], label)
        branches.extend(trace["returns"])
    totals = summary["subtask_returns"]
    require(len(branches) == totals["returned"], "return count")
    for kind, field in (("tool", "explicit"), ("text", "text")):
        require(sum(b["via"] == kind for b in branches) == totals[field], field)
    require(
        sum(b["verdict"] == "accepted" for b in branches)
        == summary["subtask_acceptance_rate"]["accepted"],
        "subtask reviews",
    )
    reference = read(RESULTS / "hall-04.json")["original_sha256"]
    source = read(RESULTS / "hall-hkgai-rules.json")["task"]["source_fingerprint"]
    for row in index["classroom"]:
        record = read(RESULTS / row["record"])
        require(
            record.get("source_hashes", record.get("original_sha256")) == reference, row["folder"]
        )
        if row["section"]:
            part = record[row["section"]]
            saved = part["outputs"].values()
            delivered = part["delivered"]
        else:
            saved = record["artifacts"]
            delivered = record["task"]["delivered"]
            require(record["task"]["source_fingerprint"] == source, row["folder"])
            require(
                record["http_200_matching_model"] == record["aggregate"]["requests_used"],
                row["folder"],
            )
            require(row["files"] == {f["name"]: f["sha256"] for f in saved}, row["folder"])
        require(sorted(row["files"].values()) == sorted(f["sha256"] for f in saved), row["folder"])
        require(bool(delivered) == (row["outcome"] == "delivered"), row["folder"])
    regression = read(ROOT / "experiments/booking_regression/digests.json")
    original = next(r for r in index["mid"] if r["folder"] == index["maintenance"]["source"])
    require(original["files"] == regression["before"], "booking release")
    require(index["maintenance"]["files"] == regression["after"], "booking correction")
    return index


def check_article_files(root, row):
    """Recompute lengths and disclosure markers without treating them as verdicts."""
    record = read(RESULTS / row["record"])
    if row["section"]:
        entries = record[row["section"]]["outputs"].values()
    else:
        entries = record["artifacts"]
    by_hash = {entry["sha256"]: entry for entry in entries}
    for name, digest in row["files"].items():
        path = root / row["folder"] / name
        data = path.read_bytes()
        text = data.decode("utf-8")
        fields = text.split()
        saved = by_hash[digest]
        require(len(data) == saved["bytes"], name)
        require(len(fields) == saved["whitespace_fields"], name)
        words = sum(bool(re.search("[A-Za-z0-9]", field)) for field in fields)
        require(words == saved["fields_with_letters_or_digits"], name)
        require(bool(re.search(r"\bmock\b", text, re.IGNORECASE)) == saved["mock_label"], name)


def verify_artifacts(root, index):
    """Hash files as inert bytes. No submitted code is imported or run."""
    require(root.is_dir() and not root.is_symlink(), root.name)
    paths = {}
    for record in [*index["mid"], *index["classroom"], index["maintenance"]]:
        for name, expected in record["files"].items():
            key = record["folder"] + "/" + name
            require(key not in paths, key)
            paths[key] = expected
    found = set()
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        require(not path.is_symlink(), name)
        if path.is_dir():
            continue
        require(name in paths and path.is_file(), name)
        require(hashlib.sha256(path.read_bytes()).hexdigest() == paths[name], name)
        found.add(name)
    require(found == set(paths), sorted(set(paths) - found))
    for record in index["mid"]:
        folder = record["folder"]
        require(release_tree(root / folder).hex() == record["tree"], folder)
    for record in index["classroom"]:
        check_article_files(root, record)
    return len(found)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, help="Path to the extracted artifacts directory")
    args = parser.parse_args()
    records = check_ledgers()
    print("Matched six release commits, task and subtask counts, and the classroom file records.")
    if args.artifacts:
        n = verify_artifacts(args.artifacts, records)
        print(f"Verified {n} file hashes and reconstructed all six release trees.")
        print("Recounted fields and checked disclosure markers for all final-test files.")
    else:
        print("Metadata only. Supply --artifacts to verify the files in the submission.")
