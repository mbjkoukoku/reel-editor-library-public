#!/usr/bin/env python3
"""Build the public, portable editing folder and a verified multipart download."""

from __future__ import annotations

import argparse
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
        "automaticUpdates": False,
    })
    entries = [path for path in sorted(kit.rglob("*")) if path.is_file()]
    file_index = [
        {"path": path.relative_to(kit).as_posix(), "sizeBytes": path.stat().st_size, "sha256": digest(path)}
        for path in entries
    ]
    write_json(kit / "配布ファイル一覧.json", {"libraryVersion": version, "files": file_index})

    archive = output / "reel-editing-kit.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as package:
        for path in [kit, *sorted(kit.rglob("*"))]:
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

    web = output / "web"
    parts_dir = web
    parts_dir.mkdir(parents=True, exist_ok=True)
    for old_part in web.iterdir():
        if re.fullmatch(r"reel-editing-kit-[0-9A-Za-z.+-]+\.part\d{2,}", old_part.name) and old_part.is_file() and not old_part.is_symlink():
            old_part.unlink()
    parts = []
    with archive.open("rb") as stream:
        index = 1
        while block := stream.read(PART_BYTES):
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
    write_json(web / "manifest.json", metadata)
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
