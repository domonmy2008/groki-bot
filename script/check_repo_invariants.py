#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Joseph Zhou
# SPDX-License-Identifier: BSL-1.0
"""Deterministic static invariant checks for domonmy2008/groki-bot.

Replaces prose-only agent instructions with fast, offline, pure-stdlib checks:
  1. Fork safety guard (no hardcoded upstream repo in skills/scripts).
  2. SPDX license & copyright preservation guard.
  3. Component CMakeLists.txt PUBLIC cxx_std_20 guard.
  4. Firmware C++ discipline guard (no exceptions, no Arduino APIs, no AXP2101 0x34 I2C).
  5. Web Bluetooth OTA_CHUNK_SIZE <= 480 guard in tools/settings.html.
  6. Cross-language contract parity (avatar_vm opcodes.hpp <-> opcodes.js; head wire bounds).
  7. ESP-IDF v5.5 version pin and Markdown local link integrity.
"""

from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from pathlib import Path

UPSTREAM_SLUG = "JosssphZhou/groki-bot"
REPO_ROOT = Path(__file__).resolve().parents[1]

FIRMWARE_EXTS = (".c", ".h", ".cpp", ".hpp")
CODE_LINK_EXTS = (
    ".py",
    ".cpp",
    ".hpp",
    ".c",
    ".h",
    ".js",
    ".mjs",
    ".sh",
    ".yml",
    ".yaml",
    ".html",
    ".avdsl",
    ".json",
    ".toml",
    ".ts",
)


def _git_ls_files(root: Path, *paths: str) -> list[str]:
    cmd = ["git", "ls-files", "-z"]
    if paths:
        cmd.extend(["--", *paths])
    out = subprocess.run(cmd, cwd=root, check=True, capture_output=True).stdout.decode("utf-8")
    return [p for p in out.split("\0") if p]


def _strip_cpp_comments_and_strings(src: str) -> str:
    """Remove C/C++ comments and string/char literals while preserving line count."""
    pattern = re.compile(
        r'//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
        re.MULTILINE,
    )

    def _replace(match: re.Match[str]) -> str:
        text = match.group(0)
        return "\n" * text.count("\n")

    return pattern.sub(_replace, src)


def _pascal_to_snake(name: str) -> str:
    s1 = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    s2 = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1)
    return s2.lower()


def _parse_int(token: str) -> int:
    clean = token.strip().rstrip("uUlL").replace("'", "")
    return int(clean, 0)


# --- Check 1: Fork safety guard ---------------------------------------------


def check_fork_safety(root: Path) -> list[str]:
    errors: list[str] = []
    targets = _git_ls_files(root, ".claude/skills", "script")
    for rel in targets:
        if rel == "script/check_repo_invariants.py":
            continue
        path = root / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for lineno, line in enumerate(text.splitlines(), 1):
            if UPSTREAM_SLUG.lower() in line.lower():
                errors.append(
                    f"[fork-safety] {rel}:{lineno}: hardcoded upstream repo '{UPSTREAM_SLUG}' forbidden"
                )
    return errors


# --- Check 2: SPDX & copyright guard ----------------------------------------


