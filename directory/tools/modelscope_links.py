#!/usr/bin/env python3
"""Check which recipe checkpoints ModelScope hosts with the SAME files as HF.

Reads every setup in directory/data/setups/*.json, collects the unique
HuggingFace repo ids from variation.checkpoint (only owner/name shapes;
anything else -- ollama tags, prose -- is skipped), and for each id:

  1. GET  https://modelscope.cn/api/v1/models/<owner>/<name>
      200 -> ModelScope hosts the repo; 404 -> it does not.
  2. If hosted, compare weight files (.safetensors / .gguf) by path and size:
        ModelScope: GET .../api/v1/models/<owner>/<name>/repo/files?Recursive=true
            entries live at Data.Files[] with Path / Size / Type ("blob").
        HuggingFace: GET https://huggingface.co/api/models/<owner>/<name>/tree/main?recursive=true
            entries are a top-level list with path / size / type ("file");
            pagination, if any, is announced by a Link rel="next" header.
     (Field names verified against live responses on 2026-12-08; re-check with
     --sample <owner>/<name>, which prints one raw payload of each kind.)

Statuses written to directory/data/modelscope.json:
  same-files       every HF weight file exists on ModelScope with the same size
  different-files  ModelScope hosts the repo but the weights do not match
  not-on-modelscope ModelScope returns 404 for the repo
  error            fetch/shape problem, or nothing to compare (0 HF weights)

A modelscope.cn URL is recorded ONLY for same-files -- never by guessing; this
is the gate for the "Download on ModelScope" link on recipe pages (law 1:
no claim without a checked source). Sleeps 0.3 s between requests; retries a
network error once. Stdlib only.

Usage:
    python3 directory/tools/modelscope_links.py            # full check + write
    python3 directory/tools/modelscope_links.py --sample Qwen/Qwen3.5-9B
"""
from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                     # directory/
SETUPS = os.path.join(ROOT, "data", "setups", "*.json")
OUT = os.path.join(ROOT, "data", "modelscope.json")
UA = {"User-Agent": "Mozilla/5.0 (localhost-directory modelscope-links-check)"}
SLEEP = 0.3
REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
WEIGHT_EXT = (".safetensors", ".gguf")


def fetch(url: str):
    """GET url -> (status, headers, body_bytes). Retry once on network error.

    HTTPError is a real answer (404 means "not there"), not a network error,
    so it passes through; only URLError/timeout/5xx gets the single retry.
    """
    last = None
    for attempt in range(2):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=45) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code >= 500 and attempt == 0:
                time.sleep(1.0)
                continue
            return exc.code, dict(exc.headers or {}), exc.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            time.sleep(1.0)
    raise RuntimeError(f"network error after retry: {last}")


def get(url: str):
    time.sleep(SLEEP)
    status, headers, body = fetch(url)
    try:
        parsed = json.loads(body.decode("utf-8", "replace")) if body else None
    except ValueError:
        parsed = None
    return status, headers, parsed


def hf_weight_sizes(repo: str):
    """HF tree, recursive, following Link rel=next pagination if present.

    Returns (dict path->size, ok). ok=False means the fetch failed or the
    repo is not readable on HF (then we must not claim anything).
    """
    url = f"https://huggingface.co/api/models/{repo}/tree/main?recursive=true"
    out, seen = {}, set()
    while url and url not in seen:
        seen.add(url)
        status, headers, body = get(url)
        if status != 200 or not isinstance(body, list):
            return out, False
        for e in body:
            if e.get("type") == "file" and str(e.get("path", "")).endswith(WEIGHT_EXT):
                out[e["path"]] = e.get("size")
        link = headers.get("Link") or ""
        m = re.search(r'<([^>]+)>;\s*rel="next"', link)
        url = m.group(1) if m else None
    return out, True


