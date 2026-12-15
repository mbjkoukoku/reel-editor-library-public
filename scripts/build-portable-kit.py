#!/usr/bin/env python3
"""Build the public, portable editing folder and a verified multipart download."""

from __future__ import annotations

import argparse
import base64
import zlib
import hashlib
import json
import re
import shutil
import stat
import urllib.parse
import zipfile
from pathlib import Path


ROOT_NAME = "動画編集セット"
FIXED_ZIP_TIME = (2026, 1, 1, 0, 0, 0)
PART_BYTES = 20 * 1024 * 1024
IGNORED_NAMES = {".DS_Store", "__pycache__", ".git", ".upstream-update.json", "request-prefix.txt"}


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def copy_tree(source: Path, destination: Path) -> None:
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if any(part in IGNORED_NAMES for part in relative.parts):
            continue
        if path.is_symlink():
            raise ValueError(f"Portable source cannot contain a symlink: {relative}")
        target = destination / relative
        if path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        elif path.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check_relative_links(kit: Path) -> int:
    checked = 0
    for document in kit.rglob("*.md"):
        for raw in re.findall(r"\[[^\]]*\]\(([^)]+)\)", document.read_text(encoding="utf-8")):
            target = raw.split(" ", 1)[0].strip("<>")
            if "://" in target or target.startswith(("#", "mailto:")):
                continue
            relative = urllib.parse.unquote(target.split("#", 1)[0])
            if relative:
                checked += 1
                if not (document.parent / relative).exists():
                    raise ValueError(f"Missing relocated reference: {document.relative_to(kit)} -> {relative}")
    return checked


def group(path):
    """Cluster binary assets separately from frequently updated instructions."""
    value = path.as_posix()
    if '/assets/' not in value or path.suffix.lower() in ('.md', '.txt', '.json', '.tsx', '.jsx', '.py', '.html'):
        return 3
    if '/assets/a13/' in value:
        return 4
    if '/a12' in value:
        return 2
    if '/a02-hooks/' in value:
        return 1
    return 0


