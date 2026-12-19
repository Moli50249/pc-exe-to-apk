#!/usr/bin/env python3
"""Scan a Windows PC game directory and report whether it looks Electron/CEF based."""

import argparse
import json
import os
from pathlib import Path

NATIVE_MARKERS = {
    "unityplayer.dll", "unityplayer64.dll", "ue4editor.exe", "unrealengine",
    "pygame", "godot", "libgodot", "mfreadwrite.dll", "d3d11.dll",
}
WEB_INDEX_NAMES = {"index.html", "index.htm"}
MAX_DEPTH = 5


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return None


def scan(root):
    root = Path(root).resolve()
    report = {
        "root": str(root),
        "package_json": [],
        "app_asar": [],
        "payload_dirs": [],
        "chess001_files": [],
        "icons": [],
        "web_indexes": [],
        "native_markers": [],
        "is_electron_like": False,
        "notes": [],
    }

    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        depth = len(current.relative_to(root).parts)
        if depth >= MAX_DEPTH:
            dirnames[:] = []
            continue

        for name in filenames:
            lower = name.lower()
            path = current / name

            if name == "package.json":
                data = read_json(path)
                deps = {}
                if isinstance(data, dict):
                    deps = data.get("dependencies") or {}
                    dev = data.get("devDependencies") or {}
                    deps = {**deps, **dev}
                report["package_json"].append({
                    "path": str(path),
                    "has_main": bool(isinstance(data, dict) and data.get("main")),
                    "electron_dependency": any("electron" in k.lower() for k in deps),
                })

            if name == "app.asar":
                report["app_asar"].append(str(path))

            if lower in WEB_INDEX_NAMES:
                report["web_indexes"].append(str(path))

            if name.lower().endswith(".ico"):
                report["icons"].append(str(path))

            if lower in NATIVE_MARKERS or any(m in lower for m in ("unityplayer", "unrealengine", "godot")):
                report["native_markers"].append(str(path))

            if lower in ("index", "manifest") or lower.endswith(".blob"):
                try:
                    with open(path, "rb") as fh:
                        head = fh.read(8)
                    if head == b"CHESS001":
                        report["chess001_files"].append(str(path))
                except OSError:
                    pass

        if current.name.lower() == "payload" or "payload" in [p.lower() for p in current.parts[-2:]]:
            report["payload_dirs"].append(str(current))

    electron_pkg = any(p["electron_dependency"] or p["has_main"] for p in report["package_json"])
    report["is_electron_like"] = bool(
        electron_pkg or report["app_asar"] or report["chess001_files"] or report["payload_dirs"]
    )

    if report["is_electron_like"]:
        report["notes"].append("Electron/CEF web-shell likely: WebView conversion is feasible.")
    if report["native_markers"] and not report["is_electron_like"]:
        report["notes"].append("Native engine markers found: use a Wine-based emulator instead of WebView.")
    if not report["is_electron_like"] and not report["native_markers"]:
        report["notes"].append("No web-shell evidence found; inspect manually before deciding.")

    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", help="PC game directory to scan")
    args = parser.parse_args()
    print(json.dumps(scan(args.root), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
