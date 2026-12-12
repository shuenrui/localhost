#!/usr/bin/env python3
"""wl313 / plan-20261212-05: state the Qwen4 PLE lookup table (file, size, system-RAM
home) on our five Qwen4-35B Spark setup rows.

Every figure is sourced either to Radar 2026-12-12 story 3 (HF card links) or to our
own artifacts read TODAY:
- header read of snapshot a13293c9 shards (spark-side python, 12 Dec ~13:1x):
  qwen4exp.ple.* config keys live in shard 00001 (0.01 GB); the blk.N.ple_* tensors
  (ple_conv1d/ple_key/ple_value/ple_norm_*) live in shard 00003 = 4.90 GB; the
  backbone is shard 00002 = 27.99 GB (sizes from the HF tree API, fetched 13:0x).
- our result rows' own MemAvailable lines (requirements.notes).
The 4 Dec rows ran the earlier SINGLE-FILE snapshot 139730 (purged from the box, so
no header read is claimed for it).
Idempotent: skips a row that already carries the note.
"""
import json, os, glob

ROOT = os.path.expanduser("~/.hermes/state/sr491/repo/directory/data/setups")
CORE = ("Qwen4's hidden RAM cost (note added 2026-12-12 from Radar story 3): Qwen4-35B-A3B is "
        "the 35B backbone PLUS a 20B n-gram (PLE) lookup table PLUS a 2B MTP head (official card "
        "https://huggingface.co/Qwen/Qwen4-35B-A3B; Ollama counts 56.8B). The table is a CPU-side "
        "lookup: it never uses VRAM but must live in system RAM or on disk. Card sizes by precision: "
        "40.96 GB BF16 / 21.76 GB Q8_0 / 20.48 GB FP8 / 11.52 GB IQ4_NL (Unsloth's table file).")
A13 = ("Our header read of the snapshot this row runs (a13293c9, done 2026-12-12): the config keys "
       "qwen4exp.ple.* sit in shard 00001 (0.01 GB), the table tensors blk.N.ple_* (ple_conv1d/"
       "ple_key/ple_value/ple_norm_*) sit in shard 00003 = 4.90 GB, backbone in 00002 = 27.99 GB "
       "(HF tree-API sizes). So in this repo the table ships as the THIRD file, not 'file 2' as the "
       "Unsloth-style split does. The table was therefore resident in system RAM for this run "
       "(llama.cpp maps every tensor at load). On a discrete-GPU box that 4.90 GB shard is a "
       "SYSTEM-RAM requirement, never a VRAM one.")
OLD = ("This row ran the earlier ggml-org snapshot 139730 as ONE 36.01 GB file "
       "(since purged from the box, so we claim no header read of it); at the LATER snapshot the same "
       "Q4_K_M quant provably carries the blk.N.ple_* table tensors in a separate 4.90 GB shard "
       "(our 12 Dec header read), and a 36.01 GB single file is consistent with the table inside it. "
       "Serving left MemAvailable at {mem} GiB at -c 32768 - the whole file incl. whatever table it "
       "carries was resident, as llama.cpp maps every tensor at load.")

EDITS = {
    "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-2026-12.json":
        CORE + " " + A13 + " (No-draft row: the 2B MTP head is NOT loaded here; measured serving "
        "footprint ~33.0 GiB = MemAvailable 117.1 -> 84.1 GiB.)",
    "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-pihermes.json":
        CORE + " " + A13 + " (MTP row: ALSO loads the 2B draft head file -md ..., disk total "
        "35.4 GB, serving MemAvailable 78 GiB.)",
    "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp-q8head.json":
        CORE + " " + A13 + " (MTP row: ALSO loads the 2B draft head file -md ... (q8 head variant), "
        "disk total 35.4 GB, serving MemAvailable 78 GiB.)",
    "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark.json":
        CORE + " " + OLD.format(mem="82"),
    "qwen4-35b-a3b-q4-k-m-llama-cpp-ggml-org-spark-mtp.json":
        CORE + " " + OLD.format(mem="81") + " This row also loads the 2B MTP draft head (-md file).",
}

for fn, note in EDITS.items():
    p = os.path.join(ROOT, fn)
    d = json.load(open(p))
    if any(c.startswith("Qwen4's hidden RAM cost") for c in d.get("caveats", [])):
        print("SKIP (already noted):", fn)
        continue
    d["caveats"].append(note)
    tmp = p + ".wl313"
    json.dump(d, open(tmp, "w"), indent=2, ensure_ascii=False)
    open(tmp, "a").write("\n")
    os.replace(tmp, p)
    print("NOTED:", fn, "| caveats now", len(d["caveats"]))