def ms_weight_sizes(owner: str, name: str):
    """ModelScope repo file list. Returns (dict path->size, ok)."""
    url = (f"https://modelscope.cn/api/v1/models/{owner}/{name}"
           f"/repo/files?Recursive=true")
    status, _, body = get(url)
    if status != 200 or not isinstance(body, dict):
        return {}, False
    files = (body.get("Data") or {}).get("Files")
    if files is None:
        return {}, False
    out = {}
    for f in files:
        path = f.get("Path") or f.get("Name") or ""
        if f.get("Type") == "blob" and path.endswith(WEIGHT_EXT):
            out[path] = f.get("Size")
    return out, True


def check_repo(repo: str):
    """-> dict with status/url/hf_weight_files/matched."""
    owner, name = repo.split("/", 1)
    rec = {"status": "error", "url": None, "hf_weight_files": 0, "matched": 0}
    try:
        status, _, _ = get(f"https://modelscope.cn/api/v1/models/{owner}/{name}")
        if status == 404:
            rec["status"] = "not-on-modelscope"
            return rec
        if status != 200:
            return rec
        ms_files, ms_ok = ms_weight_sizes(owner, name)
        hf_files, hf_ok = hf_weight_sizes(repo)
        rec["hf_weight_files"] = len(hf_files)
        if not (ms_ok and hf_ok):
            return rec
        if not hf_files:
            # nothing to compare -- a vacuous "same" would be a lie, so error.
            return rec
        rec["matched"] = sum(
            1 for p, sz in hf_files.items()
            if p in ms_files and ms_files[p] is not None and sz is not None
            and int(ms_files[p]) == int(sz))
        if rec["matched"] == len(hf_files):
            rec["status"] = "same-files"
            rec["url"] = f"https://modelscope.cn/models/{repo}"
        else:
            rec["status"] = "different-files"
        return rec
    except RuntimeError:
        rec["status"] = "error"
        return rec


def collect_repos():
    repos = set()
    bad = []
    for path in glob.glob(SETUPS):
        with open(path, encoding="utf-8") as fh:
            cp = (json.load(fh).get("variation") or {}).get("checkpoint")
        if isinstance(cp, str) and REPO_RE.fullmatch(cp):
            repos.add(cp)
        elif cp:
            bad.append(cp)
    return sorted(repos), sorted(set(bad))


def sample(repo: str):
    owner, name = repo.split("/", 1)
    for label, url in (
        ("MS info", f"https://modelscope.cn/api/v1/models/{owner}/{name}"),
        ("MS files", f"https://modelscope.cn/api/v1/models/{owner}/{name}/repo/files?Recursive=true"),
        ("HF tree", f"https://huggingface.co/api/models/{repo}/tree/main?recursive=true"),
    ):
        status, headers, body = get(url)
        text = json.dumps(body, ensure_ascii=False) if body is not None else ""
        print(f"--- {label} {url} -> HTTP {status}\n{text[:1200]}\n")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", metavar="OWNER/NAME",
                    help="print raw response shapes for one repo and exit")
    ap.add_argument("--out", default=OUT)
    args = ap.parse_args()

    if args.sample:
        sample(args.sample)
        return 0

    repos, skipped = collect_repos()
    print(f"{len(repos)} unique owner/name checkpoints "
          f"({len(skipped)} non-HF shapes skipped)", flush=True)
    repos_out, counts = {}, {}
    for i, repo in enumerate(repos, 1):
        rec = check_repo(repo)
        repos_out[repo] = rec
        counts[rec["status"]] = counts.get(rec["status"], 0) + 1
        print(f"[{i}/{len(repos)}] {repo}: {rec['status']} "
              f"(matched {rec['matched']}/{rec['hf_weight_files']})", flush=True)

    data = {"checked": datetime.date.today().isoformat(), "repos": repos_out}
    with open(args.out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1, sort_keys=True)
        fh.write("\n")
    print(f"\nwrote {args.out}")
    for status in ("same-files", "different-files", "not-on-modelscope", "error"):
        print(f"  {status}: {counts.get(status, 0)}")
    for status in ("same-files", "different-files", "error"):
        ex = [r for r in repos_out if repos_out[r]["status"] == status][:3]
        if ex:
            print(f"  examples[{status}]: " + ", ".join(ex))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