def check_spdx_and_copyright(root: Path, diff_base: str | None) -> list[str]:
    errors: list[str] = []

    gw_license = root / "gateway" / "LICENSE"
    if not gw_license.is_file() or "MIT License" not in gw_license.read_text(encoding="utf-8"):
        errors.append("[spdx] gateway/LICENSE must exist and retain the MIT License text")

    for rel in _git_ls_files(root, "main", "components"):
        if not rel.endswith(FIRMWARE_EXTS):
            continue
        if rel.startswith("components/hts_engine/"):
            continue
        path = root / rel
        if not path.is_file():
            continue
        head = path.read_text(encoding="utf-8", errors="ignore")[:800]
        if rel == "main/aora_ring_data.hpp":
            if "LicenseRef-Emotion-Ball-Community" not in head:
                errors.append(f"[spdx] {rel}: must retain LicenseRef-Emotion-Ball-Community")
            if re.search(r"SPDX-License-Identifier:.*\bMIT\b", head):
                errors.append(f"[spdx] {rel}: non-commercial asset must not declare MIT")
            continue
        if rel == "main/aora_face.hpp":
            if "LicenseRef-Emotion-Ball-Community" not in head or "BSL-1.0" not in head:
                errors.append(
                    f"[spdx] {rel}: must retain BSL-1.0 AND LicenseRef-Emotion-Ball-Community"
                )
            continue
        if not re.search(r"SPDX-License-Identifier:\s*BSL-1\.0\b", head):
            errors.append(f"[spdx] {rel}: missing 'SPDX-License-Identifier: BSL-1.0'")

    if diff_base:
        added_out = subprocess.run(
            ["git", "diff", "--name-only", "--diff-filter=A", diff_base, "--"],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        untracked_out = subprocess.run(
            ["git", "ls-files", "--others", "--exclude-standard"],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        for rel in sorted(set(added_out.splitlines()) | set(untracked_out.splitlines())):
            if rel.startswith("gateway/") and rel.endswith((".py", ".mjs")):
                path = root / rel
                if path.is_file():
                    head = path.read_text(encoding="utf-8", errors="ignore")[:600]
                    if not re.search(r"SPDX-License-Identifier:\s*MIT\b", head):
                        errors.append(
                            f"[spdx] {rel}: new gateway file must carry 'SPDX-License-Identifier: MIT'"
                        )

        diff_out = subprocess.run(
            ["git", "diff", "-U0", diff_base, "--", "main", "components", "tools", "docs"],
            cwd=root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        cur_file = ""
        removed_kenta: set[str] = set()
        added_kenta: set[str] = set()
        for line in diff_out.splitlines():
            if line.startswith("+++ b/"):
                cur_file = line[6:]
            elif line.startswith("+++ "):
                cur_file = ""
            elif cur_file and line.startswith("-") and not line.startswith("---") and "Kenta IDA" in line:
                removed_kenta.add(cur_file)
            elif cur_file and line.startswith("+") and not line.startswith("+++") and "Kenta IDA" in line:
                added_kenta.add(cur_file)
        for rel in sorted(removed_kenta - added_kenta):
            if (root / rel).is_file():
                errors.append(
                    f"[spdx] {rel}: removed upstream 'Kenta IDA' SPDX-FileCopyrightText line"
                )

    return errors


# --- Check 3: CMake PUBLIC cxx_std_20 guard ---------------------------------


def check_cmake_cxx20(root: Path) -> list[str]:
    errors: list[str] = []
    exempt = {"components/hts_engine/CMakeLists.txt", "components/tl_expected/CMakeLists.txt"}
    required = re.compile(r"target_compile_features\(\$\{COMPONENT_LIB\}\s+PUBLIC\s+cxx_std_20\)")

    for rel in _git_ls_files(root, "components"):
        parts = Path(rel).parts
        if len(parts) != 3 or parts[2] != "CMakeLists.txt":
            continue
        if rel in exempt:
            continue
        text = (root / rel).read_text(encoding="utf-8")
        if not required.search(text):
            errors.append(
                f"[cmake-cxx20] {rel}: missing 'target_compile_features(${{COMPONENT_LIB}} PUBLIC cxx_std_20)'"
            )
    return errors


# --- Check 4: Firmware C++ discipline & AXP2101 0x34 guard ------------------


def check_firmware_discipline(root: Path) -> list[str]:
    errors: list[str] = []
    exc_re = re.compile(r"\b(try|catch|throw)\b")
    arduino_re = re.compile(r'^\s*#\s*include\s*[<"](Arduino|Wire|HardwareSerial)\.h[>"]', re.MULTILINE)
    axp_i2c_re = re.compile(
        r"(?:In_I2C|Ex_I2C|i2c_master|writeRegister\w*|readRegister\w*)[^\n;]*\b0x34\b"
    )

    for rel in _git_ls_files(root, "main", "components"):
        if not rel.endswith(FIRMWARE_EXTS):
            continue
        if rel.startswith("components/hts_engine/") or "/test/" in rel:
            continue
        path = root / rel
        if not path.is_file():
            continue
        raw = path.read_text(encoding="utf-8", errors="ignore")
        if arduino_re.search(raw):
            errors.append(f"[fw-discipline] {rel}: forbidden Arduino/Wire/HardwareSerial include")

        stripped = _strip_cpp_comments_and_strings(raw)
        for m in exc_re.finditer(stripped):
            lineno = stripped.count("\n", 0, m.start()) + 1
            errors.append(f"[fw-discipline] {rel}:{lineno}: C++ exception keyword '{m.group(1)}' forbidden")

        if rel != "main/i2c_dump.cpp":
            for m in axp_i2c_re.finditer(stripped):
                lineno = stripped.count("\n", 0, m.start()) + 1
                errors.append(
                    f"[fw-discipline] {rel}:{lineno}: direct I2C access to AXP2101 (0x34) forbidden"
                )
    return errors


# --- Check 5: Web Bluetooth OTA_CHUNK_SIZE <= 480 guard ---------------------


def check_ota_chunk_size(root: Path) -> list[str]:
    errors: list[str] = []
    settings_html = root / "tools" / "settings.html"
    if not settings_html.is_file():
        return ["[ble-ota] tools/settings.html missing"]
    text = settings_html.read_text(encoding="utf-8")
    m = re.search(r"\bconst\s+OTA_CHUNK_SIZE\s*=\s*(\d+)\s*;", text)
    if not m:
        return ["[ble-ota] tools/settings.html: could not find 'const OTA_CHUNK_SIZE = <N>;'"]
    chunk = int(m.group(1))
    if not (0 < chunk <= 480):
        errors.append(
            f"[ble-ota] tools/settings.html: OTA_CHUNK_SIZE={chunk} exceeds Web Bluetooth safe limit 480"
        )
    return errors


# --- Check 6: Cross-language contract parity --------------------------------


def _parse_cpp_enum(text: str, enum_name: str) -> dict[str, int]:
    m = re.search(rf"enum\s+class\s+{re.escape(enum_name)}\b[^{{]*\{{([\s\S]*?)\}};", text)
    if not m:
        raise ValueError(f"C++ enum {enum_name} not found")
    body = _strip_cpp_comments_and_strings(m.group(1))
    out: dict[str, int] = {}
    for entry in body.split(","):
        entry = entry.strip()
        if not entry or "=" not in entry:
            continue
        k, v = entry.split("=", 1)
        out[k.strip()] = _parse_int(v)
    return out


def _parse_js_object(text: str, const_name: str) -> dict[str, int]:
    m = re.search(
        rf"export\s+const\s+{re.escape(const_name)}\s*=\s*Object\.freeze\(\{{([\s\S]*?)\}}\);",
        text,
    )
    if not m:
        raise ValueError(f"JS Object.freeze {const_name} not found")
    body = _strip_cpp_comments_and_strings(m.group(1))
    # Remove any spread IIFE block (...(() => { ... })()) before parsing key: value pairs.
    body = re.sub(r"\.\.\.\(\(\)\s*=>\s*\{[\s\S]*?\}\)\(\)", "", body)
    out: dict[str, int] = {}
    for km in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(0x[0-9A-Fa-f]+|\d+)\b", body):
        out[km.group(1)] = _parse_int(km.group(2))
    return out


def check_cross_language_contracts(root: Path) -> list[str]:
    errors: list[str] = []

    # 6a. avatar_vm opcodes.hpp <-> tools/avatar_dsl/opcodes.js
    cpp_path = root / "components/avatar_vm/include/avatar_vm/opcodes.hpp"
    js_path = root / "tools/avatar_dsl/opcodes.js"
    cpp_txt = cpp_path.read_text(encoding="utf-8")
    js_txt = js_path.read_text(encoding="utf-8")

    cpp_magic = re.search(r"kMagic\s*=\s*(0x[0-9A-Fa-f]+)", cpp_txt)
    js_magic = re.search(r"export\s+const\s+MAGIC\s*=\s*(0x[0-9A-Fa-f]+)", js_txt)
    if not cpp_magic or not js_magic or _parse_int(cpp_magic.group(1)) != _parse_int(js_magic.group(1)):
        errors.append("[contract-opcodes] MAGIC mismatch between opcodes.hpp and opcodes.js")

    cpp_ver = re.search(r"kVersion\s*=\s*(\d+)", cpp_txt)
    js_ver = re.search(r"export\s+const\s+VERSION\s*=\s*(\d+)", js_txt)
    if not cpp_ver or not js_ver or _parse_int(cpp_ver.group(1)) != _parse_int(js_ver.group(1)):
        errors.append("[contract-opcodes] VERSION mismatch between opcodes.hpp and opcodes.js")

    try:
        cpp_op = _parse_cpp_enum(cpp_txt, "Op")
        js_op = _parse_js_object(js_txt, "Op")
        if cpp_op != js_op:
            errors.append(
                f"[contract-opcodes] Op mismatch: cpp-only={set(cpp_op)-set(js_op)} "
                f"js-only={set(js_op)-set(cpp_op)}"
            )

        cpp_ct = _parse_cpp_enum(cpp_txt, "ConstTag")
        js_ct = _parse_js_object(js_txt, "ConstTag")
        if cpp_ct != js_ct:
            errors.append(f"[contract-opcodes] ConstTag mismatch: cpp={cpp_ct} js={js_ct}")

        cpp_var_raw = _parse_cpp_enum(cpp_txt, "Var")
        ring_base = cpp_var_raw.pop("RingBase", None)
        cpp_var = {_pascal_to_snake(k): v for k, v in cpp_var_raw.items()}
        js_var = _parse_js_object(js_txt, "Var")
        if cpp_var != js_var:
            errors.append(
                f"[contract-opcodes] Var mismatch: cpp-only={set(cpp_var)-set(js_var)} "
                f"js-only={set(js_var)-set(cpp_var)}"
            )
        js_ring_start = re.search(r"let\s+id\s*=\s*(0x[0-9A-Fa-f]+|\d+)\s*;", js_txt)
        if ring_base is None or not js_ring_start or ring_base != _parse_int(js_ring_start.group(1)):
            errors.append("[contract-opcodes] RingBase mismatch between opcodes.hpp and opcodes.js")

        cpp_expr = {k.upper(): v for k, v in _parse_cpp_enum(cpp_txt, "ExprValue").items()}
        js_sym = _parse_js_object(js_txt, "SymbolicConsts")
        js_expr = {k: v for k, v in js_sym.items() if k not in {"IDLE", "true", "false"}}
        if cpp_expr != js_expr:
            errors.append(
                f"[contract-opcodes] ExprValue mismatch: cpp-only={set(cpp_expr)-set(js_expr)} "
                f"js-only={set(js_expr)-set(cpp_expr)}"
            )
    except ValueError as exc:
        errors.append(f"[contract-opcodes] parse failure: {exc}")

    # 6b. XiaoZhi head wire range parity: control_dispatch.hpp <-> esp32_client.py
    disp_txt = (root / "components/conversation/include/conversation/control_dispatch.hpp").read_text(
        encoding="utf-8"
    )
    esp32_txt = (root / "gateway/stackchan_mcp/esp32_client.py").read_text(encoding="utf-8")

    cpp_bounds: dict[str, float] = {}
    for name in (
        "kHeadYawMinDeg",
        "kHeadYawMaxDeg",
        "kHeadPitchMinDeg",
        "kHeadPitchMaxDeg",
        "kHeadSpeedMin",
        "kHeadSpeedMax",
    ):
        m = re.search(rf"{name}\s*=\s*([+-]?\d+(?:\.\d+)?)", disp_txt)
        if not m:
            errors.append(f"[contract-head] {name} missing in control_dispatch.hpp")
        else:
            cpp_bounds[name] = float(m.group(1))

    m_head = re.search(r"async def send_head\([\s\S]*?return \{", esp32_txt)
    if not m_head:
        errors.append("[contract-head] send_head() not found in esp32_client.py")
    elif len(cpp_bounds) == 6:
        head_body = m_head.group(0)
        for field, min_key, max_key in (
            ("yaw", "kHeadYawMinDeg", "kHeadYawMaxDeg"),
            ("pitch", "kHeadPitchMinDeg", "kHeadPitchMaxDeg"),
            ("speed", "kHeadSpeedMin", "kHeadSpeedMax"),
        ):
            mf = re.search(
                rf'"{field}"\s*:\s*max\(\s*([+-]?\d+)\s*,\s*min\(\s*([+-]?\d+)\s*,',
                head_body,
            )
            if not mf:
                errors.append(f"[contract-head] clamp for '{field}' not found in esp32_client.py send_head")
                continue
            py_min, py_max = float(mf.group(1)), float(mf.group(2))
            if py_min != cpp_bounds[min_key] or py_max != cpp_bounds[max_key]:
                errors.append(
                    f"[contract-head] '{field}' range mismatch: "
                    f"C++=[{cpp_bounds[min_key]}, {cpp_bounds[max_key]}] vs Python=[{py_min}, {py_max}]"
                )

    return errors


# --- Check 7: ESP-IDF v5.5 pin & local Markdown link integrity --------------


def check_idf_version_and_links(root: Path) -> list[str]:
    errors: list[str] = []

    makefile_txt = (root / "Makefile").read_text(encoding="utf-8")
    if not re.search(r"espressif/idf:v5\.5\.\d+", makefile_txt):
        errors.append("[idf-pin] Makefile must pin DOCKER_IMAGE to espressif/idf:v5.5.*")

    release_yml = (root / ".github/workflows/release.yml").read_text(encoding="utf-8")
    if not re.search(r"espressif/idf:v5\.5\.\d+", release_yml):
        errors.append("[idf-pin] .github/workflows/release.yml must pin container image to espressif/idf:v5.5.*")

    link_re = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")

    for rel in _git_ls_files(root):
        if not rel.endswith(".md"):
            continue
        path = root / rel
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        # Skip fenced code blocks.
        in_fence = False
        for lineno, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith("```"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            for m in link_re.finditer(line):
                target = m.group(1).strip().split()[0]
                if not target or target.startswith(("#", "http://", "https://", "mailto:", "file:")):
                    continue
                target_path = target.split("#", 1)[0].split("?", 1)[0]
                if not target_path:
                    continue
                resolved = (path.parent / target_path).resolve()
                try:
                    resolved.relative_to(root.resolve())
                except ValueError:
                    errors.append(f"[md-link] {rel}:{lineno}: link escapes repo root: '{target}'")
                    continue
                if not resolved.exists():
                    errors.append(f"[md-link] {rel}:{lineno}: broken relative link '{target}'")

    return errors


# --- Check 8: Gateway layer boundary guard ----------------------------------


def check_layer_boundaries(root: Path) -> list[str]:
    """Forbid generic HTTP/status modules from importing provider implementations."""
    errors: list[str] = []
    forbidden_modules = {
        "gbot_voice_proxy",
        "gemini_voice_proxy",
        "gbot_voice_bridge",
        "gemini_live_bridge",
    }
    guarded_files = (
        "gateway/stackchan_mcp/capture_server.py",
        "gateway/stackchan_mcp/debug_status.py",
    )

    for rel in guarded_files:
        path = root / rel
        if not path.is_file():
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    leaf = alias.name.rsplit(".", 1)[-1]
                    if leaf in forbidden_modules:
                        errors.append(
                            f"[layer-boundary] {rel}:{node.lineno}: forbidden import of provider module '{alias.name}'"
                        )
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                leaf = mod.rsplit(".", 1)[-1]
                if leaf in forbidden_modules:
                    errors.append(
                        f"[layer-boundary] {rel}:{node.lineno}: forbidden import from provider module '{mod}'"
                    )
                for alias in node.names:
                    if alias.name in forbidden_modules:
                        errors.append(
                            f"[layer-boundary] {rel}:{node.lineno}: forbidden import of provider module '{alias.name}'"
                        )

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify groki-bot repository invariants.")
    parser.add_argument(
        "--diff-base",
        default=None,
        help="Optional git ref (e.g. origin/main) for diff-scoped SPDX/copyright checks.",
    )
    args = parser.parse_args()

    checks = [
        ("fork-safety", lambda: check_fork_safety(REPO_ROOT)),
        ("spdx-copyright", lambda: check_spdx_and_copyright(REPO_ROOT, args.diff_base)),
        ("cmake-cxx20", lambda: check_cmake_cxx20(REPO_ROOT)),
        ("firmware-discipline", lambda: check_firmware_discipline(REPO_ROOT)),
        ("ble-ota-chunk", lambda: check_ota_chunk_size(REPO_ROOT)),
        ("cross-language-contracts", lambda: check_cross_language_contracts(REPO_ROOT)),
        ("idf-pin-and-links", lambda: check_idf_version_and_links(REPO_ROOT)),
        ("layer-boundaries", lambda: check_layer_boundaries(REPO_ROOT)),
    ]

    all_errors: list[str] = []
    for name, fn in checks:
        errs = fn()
        status = "OK" if not errs else f"FAIL ({len(errs)})"
        print(f"check {name:26s}: {status}")
        all_errors.extend(errs)

    if all_errors:
        print("\nViolations:", file=sys.stderr)
        for err in all_errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print("\nAll repository invariant checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
