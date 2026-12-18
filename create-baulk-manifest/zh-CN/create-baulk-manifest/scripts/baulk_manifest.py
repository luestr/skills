#!/usr/bin/env python3
"""Create-support utilities for Baulk native bucket manifests.

The rules implemented here follow the baulk master sources used to build this
skill: tools/baulk/metadata.cc, tools/baulk/pkg.cc, tools/baulk/launcher.cc,
lib/misc/hash.cc, tools/baulk/extractor.cc and include/baulk/venv.hpp.

Commands:
  hash      Calculate a hash in a format accepted by baulk.
  inspect   Inspect an archive and list candidate links/launchers.
  validate  Validate one manifest, a bucket directory, or a manifest + archive.

Only Python's standard library is required. BLAKE3 uses `baulk b3sum` (or the
`b3sum` binary when present); SHA256 prefers `baulk sha256sum` and falls back
to hashlib. Non-ZIP/TAR archive inspection uses `baulk extract` into a
temporary directory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

# ---------------------------------------------------------------------------
# Baulk master schema constants
# ---------------------------------------------------------------------------

ALLOWED_TOP_LEVEL = {
    "description",
    "version",
    "homepage",
    "license",
    "notes",
    "architecture",
    "extension",
    "links",
    "launchers",
    "force_delete",
    "suggest",
    "venv",
}
REQUIRED_TOP_LEVEL = ("description", "version", "architecture")
ALLOWED_ARCHES = ("64bit", "32bit", "arm64")
ALLOWED_ARCH_FIELDS = {"url", "hash"}
ALLOWED_EXTENSIONS = {"auto", "exe", "msi", "zip", "7z", "tar"}
ALLOWED_VENV_FIELDS = {
    "category",
    "path",
    "include",
    "lib",
    "mkdir",
    "env",
    "dependencies",
}

# algorithm key -> (canonical baulk prefix, full hex digest length)
HASH_ALGORITHMS: dict[str, tuple[str, int]] = {
    "blake3": ("BLAKE3", 64),
    "sha224": ("SHA224", 56),
    "sha256": ("SHA256", 64),
    "sha384": ("SHA384", 96),
    "sha512": ("SHA512", 128),
    "sha3-224": ("SHA3-224", 56),
    "sha3-256": ("SHA3-256", 64),
    "sha3-384": ("SHA3-384", 96),
    "sha3-512": ("SHA3-512", 128),
}
HASH_ALIASES = {
    "sha3": "sha3-256",
}
HASHLIB_NAMES = {
    "sha224": "sha224",
    "sha256": "sha256",
    "sha384": "sha384",
    "sha512": "sha512",
    "sha3-224": "sha3_224",
    "sha3-256": "sha3_256",
    "sha3-384": "sha3_384",
    "sha3-512": "sha3_512",
}

LEGACY_FIELD_HINTS = {
    "url": "native manifests are read from 'architecture.<arch>.url'; top-level 'url' is ignored by master",
    "url64": "use 'architecture.64bit.url' and 'architecture.64bit.hash'",
    "url.hash": "use 'architecture.<arch>.hash'",
    "url64.hash": "use 'architecture.64bit.hash'",
    "uhash": "master reads only 'hash'; 'uhash' is ignored",
    "suggest": None,
}

ENV_PLACEHOLDER_RE = re.compile(r"\$\{[A-Za-z_][A-Za-z0-9_]*\}|%[A-Za-z_][A-Za-z0-9_]*%")
PKGROOT_PLACEHOLDER_RE = re.compile(
    r"\$\{(?:BAULK_PKGROOT|BAULK_PACKAGE_FOLDER)\}|%(?:BAULK_PKGROOT|BAULK_PACKAGE_FOLDER)%",
    re.IGNORECASE,
)
ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
PACKAGE_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------


class ValidationReport:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.oks: list[str] = []

    def error(self, message: str) -> None:
        self.errors.append(message)

    def warn(self, message: str) -> None:
        self.warnings.append(message)

    def ok(self, message: str) -> None:
        self.oks.append(message)


def canonical_algorithm(name: str) -> str:
    key = name.strip().lower()
    if key.endswith(":"):
        key = key[:-1]
    key = HASH_ALIASES.get(key, key)
    if key not in HASH_ALGORITHMS:
        supported = ", ".join(HASH_ALGORITHMS)
        raise ValueError(f"unsupported hash algorithm '{name}' (supported: {supported})")
    return key


def parse_hash_value(value: str) -> tuple[str, str]:
    """Return (algorithm key, digest) using baulk's prefix rules."""
    if ":" in value:
        prefix, digest = value.split(":", 1)
        algo = canonical_algorithm(prefix)
    else:
        algo = "sha256"
        digest = value
    _, expected_len = HASH_ALGORITHMS[algo]
    if not digest or not re.fullmatch(r"[0-9a-fA-F]+", digest):
        raise ValueError("digest must be non-empty hexadecimal")
    if len(digest) != expected_len:
        raise ValueError(
            f"{algo} digest must contain {expected_len} hex characters (got {len(digest)}); "
            "baulk accepts suffixes, but production manifests should use the full digest"
        )
    return algo, digest.lower()