def build(repository: Path, output: Path) -> dict:
    plugin = repository / "plugins/reel-editor"
    skill_source = plugin / "skills/reference-video-edit-library"
    version = json.loads((plugin / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))["version"]
    if not version or any(character not in "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.-+" for character in version):
        raise ValueError("Unsafe release version")
    output.mkdir(parents=True, exist_ok=True)
    kit = output / ROOT_NAME
    if kit.exists():
        shutil.rmtree(kit)
    kit.mkdir()
    skill = kit / ".agents/skills/reference-video-edit-library"
    copy_tree(skill_source, skill)
    copy_tree(plugin / "requests", kit / "requests")
    copy_tree(repository / "portable", kit)
    for directory in ("素材", "完成動画"):
        (kit / directory).mkdir()
    links_checked = check_relative_links(kit)
    write_json(kit / "配布版.json", {
        "formatVersion": 1,
        "libraryVersion": version,
        "skillEntry": ".agents/skills/reference-video-edit-library/SKILL.md",
        "guide": "はじめに.md",
        "libraryUrl": "https://seitai-reel-library.ryo60129109.chatgpt.site/",
        "localSkillReady": True,
        "accountCredentialsIncluded": False,
        "referenceMediaMode": "Use each pattern's registered URL and cache only the needed media locally",
        "automaticUpdates": True,
        "updateTrigger": "latest_library_request_submitted_in_codex",
    })
    entries = [path for path in sorted(kit.rglob("*")) if path.is_file()]
    file_index = [
        {"path": path.relative_to(kit).as_posix(), "sizeBytes": path.stat().st_size, "sha256": digest(path)}
        for path in entries
    ]
    write_json(kit / "配布ファイル一覧.json", {"libraryVersion": version, "files": file_index})

    archive = output / "reel-editing-kit.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as package:
        # Keep each group on separate part boundaries for small updates.
        files = [f for f in kit.rglob("*") if f.is_file()]
        # The A13 directory is implicit in its members. Adding it before the
        # older binary groups shifts their offsets and invalidates large parts.
        dirs = sorted(f for f in kit.rglob("*") if f.is_dir()
                      and not f.relative_to(kit).as_posix().endswith("/assets/a13"))
        for path in [kit, *dirs, *sorted(files, key=lambda f: (group(f.relative_to(kit)), f))]:
            relative = path.relative_to(output).as_posix()
            info = zipfile.ZipInfo(relative + ("/" if path.is_dir() else ""), FIXED_ZIP_TIME)
            info.create_system = 3
            info.external_attr = ((stat.S_IFDIR | 0o755) if path.is_dir() else (stat.S_IFREG | 0o644)) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            package.writestr(info, b"" if path.is_dir() else path.read_bytes(), compresslevel=9)
    with zipfile.ZipFile(archive) as package:
        failed = package.testzip()
        if failed:
            raise ValueError(f"ZIP CRC failed: {failed}")
        if len([name for name in package.namelist() if not name.endswith("/")]) != len(file_index) + 1:
            raise ValueError("Archive file count changed")
        for item in file_index:
            if hashlib.sha256(package.read(f"{ROOT_NAME}/{item['path']}")).hexdigest() != item["sha256"]:
                raise ValueError(f"Archive identity mismatch: {item['path']}")

    spans, boundaries, last = {}, [], None
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if info.is_dir():
                continue
            relative = info.filename.split("/", 1)[1]
            f = kit / relative
            current = group(Path(relative))
            if last is not None and last != current:
                boundaries.append(info.header_offset)
            last = current
            assert info.compress_type == zipfile.ZIP_DEFLATED and not info.extra
            spans[relative] = {
                "sha":digest(f), "size":info.file_size,
                "offset": info.header_offset + 30 + len(info.filename.encode("utf-8")),
                "length": info.compress_size,
            }
    boundaries.append(archive.stat().st_size)
    web = output / "web"
    parts_dir = web
    parts_dir.mkdir(parents=True, exist_ok=True)
    for old_part in web.iterdir():
        if re.fullmatch(r"reel-editing-kit-[0-9A-Za-z.+-]+\.part\d{2,}", old_part.name) and old_part.is_file() and not old_part.is_symlink():
            old_part.unlink()
    parts = []
    with archive.open("rb") as stream:
        index = 1
        while stream.tell() < boundaries[-1]:
            end = next(n for n in boundaries if n > stream.tell())
            block = stream.read(min(PART_BYTES, end - stream.tell()))
            name = f"reel-editing-kit-{version}.part{index:02d}"
            part = parts_dir / name
            part.write_bytes(block)
            parts.append({"path": name, "size": len(block), "sha256": hashlib.sha256(block).hexdigest()})
            index += 1
    metadata = {
        "formatVersion": 1,
        "version": version,
        "filename": f"動画編集セット-{version}.zip",
        "archiveRoot": ROOT_NAME,
        "size": archive.stat().st_size,
        "sha256": digest(archive),
        "partSizeBytes": PART_BYTES,
        "parts": parts,
        "fileCount": len(file_index) + 1,
        "uncompressedBytes": sum(item["sizeBytes"] for item in file_index) + (kit / "配布ファイル一覧.json").stat().st_size,
    }
    # Pin the file table, including trusted predecessor index hashes, in the updater.
    history = json.loads((repository / "scripts/released-indices.json").read_text(encoding="utf-8"))
    index_hash = spans["配布ファイル一覧.json"]["sha"]
    marker_hashes = json.loads((repository / "scripts/released-markers.json").read_text(encoding="utf-8"))
    if version in history and history[version] != index_hash:
        raise ValueError("Use a new version for different release data")
    catalog = {"version":version, "parts":parts, "files":spans,
               "history":{k:v for k,v in history.items() if k != version},
               "markerHashes":{k:v for k,v in marker_hashes.items() if k != version}}
    raw = json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    payload = base64.b64encode(zlib.compress(raw, 9)).decode("ascii")
    source = (repository / "scripts/portable_updater.py").read_text(encoding="utf-8")
    assert source.count("__PORTABLE_RELEASE_DATA__") == 1
    program = web / f"update-{version}.txt"
    program.write_bytes(source.replace("__PORTABLE_RELEASE_DATA__", payload).encode("utf-8"))
    metadata["updater"] = {"path":program.name, "sha256":digest(program), "indexSHA256":index_hash}
    write_json(web / "manifest.json", metadata)
    write_json(output / "next-released-indices.json", {**history,version:index_hash})
    write_json(output / "next-released-markers.json", {**marker_hashes,version:spans["配布版.json"]["sha"]})
    concatenated = hashlib.sha256()
    for part in parts:
        concatenated.update((web / part["path"]).read_bytes())
    if concatenated.hexdigest() != metadata["sha256"]:
        raise ValueError("Multipart reconstruction changed archive")
    result = {
        "version": version,
        "folder": str(kit),
        "archive": str(archive),
        "webAssets": str(web),
        "manifest": str(web / "manifest.json"),
        "archiveBytes": metadata["size"],
        "parts": len(parts),
        "maxPartBytes": max(part["size"] for part in parts),
        "fileCount": metadata["fileCount"],
        "zipCrcAndFileHashesVerified": True,
        "multipartReconstructionVerified": True,
        "relocatedRelativeMarkdownLinksVerified": links_checked,
    }
    write_json(output / "build-report.json", result)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    repository = Path(__file__).resolve().parents[1]
    print(json.dumps(build(repository, args.output_dir.resolve()), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
