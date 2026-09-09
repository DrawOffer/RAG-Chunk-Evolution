"""Download the pinned public weight file in verified HTTP ranges; never load unverified weights."""

import argparse
import concurrent.futures
import re
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

from dataset_pilot import read_json, write_json
from dense_retrieval import file_hash


def download(root, workers=4):
    manifest = read_json(root / "manifests/bge_m3_runtime_001.json")
    asset = manifest["assets"][0]
    destination = root / asset["path"]
    if destination.exists():
        if file_hash(destination) != asset["sha256"]:
            raise ValueError("Existing model file hash mismatch")
        return
    if urlparse(asset["url"]).hostname != "huggingface.co":
        raise ValueError("Only the pinned official source is allowed")
    cache = root / ".cache/model-ranges" / asset["sha256"]
    cache.mkdir(parents=True, exist_ok=True)
    part_size = 8 * 1024 * 1024
    ranges = [(start, min(asset["size"]-1, start+part_size-1)) for start in range(0, asset["size"], part_size)]

    def part(interval):
        start, end = interval
        target, meta = cache / f"{start}.bin", cache / f"{start}.json"
        if target.exists() and meta.exists():
            info = read_json(meta)
            if target.stat().st_size == end-start+1 and info["sha256"] == file_hash(target):
                return target
            raise ValueError("Cached range is corrupt")
        for attempt in range(5):
            with tempfile.TemporaryDirectory(dir=cache) as temp:
                body, headers = Path(temp) / "body", Path(temp) / "headers"
                result = subprocess.run(["curl", "-sS", "-L", "--connect-timeout", "15", "--max-time", "600",
                    "--speed-limit", "1024", "--speed-time", "40", "--range", f"{start}-{end}",
                    "-D", str(headers), "-o", str(body), "-w", "%{http_code}", asset["url"]],
                    capture_output=True, text=True)
                found = re.findall(r"(?im)^content-range:\s*bytes (\d+)-(\d+)/(\d+)\s*$", headers.read_text() if headers.exists() else "")
                expected = (str(start), str(end), str(asset["size"]))
                if (result.returncode == 0 and result.stdout == "206" and found and found[-1] == expected
                        and body.stat().st_size == end-start+1):
                    sha = file_hash(body)
                    body.replace(target)
                    write_json(meta, {"start": start, "end": end, "total": asset["size"], "sha256": sha})
                    return target
                with (cache / "attempts.jsonl").open("a") as f:
                    import json
                    f.write(json.dumps({"start": start, "attempt": attempt+1, "curl_exit": result.returncode,
                                        "http": result.stdout, "range": found[-1] if found else None})+"\n")
                time.sleep(min(30, 3 * 2**attempt))
        raise OSError(f"Model range download failed: {start}-{end}; attempts retained")

    start_time = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(part, interval) for interval in ranges]
        for i, future in enumerate(concurrent.futures.as_completed(futures), 1):
            future.result()
            if i % 8 == 0 or i == len(ranges):
                print(f"Verified model ranges {i}/{len(ranges)}; elapsed {time.monotonic()-start_time:.0f}s", flush=True)
    combined = cache / "assembled.bin"
    with combined.open("wb") as dest:
        for start, _ in ranges:
            with (cache / f"{start}.bin").open("rb") as source:
                for block in iter(lambda: source.read(8 * 1024 * 1024), b""):
                    dest.write(block)
    if combined.stat().st_size != asset["size"] or file_hash(combined) != asset["sha256"]:
        raise ValueError("Complete model SHA256 mismatch; file was not installed")
    destination.parent.mkdir(parents=True, exist_ok=True)
    combined.replace(destination)
    print("Pinned model downloaded and full SHA256 verified", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    args = parser.parse_args()
    download(Path(__file__).resolve().parents[1], args.workers)