def find_baulk() -> str | None:
    override = os.environ.get("BAULK_BIN")
    if override:
        return override if Path(override).is_file() else shutil.which(override)
    return shutil.which("baulk")


def _baulk_hash(path: Path, tool: str) -> str | None:
    baulk = find_baulk()
    if not baulk:
        return None
    try:
        proc = subprocess.run(
            [baulk, tool, str(path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    for token in proc.stdout.split():
        if re.fullmatch(r"[0-9a-fA-F]{64}", token):
            return token.lower()
    return None


def compute_hash(path: Path, algorithm: str) -> str:
    """Compute a digest (bare lowercase hex) compatible with baulk's hashing."""
    algo = canonical_algorithm(algorithm)
    if algo == "blake3":
        digest = _baulk_hash(path, "b3sum")
        if digest:
            return digest
        b3sum = shutil.which("b3sum")
        if b3sum:
            proc = subprocess.run(
                [b3sum, str(path)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=600,
            )
            if proc.returncode == 0:
                token = proc.stdout.split()[0] if proc.stdout.split() else ""
                if re.fullmatch(r"[0-9a-fA-F]{64}", token):
                    return token.lower()
        raise RuntimeError(
            "BLAKE3 requires 'baulk b3sum' (or a b3sum binary); add baulk to PATH or set BAULK_BIN"
        )
    if algo == "sha256":
        digest = _baulk_hash(path, "sha256sum")
        if digest:
            return digest
    hasher = hashlib.new(HASHLIB_NAMES[algo])
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------


def _as_string_list(value: Any, field: str, report: ValidationReport) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return value
    report.error(f"'{field}' must be a string or an array of strings")
    return []


def _validate_env_path(
    value: str,
    field: str,
    report: ValidationReport,
    *,
    require_baulk_var: bool = False,
) -> None:
    if not value.strip():
        report.error(f"{field} contains an empty path")
        return
    norm = value.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm) or norm.startswith("//"):
        report.error(f"{field} path '{value}' must not be an absolute Windows path")
        return
    if any(part == ".." for part in norm.split("/")):
        report.error(f"{field} path '{value}' must not contain '..'")
        return
    if any(ch in value for ch in "\x00\r\n"):
        report.error(f"{field} path '{value}' contains control characters")
        return
    if not ENV_PLACEHOLDER_RE.search(value):
        report.error(
            f"{field} path '{value}' must use an environment placeholder such as "
            "${BAULK_PKGROOT} or ${BAULK_VFS}"
        )
        return
    if require_baulk_var and not re.search(
        r"\$\{BAULK_|%BAULK_", value, re.IGNORECASE
    ):
        report.warn(f"{field} path '{value}' does not reference a BAULK_* variable")


def _validate_relative_payload_path(
    value: str, field: str, report: ValidationReport
) -> None:
    if not value.strip():
        report.error(f"{field} contains an empty path")
        return
    norm = value.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:", norm) or norm.startswith("//"):
        report.error(f"{field} path '{value}' must be relative to the package root")
        return
    parts = norm.split("/")
    if any(part in ("", ".", "..") for part in parts):
        report.error(f"{field} path '{value}' must not contain empty, '.' or '..' segments")
        return
    if any(ch in value for ch in "\x00\r\n"):
        report.error(f"{field} path '{value}' contains control characters")


def _validate_links(
    obj: dict[str, Any], field: str, report: ValidationReport, seen_aliases: dict[str, str]
) -> None:
    if field not in obj:
        return
    raw = obj[field]
    if isinstance(raw, str):
        report.warn(f"'{field}' is a single string; use a JSON array for consistency")
    items = _as_string_list(raw, field, report)
    for index, item in enumerate(items):
        label = f"{field}[{index}]"
        if not item.strip():
            report.error(f"{label} must not be empty")
            continue
        path, sep, alias = item.partition("@")
        _validate_relative_payload_path(path, label, report)
        if sep:
            if not alias.strip():
                report.error(f"{label} '{item}' has an empty alias after '@'")
                continue
            if any(ch in alias for ch in "\x00\r\n\\/"):
                report.error(f"{label} alias '{alias}' must be a file name, not a path")
                continue
            effective_alias = alias
        else:
            effective_alias = PurePosixPath(path.replace("\\", "/")).name
        key = effective_alias.casefold()
        if not key:
            report.error(f"{label} has no usable alias")
            continue
        if key in seen_aliases:
            report.error(
                f"{label} alias '{effective_alias}' conflicts with {seen_aliases[key]}"
            )
        else:
            seen_aliases[key] = label


def _validate_hash_field(value: Any, field: str, report: ValidationReport) -> None:
    if not isinstance(value, str) or not value.strip():
        report.error(f"{field} must be a non-empty string")
        return
    try:
        parse_hash_value(value)
    except ValueError as exc:
        report.error(f"{field}: {exc}")


def _validate_force_delete(obj: dict[str, Any], report: ValidationReport) -> None:
    if "force_delete" not in obj:
        return
    raw = obj["force_delete"]
    if isinstance(raw, str):
        report.warn("'force_delete' is a single string; use a JSON array for consistency")
    items = _as_string_list(raw, "force_delete", report)
    broad_roots = (
        "${BAULK_ROOT}",
        "%BAULK_ROOT%",
        "${BAULK_APPDATA}",
        "%BAULK_APPDATA%",
        "${USERPROFILE}",
        "%USERPROFILE%",
        "${LOCALAPPDATA}",
        "%LOCALAPPDATA%",
        "${APPDATA}",
        "%APPDATA%",
        "${SystemDrive}",
        "%SystemDrive%",
    )
    for index, item in enumerate(items):
        field = f"force_delete[{index}]"
        _validate_env_path(item, field, report)
        if item.strip().casefold() in {x.casefold() for x in broad_roots}:
            report.error(f"{field} '{item}' targets an entire shared root directory")
            continue
        if item.strip().casefold() in {
            "${BAULK_VFS}".casefold(),
            "%BAULK_VFS%".casefold(),
            "${BAULK_PKGROOT}".casefold(),
            "%BAULK_PKGROOT%".casefold(),
        }:
            report.warn(f"{field} '{item}' deletes a whole package root; prefer a subdirectory")
        if not re.match(
            r"^(?:\$\{BAULK_(?:VFS|PKGROOT|PACKAGE_VFS|PACKAGE_FOLDER)\}|%BAULK_(?:VFS|PKGROOT|PACKAGE_VFS|PACKAGE_FOLDER)%)",
            item,
            re.IGNORECASE,
        ):
            report.warn(
                f"{field} '{item}' points outside package-scoped VFS/package roots; verify it is intentional"
            )


def _validate_venv(obj: dict[str, Any], report: ValidationReport) -> None:
    if "venv" not in obj:
        return
    venv = obj["venv"]
    if not isinstance(venv, dict):
        report.error("'venv' must be an object")
        return
    unknown = sorted(set(venv) - ALLOWED_VENV_FIELDS)
    for key in unknown:
        report.error(
            f"unsupported venv field '{key}' (allowed: {', '.join(sorted(ALLOWED_VENV_FIELDS))})"
        )
    if not venv:
        report.warn("'venv' is an empty object and has no effect")
        return
    if "category" in venv:
        if not isinstance(venv["category"], str) or not venv["category"].strip():
            report.error("'venv.category' must be a non-empty string")

    for key in ("path", "include", "lib", "mkdir"):
        if key not in venv:
            continue
        raw = venv[key]
        if isinstance(raw, str):
            report.warn(f"'venv.{key}' is a single string; use a JSON array for consistency")
        items = _as_string_list(raw, f"venv.{key}", report)
        for index, item in enumerate(items):
            _validate_env_path(
                item,
                f"venv.{key}[{index}]",
                report,
                require_baulk_var=key in ("path", "include", "lib"),
            )

    env_keys: dict[str, int] = {}
    if "env" in venv:
        raw_env = venv["env"]
        if isinstance(raw_env, str):
            report.warn("'venv.env' is a single string; use a JSON array for consistency")
        env_items = _as_string_list(raw_env, "venv.env", report)
        for index, item in enumerate(env_items):
            field = f"venv.env[{index}]"
            if "=" not in item:
                report.error(f"{field} '{item}' must use KEY=VALUE syntax")
                continue
            key, value = item.split("=", 1)
            if not ENV_NAME_RE.fullmatch(key):
                report.error(f"{field} has invalid environment variable name '{key}'")
            folded = key.casefold()
            if folded in env_keys:
                report.error(f"{field} duplicates environment variable '{key}'")
            else:
                env_keys[folded] = index
            if any(ch in value for ch in "\x00\r\n"):
                report.error(f"{field} value contains control characters")

    if "dependencies" in venv:
        raw_deps = venv["dependencies"]
        if isinstance(raw_deps, str):
            report.warn(
                "'venv.dependencies' is a single string; use a JSON array for consistency"
            )
        deps = _as_string_list(raw_deps, "venv.dependencies", report)
        seen_deps: set[str] = set()
        for index, dep in enumerate(deps):
            field = f"venv.dependencies[{index}]"
            if not PACKAGE_NAME_RE.fullmatch(dep):
                report.error(
                    f"{field} '{dep}' is not a valid package name (letters, digits, . _ + - only)"
                )
                continue
            folded = dep.casefold()
            if folded in seen_deps:
                report.error(f"{field} duplicates dependency '{dep}'")
            seen_deps.add(folded)


def validate_manifest_obj(obj: Any, report: ValidationReport | None = None) -> ValidationReport:
    if report is None:
        report = ValidationReport()
    if not isinstance(obj, dict):
        report.error("manifest must be a JSON object")
        return report

    unknown = sorted(set(obj) - ALLOWED_TOP_LEVEL)
    for key in unknown:
        if key in LEGACY_FIELD_HINTS and LEGACY_FIELD_HINTS[key]:
            report.error(f"unsupported field '{key}': {LEGACY_FIELD_HINTS[key]}")
        else:
            report.error(
                f"unsupported field '{key}' (allowed: {', '.join(sorted(ALLOWED_TOP_LEVEL))})"
            )

    for key in REQUIRED_TOP_LEVEL:
        if key not in obj:
            report.error(f"missing required field '{key}'")

    for key in ("description", "version"):
        if key in obj:
            value = obj[key]
            if not isinstance(value, str) or not value.strip():
                report.error(f"'{key}' must be a non-empty string")

    for key in ("homepage", "license", "notes"):
        if key not in obj:
            if key in ("homepage", "license"):
                report.warn(f"missing recommended field '{key}'")
            continue
        value = obj[key]
        if not isinstance(value, str) or not value.strip():
            report.error(f"'{key}' must be a non-empty string when present")

    if "extension" not in obj:
        report.warn("'extension' is omitted; baulk defaults it to 'auto'")
    else:
        ext = obj["extension"]
        if not isinstance(ext, str) or not ext.strip():
            report.error("'extension' must be a non-empty string")
        elif ext.lower() not in ALLOWED_EXTENSIONS:
            report.error(
                f"unsupported extension '{ext}' (allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))})"
            )

    if "architecture" in obj:
        archs = obj["architecture"]
        if not isinstance(archs, dict):
            report.error("'architecture' must be an object")
        elif not archs:
            report.error("'architecture' must contain at least one architecture block")
        else:
            for arch_key in sorted(set(archs) - set(ALLOWED_ARCHES)):
                report.error(
                    f"unsupported architecture '{arch_key}' (allowed: {', '.join(ALLOWED_ARCHES)})"
                )
            valid_blocks = 0
            for arch in ALLOWED_ARCHES:
                if arch not in archs:
                    continue
                block = archs[arch]
                field = f"architecture.{arch}"
                if not isinstance(block, dict):
                    report.error(f"'{field}' must be an object")
                    continue
                extra = sorted(set(block) - ALLOWED_ARCH_FIELDS)
                for key in extra:
                    if key == "uhash":
                        report.error(
                            f"'{field}.uhash' is ignored by baulk master; use '{field}.hash' with a SHA256: prefix"
                        )
                    elif key in ("links", "launchers", "force_delete", "venv"):
                        report.error(
                            f"'{field}.{key}' is ignored by master; move '{key}' to the top level"
                        )
                    else:
                        report.error(
                            f"unsupported field '{field}.{key}' (allowed: url, hash)"
                        )
                if "url" not in block:
                    report.error(f"missing '{field}.url'")
                else:
                    url = block["url"]
                    if not isinstance(url, str) or not url.strip():
                        report.error(f"'{field}.url' must be a non-empty string")
                    else:
                        from urllib.parse import urlsplit

                        parsed = urlsplit(url)
                        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
                            report.error(f"'{field}.url' must be an http(s) URL")
                if "hash" not in block:
                    report.error(
                        f"missing '{field}.hash'; manifests created by this skill require a full verification digest "
                        "(baulk skips verification when hash is empty)"
                    )
                else:
                    _validate_hash_field(block["hash"], f"{field}.hash", report)
                valid_blocks += 1
            if valid_blocks == 0 and not any(
                key in archs for key in ALLOWED_ARCHES
            ):
                report.error("'architecture' has no supported architecture blocks")

    seen_aliases: dict[str, str] = {}
    _validate_links(obj, "links", report, seen_aliases)
    _validate_links(obj, "launchers", report, seen_aliases)

    if "suggest" in obj:
        raw = obj["suggest"]
        if isinstance(raw, str):
            report.warn("'suggest' is a single string; use a JSON array for consistency")
        items = _as_string_list(raw, "suggest", report)
        seen_suggest: set[str] = set()
        for index, item in enumerate(items):
            field = f"suggest[{index}]"
            if not PACKAGE_NAME_RE.fullmatch(item):
                report.error(f"{field} '{item}' is not a valid package name")
                continue
            folded = item.casefold()
            if folded in seen_suggest:
                report.error(f"{field} duplicates suggestion '{item}'")
            seen_suggest.add(folded)

    _validate_force_delete(obj, report)
    _validate_venv(obj, report)
    return report


# ---------------------------------------------------------------------------
# JSON loading / archive inspection
# ---------------------------------------------------------------------------


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key '{key}'")
        result[key] = value
    return result


def load_json(path: Path) -> Any:
    text = path.read_text(encoding="utf-8-sig")
    return json.loads(text, object_pairs_hook=_reject_duplicate_keys)


def _magic_format(data: bytes) -> str:
    if len(data) >= 4 and data[0] == 0x50 and data[1] == 0x4B and data[2] in (3, 5, 7) and data[3] in (4, 6, 8):
        return "zip"
    if data.startswith(b"\xfd7zXZ\x00"):
        return "xz"
    if data.startswith(b"\x1f\x8b\x08"):
        return "gz"
    if data.startswith(b"BZh"):
        return "bz2"
    if len(data) >= 4:
        magic = struct.unpack_from("<I", data, 0)[0]
        if magic == 0xFD2FB528 or (magic & 0xFFFFFFF0) == 0x184D2A50:
            return "zstd"
    if data.startswith(b"7z\xbc\xaf\x27\x1c"):
        return "7z"
    if data.startswith(b"Rar!\x1a\x07\x00") or data.startswith(b"Rar!\x1a\x07\x01\x00"):
        return "rar"
    if data.startswith(b"MSWIM\x00\x00\x00"):
        return "wim"
    if data.startswith(b"MSCF\x00\x00\x00\x00"):
        return "cab"
    if data.startswith(b"koly"):
        return "dmg"
    if data.startswith(b"!<arch>\ndebian-binary"):
        return "deb"
    if len(data) >= 12 and data[4:12] == b"Nullsoft":
        return "nsis"
    if len(data) >= 262 and data[257:262] == b"ustar":
        return "tar"
    if len(data) >= 8 and data.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        if not (len(data) >= 514 and (
            (data[512] == 0xEC and data[513] == 0xA5)
            or (data[512] == 0x09 and data[513] == 0x08)
            or (data[512] == 0xA0 and data[513] == 0x46)
        )):
            return "msi"
    return "none"


def _pe_overlay_offset(path: Path) -> int | None:
    """Return the PE overlay offset for a valid PE image, or None if not a PE."""
    try:
        file_size = path.stat().st_size
        with path.open("rb") as fh:
            dos = fh.read(64)
            if len(dos) < 64 or dos[:2] != b"MZ":
                return None
            e_lfanew = struct.unpack_from("<I", dos, 0x3C)[0]
            if e_lfanew + 24 > file_size:
                return None
            fh.seek(e_lfanew)
            header = fh.read(24)
            if len(header) < 24 or header[:4] != b"PE\x00\x00":
                return None
            sections = struct.unpack_from("<H", header, 6)[0]
            opt_size = struct.unpack_from("<H", header, 20)[0]
            if e_lfanew + 24 + opt_size > file_size:
                return None
            fh.seek(e_lfanew + 24)
            optional = fh.read(opt_size)
            if len(optional) < 64:
                return None
            size_of_headers = struct.unpack_from("<I", optional, 60)[0]
            raw_end = size_of_headers
            section_table = e_lfanew + 24 + opt_size
            for index in range(sections):
                fh.seek(section_table + index * 40)
                sec = fh.read(40)
                if len(sec) < 40:
                    break
                raw_size, raw_ptr = struct.unpack_from("<II", sec, 16)
                if raw_size and raw_ptr:
                    raw_end = max(raw_end, raw_ptr + raw_size)
            return min(max(size_of_headers, raw_end), file_size)
    except (OSError, struct.error):
        return None


def _pe_overlay_format(path: Path) -> str:
    overlay_offset = _pe_overlay_offset(path)
    if overlay_offset is None:
        return "none"
    if path.stat().st_size - overlay_offset < 1024:
        return "exe"
    with path.open("rb") as fh:
        fh.seek(overlay_offset)
        overlay = fh.read(1024)
    inner = _magic_format(overlay)
    return inner if inner != "none" else "exe"


def is_pe_executable(path: Path) -> bool:
    return _pe_overlay_offset(path) is not None


def detect_format(path: Path) -> str:
    with path.open("rb") as fh:
        first = fh.read(1024)
    fmt = _magic_format(first)
    if fmt != "none":
        return fmt
    if first.startswith(b"MZ"):
        return _pe_overlay_format(path)
    return "none"


def _archive_parts(name: str) -> tuple[str, ...] | None:
    normalized = name.replace("\\", "/")
    posix = PurePosixPath(normalized)
    parts = posix.parts
    if not parts or posix.is_absolute() or any(p in ("", ".", "..") for p in parts):
        return None
    return tuple(parts)


def _flatten_entry_names(file_names: list[str], dir_names: list[str] | None = None) -> list[str]:
    """Apply baulk::fs::MakeFlattened semantics to archive member paths."""
    files: set[tuple[str, ...]] = set()
    for raw in file_names:
        if not raw:
            continue
        parts = _archive_parts(raw)
        if parts:
            files.add(parts)
    dirs: set[tuple[str, ...]] = set()
    for parts in files:
        for index in range(1, len(parts)):
            dirs.add(parts[:index])
    for raw in dir_names or []:
        if not raw:
            continue
        parts = _archive_parts(raw)
        if parts:
            for index in range(1, len(parts) + 1):
                dirs.add(parts[:index])
    base: tuple[str, ...] = ()
    for _ in range(20):
        immediate: dict[str, bool] = {}
        for parts in files:
            if len(parts) == len(base) + 1 and parts[: len(base)] == base:
                immediate[parts[-1]] = False
        for parts in dirs:
            if len(parts) == len(base) + 1 and parts[: len(base)] == base:
                immediate[parts[-1]] = True
        if len(immediate) != 1:
            break
        name, is_dir = next(iter(immediate.items()))
        if not is_dir or name.lower() == "bin":
            break
        base = base + (name,)
    flattened: list[str] = []
    for parts in files:
        if len(parts) >= len(base) and parts[: len(base)] == base:
            flattened.append("/".join(parts[len(base):]))
    return sorted(flattened)


def _list_with_baulk(path: Path) -> list[str]:
    baulk = find_baulk()
    if not baulk:
        raise RuntimeError(
            "baulk executable not found; add it to PATH or set BAULK_BIN to inspect this archive format"
        )
    with tempfile.TemporaryDirectory(prefix="baulk-manifest-") as temp_dir:
        destination = Path(temp_dir) / "payload"
        proc = subprocess.run(
            [baulk, "extract", str(path), str(destination)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=1200,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout).strip().splitlines()
            tail = detail[-1] if detail else f"exit code {proc.returncode}"
            raise RuntimeError(f"baulk extract failed: {tail}")
        if not destination.is_dir():
            raise RuntimeError("baulk extract reported success but created no directory")
        return sorted(
            item.relative_to(destination).as_posix()
            for item in destination.rglob("*")
            if item.is_file()
        )


def list_archive_files(path: Path, fmt: str) -> list[str]:
    if fmt != "exe":
        try:
            with path.open("rb") as fh:
                magic = fh.read(2)
        except OSError:
            magic = b""
        if magic == b"MZ" and _pe_overlay_offset(path) is not None:
            return _list_with_baulk(path)
    if fmt == "zip":
        try:
            with zipfile.ZipFile(path) as zf:
                files: list[str] = []
                dirs: list[str] = []
                for info in zf.infolist():
                    if info.is_dir():
                        dirs.append(info.filename)
                    else:
                        files.append(info.filename)
            return _flatten_entry_names(files, dirs)
        except (zipfile.BadZipFile, OSError) as exc:
            raise RuntimeError(f"cannot read ZIP archive: {exc}") from exc
    if fmt == "tar" or fmt in ("gz", "bz2", "xz"):
        try:
            with tarfile.open(path, "r:*") as tf:
                names: list[str] = []
                dirs = []
                for member in tf.getmembers():
                    if member.isdir():
                        dirs.append(member.name)
                    elif member.isfile() or member.issym() or member.islnk():
                        names.append(member.name)
            if names:
                return _flatten_entry_names(names, dirs)
        except (tarfile.TarError, OSError):
            pass
        return _list_with_baulk(path)
    if fmt == "exe":
        return [path.name]
    return _list_with_baulk(path)


def recommended_extension(fmt: str) -> str | None:
    if fmt == "zip":
        return "zip"
    if fmt == "msi":
        return "msi"
    if fmt in ("tar", "gz", "bz2", "xz", "zstd"):
        return "tar"
    if fmt in ("7z", "rar", "cab", "deb", "dmg", "rpm", "wim", "nsis"):
        return "7z"
    if fmt == "exe":
        return "exe"
    return None


def inspect_archive(path: Path) -> dict[str, Any]:
    fmt = detect_format(path)
    if fmt == "none":
        raise RuntimeError("unrecognized archive format")
    files = list_archive_files(path, fmt)
    executables: list[dict[str, Any]] = []
    for entry in files:
        suffix = PurePosixPath(entry).suffix.lower()
        if suffix not in (".exe", ".com", ".bat", ".cmd"):
            continue
        parent = PurePosixPath(entry).parent
        siblings = sorted(
            PurePosixPath(other).name
            for other in files
            if PurePosixPath(other).parent == parent
            and PurePosixPath(other).suffix.lower() == ".dll"
        )
        executables.append(
            {
                "path": entry.replace("/", "\\"),
                "kind_hint": "launcher" if siblings else "link",
                "sibling_dlls": siblings,
            }
        )
    total_executables = len(executables)
    executable_limit = 100
    result: dict[str, Any] = {
        "archive": path.name,
        "format": fmt,
        "recommended_extension": recommended_extension(fmt),
        "size_bytes": path.stat().st_size,
        "flattened_files_total": len(files),
        "top_level": sorted({entry.split("/", 1)[0] for entry in files}),
        "executables_total": total_executables,
        "executables": executables[:executable_limit],
    }
    if total_executables > executable_limit:
        result["executables_truncated"] = True
    hashes = {"sha256": f"sha256:{compute_hash(path, 'sha256')}"}
    try:
        hashes["blake3"] = f"blake3:{compute_hash(path, 'blake3')}"
    except (RuntimeError, OSError):
        pass
    result["hashes"] = hashes
    result["notes"] = [
        "Paths reflect baulk's MakeFlattened behavior and are ready for links/launchers (Windows separators).",
        "kind_hint is advisory: use launchers when an executable depends on co-located DLLs or resources; use links for standalone executables.",
    ]
    if fmt == "exe":
        result["notes"].append(
            "Single PE executable: extension 'auto' uses baulk's fallback and installs it as '<package-name>.exe' with an automatic same-name link; "
            "extension 'exe' keeps the downloaded file name and requires a matching top-level links/launchers entry."
        )
    return result


# ---------------------------------------------------------------------------
# Manifest + archive verification
# ---------------------------------------------------------------------------


def _normalize_archive_path(value: str) -> str:
    return "/".join(part for part in value.replace("\\", "/").split("/") if part).casefold()


def _link_paths(obj: dict[str, Any], field: str) -> list[str]:
    raw = obj.get(field)
    if raw is None:
        return []
    items = [raw] if isinstance(raw, str) else raw if isinstance(raw, list) else []
    paths: list[str] = []
    for item in items:
        if isinstance(item, str):
            path = item.partition("@")[0]
            if path:
                paths.append(path)
    return paths


def validate_manifest_archive(
    obj: dict[str, Any],
    archive_path: Path,
    report: ValidationReport,
    manifest_name: str | None = None,
) -> None:
    fmt = detect_format(archive_path)
    if fmt == "none":
        report.error(f"archive '{archive_path.name}' has an unrecognized format")
        return
    extension = obj.get("extension")
    ext = extension.lower() if isinstance(extension, str) and extension.strip() else "auto"
    incompatible = False
    if ext == "zip" and fmt != "zip":
        report.error(f"extension 'zip' expects a ZIP archive, but '{archive_path.name}' is {fmt}")
        incompatible = True
    elif ext == "msi" and fmt != "msi":
        report.error(f"extension 'msi' expects an MSI archive, but '{archive_path.name}' is {fmt}")
        incompatible = True
    elif ext == "tar" and fmt not in ("tar", "gz", "bz2", "xz", "zstd"):
        report.error(f"extension 'tar' expects a TAR/compressed-stream archive, but detected {fmt}")
        incompatible = True
    elif ext == "exe":
        if not is_pe_executable(archive_path):
            report.error(
                f"extension 'exe' copies a single Windows PE executable, but '{archive_path.name}' is {fmt}"
            )
            incompatible = True
        elif fmt != "exe":
            report.warn(
                f"'{archive_path.name}' is an executable carrying an embedded {fmt} payload; "
                "extension 'exe' copies it without extraction (use 'auto' or the matching format to extract)"
            )
    elif ext == "auto" and fmt == "none":
        report.error("extension 'auto' cannot detect the archive format")
        incompatible = True

    archs = obj.get("architecture")
    matches: list[tuple[str, str]] = []
    arch_errors = 0
    if isinstance(archs, dict):
        for arch in ALLOWED_ARCHES:
            block = archs.get(arch)
            if not isinstance(block, dict):
                continue
            hash_value = block.get("hash")
            if not isinstance(hash_value, str) or not hash_value.strip():
                continue
            try:
                algo, expected = parse_hash_value(hash_value)
            except ValueError:
                arch_errors += 1
                continue
            try:
                actual = compute_hash(archive_path, algo)
            except (RuntimeError, OSError) as exc:
                report.error(f"cannot verify {arch}.hash: {exc}")
                arch_errors += 1
                continue
            # Master's HashEqual compares the computed digest's suffix, matching
            # what the prefix parser accepts. Full digests are validated above.
            if actual.lower().endswith(expected):
                matches.append((arch, algo))
    if matches:
        arch, algo = matches[0]
        matched_names = ", ".join(f"'{item[0]}'" for item in matches)
        report.ok(
            f"archive matches {matched_names} using {HASH_ALGORITHMS[algo][0]}"
        )
    elif arch_errors == 0:
        try:
            actual_sha = compute_hash(archive_path, "sha256")
            report.error(
                f"archive hash does not match any architecture entry (actual sha256:{actual_sha})"
            )
        except (RuntimeError, OSError) as exc:
            report.error(f"cannot calculate archive sha256: {exc}")

    if incompatible:
        return

    payload_paths = _link_paths(obj, "links") + _link_paths(obj, "launchers")
    venv = obj.get("venv")
    pkroot_paths: list[tuple[str, str]] = []
    if isinstance(venv, dict):
        for field in ("path", "include", "lib"):
            raw = venv.get(field)
            items = [raw] if isinstance(raw, str) else raw if isinstance(raw, list) else []
            for item in items:
                if isinstance(item, str) and PKGROOT_PLACEHOLDER_RE.search(item):
                    relative = PKGROOT_PLACEHOLDER_RE.sub("", item).replace("\\", "/")
                    relative = relative.lstrip("/")
                    if relative:
                        pkroot_paths.append((f"venv.{field}", relative))
    if not payload_paths and not pkroot_paths:
        return

    try:
        if ext == "exe":
            files = [archive_path.name]
        elif ext == "auto" and fmt == "exe":
            files = [f"{manifest_name}.exe"] if manifest_name else [archive_path.name]
        else:
            files = list_archive_files(archive_path, fmt)
    except RuntimeError as exc:
        report.error(f"cannot inspect archive payload: {exc}")
        return
    file_set = {_normalize_archive_path(item) for item in files}
    dir_set: set[str] = set()
    for item in files:
        parts = _normalize_archive_path(item).split("/")
        for index in range(1, len(parts)):
            dir_set.add("/".join(parts[:index]))
    for field in ("links", "launchers"):
        for path in _link_paths(obj, field):
            normalized = _normalize_archive_path(path)
            if normalized not in file_set:
                report.error(
                    f"{field} entry '{path}' was not found in the flattened archive payload"
                )
    for field, relative in pkroot_paths:
        normalized = _normalize_archive_path(relative)
        if normalized not in file_set and normalized not in dir_set:
            report.warn(
                f"{field} entry '${{BAULK_PKGROOT}}\\{relative}' does not exist in the archive payload"
            )


# ---------------------------------------------------------------------------
# CLI commands
# ---------------------------------------------------------------------------


def command_hash(args: argparse.Namespace) -> int:
    path = Path(args.file)
    if not path.is_file():
        print(f"error: file not found: {path}", file=sys.stderr)
        return 2
    try:
        algo = canonical_algorithm(args.algorithm)
        digest = compute_hash(path, algo)
    except (ValueError, RuntimeError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    prefix = HASH_ALGORITHMS[algo][0].lower()
    print(f"{prefix}:{digest}")
    return 0


def command_inspect(args: argparse.Namespace) -> int:
    path = Path(args.archive)
    if not path.is_file():
        print(f"error: archive not found: {path}", file=sys.stderr)
        return 2
    try:
        data = inspect_archive(path)
    except (RuntimeError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


def _print_report(label: str, report: ValidationReport) -> None:
    status = "FAIL" if report.errors else "PASS"
    print(f"{status} {label}")
    for message in report.oks:
        print(f"  OK: {message}")
    for message in report.warnings:
        print(f"  WARN: {message}")
    for message in report.errors:
        print(f"  ERROR: {message}")


def command_validate(args: argparse.Namespace) -> int:
    paths = [Path(item) for item in args.manifest]
    if len(paths) == 1 and paths[0].is_dir():
        paths = sorted(paths[0].rglob("*.json"))
        if not paths:
            print(f"error: no *.json manifests found under {args.manifest[0]}", file=sys.stderr)
            return 2
    if args.archive and len(paths) != 1:
        print("error: --archive can only be used with a single manifest", file=sys.stderr)
        return 2
    archive_path = Path(args.archive) if args.archive else None
    if archive_path and not archive_path.is_file():
        print(f"error: archive not found: {archive_path}", file=sys.stderr)
        return 2

    total = 0
    failed = 0
    for path in paths:
        total += 1
        report = ValidationReport()
        obj: Any = None
        if not path.is_file():
            report.error(f"manifest not found: {path}")
        else:
            try:
                obj = load_json(path)
            except (json.JSONDecodeError, ValueError, OSError) as exc:
                report.error(f"cannot parse JSON: {exc}")
        if obj is not None:
            validate_manifest_obj(obj, report)
            if archive_path and isinstance(obj, dict):
                validate_manifest_archive(obj, archive_path, report, path.stem)
        _print_report(str(path), report)
        if report.errors:
            failed += 1
    passed = total - failed
    print(f"Summary: {passed} passed, {failed} failed, {total} total")
    return 0 if failed == 0 else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create-support utilities for Baulk native bucket manifests."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    hash_parser = subparsers.add_parser(
        "hash", help="calculate a hash in a baulk-compatible prefixed format"
    )
    hash_parser.add_argument("file", help="file to hash")
    hash_parser.add_argument(
        "--algorithm",
        default="sha256",
        help="sha256 (default), blake3, sha224, sha384, sha512, sha3-224/256/384/512, sha3",
    )
    hash_parser.set_defaults(func=command_hash)

    inspect_parser = subparsers.add_parser(
        "inspect", help="inspect an archive and suggest links/launchers"
    )
    inspect_parser.add_argument("archive", help="archive file to inspect")
    inspect_parser.set_defaults(func=command_inspect)

    validate_parser = subparsers.add_parser(
        "validate", help="validate manifest schema and optionally an archive"
    )
    validate_parser.add_argument(
        "manifest", nargs="+", help="manifest file(s) or a directory of manifests"
    )
    validate_parser.add_argument(
        "--archive", help="archive to verify against hash, extension and payload paths"
    )
    validate_parser.set_defaults(func=command_validate)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
