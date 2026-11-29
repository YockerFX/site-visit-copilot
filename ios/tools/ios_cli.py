"""Zero-Xcode CLI for building, testing, and running the SiteVisit iOS app.

Designed for both developers and AI coding agents:
  ./ios/cli doctor           Check Xcode, Simulator runtimes, and project health
  ./ios/cli sync             Regenerate SiteVisit.xcodeproj + scheme from disk
  ./ios/cli check            Fast offline validation (sync, lint, Swift parse, CLI tests)
  ./ios/cli build            Sync + xcodebuild for Simulator
  ./ios/cli test             Sync + run XCTest suite on Simulator
  ./ios/cli run              Sync + build + boot Simulator + install + launch (+ optional screenshot)
  ./ios/cli sim ...          Simulator helpers (list, boot, screenshot, logs, reset)
  ./ios/cli device ...       Physical iPhone helpers (list, run)
  ./ios/cli clean            Remove local .build artifacts
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import platform
import plistlib
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tools.pbxproj_sync import (
    RESOURCE_SUFFIXES,
    load_config,
    sync_project,
    verify_project,
)

IOS_DIR = Path(__file__).resolve().parent.parent
BUILD_DIR = IOS_DIR / ".build"
DERIVED_DATA_DIR = BUILD_DIR / "DerivedData"
LOGS_DIR = BUILD_DIR / "logs"
SCREENSHOTS_DIR = BUILD_DIR / "screenshots"


def _resolve_executable(cmd0: str) -> str:
    if Path(cmd0).is_absolute():
        return cmd0
    resolved = shutil.which(cmd0)
    if not resolved:
        raise FileNotFoundError(f"Required tool not found on PATH: {cmd0}")
    return resolved


def _exec(
    cmd: list[str],
    *,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
    check: bool = False,
    capture: bool = False,
    merge_stderr: bool = False,
) -> subprocess.CompletedProcess[str]:
    argv = [_resolve_executable(cmd[0]), *cmd[1:]]
    kwargs: dict[str, Any] = {
        "env": env,
        "cwd": str(cwd) if cwd else None,
        "text": True,
    }
    if merge_stderr:
        kwargs["stdout"] = subprocess.PIPE
        kwargs["stderr"] = subprocess.STDOUT
    elif capture:
        kwargs["capture_output"] = True
    return subprocess.run(argv, check=check, **kwargs)  # noqa: S603 - resolved local developer tool, shell=False


@dataclass
class SimulatorDevice:
    udid: str
    name: str
    runtime: str
    ios_version: tuple[int, ...]
    state: str
    is_available: bool


def _parse_runtime_version(runtime_id: str) -> tuple[int, ...]:
    match = re.search(r"iOS-(\d+(?:-\d+)*)$", runtime_id)
    if not match:
        return (0,)
    return tuple(int(part) for part in match.group(1).split("-"))


def _runtime_label(runtime_id: str) -> str:
    ver = _parse_runtime_version(runtime_id)
    if ver == (0,):
        return runtime_id.rsplit(".", 1)[-1]
    return "iOS " + ".".join(str(x) for x in ver)


def _iphone_sort_key(dev: SimulatorDevice) -> tuple[Any, ...]:
    """Rank iPhone simulators: higher iOS version, newer Pro/standard models over SE/mini."""
    is_se_or_mini = any(tag in dev.name.lower() for tag in ("se", "mini"))
    nums = [int(n) for n in re.findall(r"\d+", dev.name)]
    model_num = nums[0] if nums else 0
    is_pro = "pro" in dev.name.lower() and "max" not in dev.name.lower()
    return (
        dev.ios_version,
        not is_se_or_mini,
        model_num,
        is_pro,
        dev.name,
    )


def parse_simulators(devices_payload: dict[str, Any]) -> list[SimulatorDevice]:
    devices: list[SimulatorDevice] = []
    for runtime_id, raw_list in (devices_payload.get("devices") or {}).items():
        if "SimRuntime.iOS" not in runtime_id:
            continue
        ios_ver = _parse_runtime_version(runtime_id)
        for item in raw_list:
            name = item.get("name", "")
            if "iPhone" not in name:
                continue
            if not item.get("isAvailable", False):
                continue
            devices.append(
                SimulatorDevice(
                    udid=item["udid"],
                    name=name,
                    runtime=_runtime_label(runtime_id),
                    ios_version=ios_ver,
                    state=item.get("state", "Shutdown"),
                    is_available=True,
                )
            )
    return devices


def pick_simulator(
    devices: list[SimulatorDevice],
    preferred: str | None = None,
) -> SimulatorDevice | None:
    if not devices:
        return None

    query = (preferred or os.environ.get("IOS_SIMULATOR") or "").strip()
    if query:
        q_lower = query.lower()
        exact_udid = [d for d in devices if d.udid.lower() == q_lower]
        if exact_udid:
            return exact_udid[0]
        exact_name = [d for d in devices if d.name.lower() == q_lower]
        if exact_name:
            return max(exact_name, key=_iphone_sort_key)
        partial = [d for d in devices if q_lower in d.name.lower()]
        if partial:
            return max(partial, key=_iphone_sort_key)
        return None

    booted = [d for d in devices if d.state == "Booted"]
    if booted:
        return max(booted, key=_iphone_sort_key)

    return max(devices, key=_iphone_sort_key)


def resolve_developer_dir() -> tuple[str | None, str]:
    """Return (developer_dir_for_xcode, note). None means full Xcode.app is not installed."""
    env_dir = os.environ.get("DEVELOPER_DIR")
    if env_dir and (Path(env_dir) / "usr/bin/xcodebuild").exists():
        return env_dir, f"from DEVELOPER_DIR ({env_dir})"

    selected = _exec(["xcode-select", "-p"], capture=True)
    active = selected.stdout.strip() if selected.returncode == 0 else ""
    if active and ".app/Contents/Developer" in active and (Path(active) / "usr/bin/xcodebuild").exists():
        return active, f"active xcode-select ({active})"

    candidates = sorted(
        glob.glob("/Applications/Xcode*.app/Contents/Developer")
        + glob.glob(str(Path.home() / "Applications/Xcode*.app/Contents/Developer")),
        reverse=True,
    )
    for cand in candidates:
        if (Path(cand) / "usr/bin/xcodebuild").exists():
            return cand, f"auto-detected at {cand} (xcode-select currently points to {active or 'none'})"

    return None, f"no Xcode.app found (active developer dir: {active or 'none'})"


def xcode_env(developer_dir: str | None) -> dict[str, str]:
    env = os.environ.copy()
    if developer_dir:
        env["DEVELOPER_DIR"] = developer_dir
    return env


def require_xcode() -> str:
    dev_dir, note = resolve_developer_dir()
    if not dev_dir:
        print("ERROR: Full Xcode.app is required for iOS compilation and Simulator execution.", file=sys.stderr)
        print(f"       {note}", file=sys.stderr)
        print(file=sys.stderr)
        print("How to install Xcode without opening its UI afterwards:", file=sys.stderr)
        print("  1. Install Xcode from the Mac App Store, OR install via xcodes:", file=sys.stderr)
        print("       brew install xcodesorg/made/xcodes aria2 && xcodes install --latest --experimental-unxip", file=sys.stderr)
        print("  2. Point developer tools to Xcode and accept the license:", file=sys.stderr)
        print("       sudo xcode-select -s /Applications/Xcode.app/Contents/Developer", file=sys.stderr)
        print("       sudo xcodebuild -license accept", file=sys.stderr)
        print("       xcodebuild -runFirstLaunch", file=sys.stderr)
        print("  3. Ensure an iOS Simulator runtime is installed:", file=sys.stderr)
        print("       xcodebuild -downloadPlatform iOS", file=sys.stderr)
        print("  4. Re-run: ./ios/cli doctor && ./ios/cli run", file=sys.stderr)
        raise SystemExit(1)
    return dev_dir


def list_simulators(dev_dir: str) -> list[SimulatorDevice]:
    proc = _exec(
        ["xcrun", "simctl", "list", "devices", "available", "--json"],
        env=xcode_env(dev_dir),
        capture=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip() or "simctl list failed")
    return parse_simulators(json.loads(proc.stdout))


def get_ios_simulator_sdk_version(dev_dir: str) -> str | None:
    proc = _exec(
        ["xcodebuild", "-version", "-sdk", "iphonesimulator", "SDKVersion"],
        env=xcode_env(dev_dir),
        capture=True,
    )
    ver = proc.stdout.strip()
    return ver if proc.returncode == 0 and ver else None


def list_ios_runtime_versions(dev_dir: str) -> list[str]:
    proc = _exec(
        ["xcrun", "simctl", "list", "runtimes", "--json"],
        env=xcode_env(dev_dir),
        capture=True,
    )
    if proc.returncode != 0:
        return []
    payload = json.loads(proc.stdout)
    versions: list[str] = []
    for item in payload.get("runtimes") or []:
        if item.get("platform") == "iOS" and item.get("isAvailable", False):
            ver = str(item.get("version") or "").strip()
            if ver:
                versions.append(ver)
    return versions


def has_matching_ios_runtime(sdk_version: str | None, runtime_versions: list[str]) -> bool:
    if not sdk_version:
        return bool(runtime_versions)
    sdk_parts = sdk_version.split(".")[:2]
    return any(rt.split(".")[:2] == sdk_parts for rt in runtime_versions)


def resolve_engine_mode(
    requested: str,
    sdk_version: str | None,
    runtime_versions: list[str],
) -> tuple[str, str]:
    if requested in {"xcodebuild", "direct"}:
        return requested, f"explicit --engine {requested}"
    if has_matching_ios_runtime(sdk_version, runtime_versions):
        return "xcodebuild", f"matched SDK iOS {sdk_version}"
    installed = ", ".join(runtime_versions) if runtime_versions else "none"
    return (
        "direct",
        f"SDK iOS {sdk_version} runtime not installed (available: {installed}); using direct swiftc/xctest on existing simulators",
    )


def format_direct_xctest_filter(test_target: str, only_arg: str) -> str:
    cleaned = only_arg.strip()
    if cleaned.startswith(f"{test_target}/"):
        cleaned = cleaned[len(test_target) + 1 :]
    if cleaned.startswith(f"{test_target}."):
        return cleaned
    return f"{test_target}.{cleaned}"


def resolve_app_bundle_id(config: dict[str, Any], configuration: str = "Debug") -> str:
    if configuration == "Debug" and config.get("dev_bundle_id"):
        return str(config["dev_bundle_id"])
    return str(config["bundle_id"])


def resolve_app_display_name(config: dict[str, Any], configuration: str = "Debug") -> str:
    if configuration == "Debug" and config.get("dev_display_name"):
        return str(config["dev_display_name"])
    return str(config["display_name"])


def build_app_info_plist(
    config: dict[str, Any],
    *,
    configuration: str = "Debug",
    ios_dir: Path | None = None,
) -> dict[str, Any]:
    plist: dict[str, Any] = {
        "CFBundleDevelopmentRegion": "en",
        "CFBundleDisplayName": resolve_app_display_name(config, configuration),
        "CFBundleExecutable": config["app_target"],
        "CFBundleIdentifier": resolve_app_bundle_id(config, configuration),
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": config["app_target"],
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": str(config["marketing_version"]),
        "CFBundleVersion": str(config["current_project_version"]),
        "LSRequiresIPhoneOS": True,
        "MinimumOSVersion": str(config["deployment_target"]),
        "UIDeviceFamily": [1, 2],
        "UILaunchScreen": {},
        "UIApplicationSceneManifest": {"UIApplicationSupportsMultipleScenes": True},
        "UISupportedInterfaceOrientations": [
            "UIInterfaceOrientationPortrait",
            "UIInterfaceOrientationLandscapeLeft",
            "UIInterfaceOrientationLandscapeRight",
        ],
    }
    base_dir = ios_dir or IOS_DIR
    custom_plist = base_dir / config["app_target"] / "Info.plist"
    if custom_plist.is_file():
        with custom_plist.open("rb") as fh:
            custom_data = plistlib.load(fh)
        if isinstance(custom_data, dict):
            plist.update(custom_data)
    for raw_key, value in (config.get("info_plist_keys") or {}).items():
        key = raw_key.removeprefix("INFOPLIST_KEY_")
        plist[key] = value if isinstance(value, bool) else str(value)
    return plist


def _sim_platform_dir(dev_dir: str) -> Path:
    return Path(dev_dir) / "Platforms" / "iPhoneSimulator.platform"


def _sim_sdk_dir(dev_dir: str) -> Path:
    return _sim_platform_dir(dev_dir) / "Developer" / "SDKs" / "iPhoneSimulator.sdk"


def _sim_target_triple(config: dict[str, Any]) -> str:
    arch = "arm64" if platform.machine() == "arm64" else "x86_64"
    return f"{arch}-apple-ios{config['deployment_target']}-simulator"


def _target_swift_files(target_name: str) -> list[Path]:
    target_dir = IOS_DIR / target_name
    if not target_dir.is_dir():
        return []
    return sorted(
        p
        for p in target_dir.rglob("*.swift")
        if not any(part.startswith(".") for part in p.relative_to(IOS_DIR).parts)
    )


def _copy_loose_resources(src_dir: Path, dst_bundle: Path) -> None:
    skip_dirs = {".xcassets", ".bundle", ".lproj", ".framework"}
    for path in sorted(src_dir.rglob("*")):
        rel_parts = path.relative_to(src_dir).parts
        if any(part.startswith(".") or Path(part).suffix.lower() in skip_dirs for part in rel_parts):
            continue
        if path.is_file() and path.suffix.lower() in RESOURCE_SUFFIXES and path.suffix.lower() != ".xcassets":
            shutil.copy2(path, dst_bundle / path.name)


def _direct_build_app(
    dev_dir: str,
    config: dict[str, Any],
    configuration: str,
    verbose: bool,
) -> tuple[int, str, Path, Path]:
    """Compile and package SiteVisit.app directly with swiftc for existing iOS simulators."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOGS_DIR / "build.log"

    sdk = _sim_sdk_dir(dev_dir)
    app_target = config["app_target"]
    swift_files = _target_swift_files(app_target)
    if not swift_files:
        msg = f"No Swift files found under {IOS_DIR / app_target}"
        log_path.write_text(msg, encoding="utf-8")
        return 1, msg, log_path, Path()

    app_path = (
        DERIVED_DATA_DIR
        / "Build"
        / "Products"
        / f"{configuration}-iphonesimulator"
        / f"{app_target}.app"
    )
    if app_path.exists():
        shutil.rmtree(app_path)
    app_path.mkdir(parents=True, exist_ok=True)

    opt_flags = ["-Onone", "-g", "-DDEBUG", "-DDEV_BUILD"] if configuration == "Debug" else ["-O"]
    cmd = [
        "xcrun",
        "--sdk",
        "iphonesimulator",
        "swiftc",
        "-sdk",
        str(sdk),
        "-target",
        _sim_target_triple(config),
        "-parse-as-library",
        "-module-name",
        app_target,
        *opt_flags,
        "-o",
        str(app_path / app_target),
        *(str(p) for p in swift_files),
    ]
    proc = _exec(cmd, cwd=IOS_DIR, env=xcode_env(dev_dir), merge_stderr=True)
    output = proc.stdout
    log_path.write_text(output, encoding="utf-8")
    if verbose and output:
        print(output, end="")
    if proc.returncode != 0:
        return proc.returncode, output, log_path, app_path

    with (app_path / "Info.plist").open("wb") as fh:
        plistlib.dump(build_app_info_plist(config, configuration=configuration), fh)

    _copy_loose_resources(IOS_DIR / app_target, app_path)

    sign = _exec(["codesign", "--force", "--sign", "-", str(app_path)], merge_stderr=True)
    if sign.returncode != 0:
        output = output + "\n" + sign.stdout
        log_path.write_text(output, encoding="utf-8")
        return sign.returncode, output, log_path, app_path

    return 0, output, log_path, app_path


def _direct_test(
    dev_dir: str,
    config: dict[str, Any],
    device: SimulatorDevice,
    only_arg: str | None,
    verbose: bool,
) -> tuple[int, str, Path]:
    """Compile testable app module + XCTest bundle and run directly via simctl spawn xctest."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOGS_DIR / "test.log"

    plat = _sim_platform_dir(dev_dir)
    sdk = _sim_sdk_dir(dev_dir)
    app_target = config["app_target"]
    test_target = config["test_target"]
    triple = _sim_target_triple(config)

    app_files = _target_swift_files(app_target)
    test_files = _target_swift_files(test_target)
    if not test_files:
        msg = f"No test files found under {IOS_DIR / test_target}"
        log_path.write_text(msg, encoding="utf-8")
        return 1, msg, log_path

    out_dir = BUILD_DIR / "direct-tests"
    mod_dir = out_dir / "mod"
    bundle_dir = out_dir / f"{test_target}.xctest"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    mod_dir.mkdir(parents=True, exist_ok=True)
    bundle_dir.mkdir(parents=True, exist_ok=True)

    env = xcode_env(dev_dir)
    dylib_path = mod_dir / f"lib{app_target}.dylib"
    mod_path = mod_dir / f"{app_target}.swiftmodule"

    # 1. Build app sources as a testable dylib + Swift module
    app_cmd = [
        "xcrun",
        "--sdk",
        "iphonesimulator",
        "swiftc",
        "-sdk",
        str(sdk),
        "-target",
        triple,
        "-enable-testing",
        "-parse-as-library",
        "-DDEBUG",
        "-DDEV_BUILD",
        "-emit-module",
        "-emit-module-path",
        str(mod_path),
        "-emit-library",
        "-module-name",
        app_target,
        "-Xlinker",
        "-install_name",
        "-Xlinker",
        f"@rpath/lib{app_target}.dylib",
        "-o",
        str(dylib_path),
        *(str(p) for p in app_files),
    ]
    p1 = _exec(app_cmd, cwd=IOS_DIR, env=env, merge_stderr=True)
    if p1.returncode != 0:
        log_path.write_text(p1.stdout, encoding="utf-8")
        return p1.returncode, p1.stdout, log_path

    # 2. Build XCTest Mach-O bundle linking lib<AppTarget>.dylib + XCTest
    dev_frameworks = plat / "Developer" / "Library" / "Frameworks"
    dev_priv_frameworks = plat / "Developer" / "Library" / "PrivateFrameworks"
    dev_usr_lib = plat / "Developer" / "usr" / "lib"

    test_cmd = [
        "xcrun",
        "--sdk",
        "iphonesimulator",
        "swiftc",
        "-sdk",
        str(sdk),
        "-target",
        triple,
        "-parse-as-library",
        "-DDEBUG",
        "-module-name",
        test_target,
        "-I",
        str(mod_dir),
        "-L",
        str(mod_dir),
        f"-l{app_target}",
        "-F",
        str(dev_frameworks),
        "-F",
        str(dev_priv_frameworks),
        "-I",
        str(dev_usr_lib),
        "-L",
        str(dev_usr_lib),
        "-framework",
        "XCTest",
        "-Xlinker",
        "-bundle",
        "-Xlinker",
        "-rpath",
        "-Xlinker",
        str(mod_dir),
        "-Xlinker",
        "-rpath",
        "-Xlinker",
        str(dev_frameworks),
        "-Xlinker",
        "-rpath",
        "-Xlinker",
        str(dev_priv_frameworks),
        "-Xlinker",
        "-rpath",
        "-Xlinker",
        str(dev_usr_lib),
        "-o",
        str(bundle_dir / test_target),
        *(str(p) for p in test_files),
    ]
    p2 = _exec(test_cmd, cwd=IOS_DIR, env=env, merge_stderr=True)
    if p2.returncode != 0:
        combined = p1.stdout + p2.stdout
        log_path.write_text(combined, encoding="utf-8")
        return p2.returncode, combined, log_path

    with (bundle_dir / "Info.plist").open("wb") as fh:
        plistlib.dump(
            {
                "CFBundleExecutable": test_target,
                "CFBundleIdentifier": config["test_bundle_id"],
                "CFBundlePackageType": "BNDL",
                "CFBundleVersion": str(config["current_project_version"]),
            },
            fh,
        )

    _copy_loose_resources(IOS_DIR / test_target, bundle_dir)

    for artifact in (dylib_path, bundle_dir):
        _exec(["codesign", "--force", "--sign", "-", str(artifact)], check=True, merge_stderr=True)

    # 3. Execute XCTest bundle inside the booted iOS Simulator
    spawn_env = env.copy()
    spawn_env["SIMCTL_CHILD_DYLD_FRAMEWORK_PATH"] = f"{dev_frameworks}:{dev_priv_frameworks}"
    spawn_env["SIMCTL_CHILD_DYLD_LIBRARY_PATH"] = f"{mod_dir}:{dev_usr_lib}"

    xctest_bin = plat / "Developer" / "Library" / "Xcode" / "Agents" / "xctest"
    run_cmd = ["xcrun", "simctl", "spawn", device.udid, str(xctest_bin)]
    if only_arg:
        run_cmd.extend(["-XCTest", format_direct_xctest_filter(test_target, only_arg)])
    run_cmd.append(str(bundle_dir))

    p3 = _exec(run_cmd, cwd=IOS_DIR, env=spawn_env, merge_stderr=True)
    combined_out = p3.stdout
    log_path.write_text(combined_out, encoding="utf-8")
    if verbose and combined_out:
        print(combined_out, end="")
    return p3.returncode, combined_out, log_path


def _print_diagnostic_tail(log_text: str, log_path: Path) -> None:
    lines = log_text.splitlines()
    interesting = [
        line
        for line in lines
        if any(
            token in line
            for token in (
                "error:",
                "fatal error:",
                "BUILD FAILED",
                "TEST FAILED",
                "Test Case",
                "Executed ",
                "xcodebuild: error:",
            )
        )
    ]
    if interesting:
        print("\n".join(interesting[-40:]))
    else:
        print("\n".join(lines[-40:]))
    print(f"\nFull log: {log_path}")


def _run_xcodebuild(
    dev_dir: str,
    args: list[str],
    log_name: str,
    verbose: bool = False,
) -> tuple[int, str, Path]:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOGS_DIR / log_name
    cmd = ["xcodebuild", *args]
    if verbose:
        argv = [_resolve_executable(cmd[0]), *cmd[1:]]
        proc = subprocess.Popen(  # noqa: S603 - resolved local xcodebuild binary, shell=False
            argv,
            cwd=str(IOS_DIR),
            env=xcode_env(dev_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        captured: list[str] = []
        if proc.stdout is not None:
            for line in proc.stdout:
                sys.stdout.write(line)
                captured.append(line)
        code = proc.wait()
        output = "".join(captured)
    else:
        res = _exec(cmd, cwd=IOS_DIR, env=xcode_env(dev_dir), merge_stderr=True)
        code = res.returncode
        output = res.stdout

    log_path.write_text(output, encoding="utf-8")
    return code, output, log_path


def _ensure_synced(no_sync: bool) -> None:
    if no_sync:
        return
    ok, messages = sync_project(IOS_DIR, check_only=False)
    if not ok:
        raise RuntimeError("; ".join(messages))
    for msg in messages:
        if msg.startswith("updated "):
            print(f"[sync] {msg}")


def _boot_simulator(dev_dir: str, device: SimulatorDevice, open_gui: bool) -> None:
    env = xcode_env(dev_dir)
    if device.state != "Booted":
        print(f"[sim] Booting {device.name} ({device.runtime}, {device.udid})...")
        boot = _exec(["xcrun", "simctl", "boot", device.udid], env=env, capture=True)
        if boot.returncode != 0 and "Unable to boot device in current state: Booted" not in boot.stderr:
            raise RuntimeError(boot.stderr.strip() or "Failed to boot simulator")

    _exec(["xcrun", "simctl", "bootstatus", device.udid, "-b"], env=env, check=True)
    if open_gui:
        _exec(
            ["open", "-a", "Simulator", "--args", "-CurrentDeviceUDID", device.udid],
            env=env,
        )


def _swift_files(ios_dir: Path, config: dict[str, Any]) -> list[Path]:
    files: list[Path] = []
    folders = [config["app_target"], config["test_target"]]
    if config.get("ui_test_target"):
        folders.append(config["ui_test_target"])
    for folder in folders:
        target_dir = ios_dir / folder
        if target_dir.is_dir():
            files.extend(sorted(target_dir.rglob("*.swift")))
    return files


# ---- Subcommands ----


def cmd_doctor(args: argparse.Namespace) -> int:
    checks: list[dict[str, Any]] = []

    def add(name: str, status: str, detail: str) -> None:
        checks.append({"check": name, "status": status, "detail": detail})

    dev_dir, dev_note = resolve_developer_dir()
    if dev_dir:
        ver = _exec(["xcodebuild", "-version"], env=xcode_env(dev_dir), capture=True)
        ver_line = " / ".join(line.strip() for line in ver.stdout.splitlines() if line.strip())
        add("xcode", "OK", f"{ver_line} ({dev_note})")
    else:
        add("xcode", "MISSING", dev_note)

    if dev_dir:
        try:
            sdk_ver = get_ios_simulator_sdk_version(dev_dir)
            rt_vers = list_ios_runtime_versions(dev_dir)
            engine, engine_note = resolve_engine_mode("auto", sdk_ver, rt_vers)
            if engine == "xcodebuild":
                add(
                    "ios_runtime",
                    "OK",
                    f"SDK iOS {sdk_ver} matched (installed runtimes: {', '.join(rt_vers)})",
                )
            else:
                add("ios_runtime", "INFO", engine_note)

            sims = list_simulators(dev_dir)
            if sims:
                best = pick_simulator(sims)
                add(
                    "ios_simulator",
                    "OK",
                    f"{len(sims)} available iPhones (default: {best.name} / {best.runtime})" if best else f"{len(sims)} available",
                )
                add("build_engine", "OK", f"{engine} ({engine_note})")
            else:
                add(
                    "ios_simulator",
                    "MISSING",
                    "No available iPhone simulators. Run: ./ios/cli setup",
                )
                add("build_engine", "MISSING", "No available iPhone simulators")
        except (OSError, RuntimeError, json.JSONDecodeError) as exc:
            add("ios_runtime", "MISSING", str(exc))
            add("ios_simulator", "MISSING", str(exc))
            add("build_engine", "MISSING", str(exc))
    else:
        add("ios_runtime", "SKIPPED", "Requires Xcode.app")
        add("ios_simulator", "SKIPPED", "Requires Xcode.app")
        add("build_engine", "SKIPPED", "Requires Xcode.app")

    swift_bin = shutil.which("swiftc")
    if swift_bin:
        sver = _exec([swift_bin, "--version"], capture=True)
        add("swiftc", "OK", sver.stdout.splitlines()[0].strip())
    else:
        add("swiftc", "MISSING", "swiftc not found")

    in_sync, sync_msgs = sync_project(IOS_DIR, check_only=True)
    add("project_sync", "OK" if in_sync else "WARN", "; ".join(sync_msgs))

    proj_errors = verify_project(IOS_DIR)
    add(
        "project_integrity",
        "OK" if not proj_errors else "FAIL",
        "valid pbxproj, xcscheme, and asset catalogs" if not proj_errors else "; ".join(proj_errors),
    )

    ready = all(
        c["status"] == "OK"
        for c in checks
        if c["check"] in {"xcode", "ios_simulator", "build_engine", "project_integrity"}
    )

    if args.json:
        print(json.dumps({"ready": ready, "checks": checks}, indent=2))
    else:
        for c in checks:
            print(f"[{c['status']:7}] {c['check']:18} {c['detail']}")
        if not dev_dir:
            print("\nNext step to enable iOS Simulator builds & runs:")
            print("  Install Xcode.app (App Store or `brew install xcodesorg/made/xcodes && xcodes install --latest`)")
            print("  Then run: sudo xcode-select -s /Applications/Xcode.app/Contents/Developer && xcodebuild -downloadPlatform iOS")

    return 0 if ready else 1


def cmd_sync(args: argparse.Namespace) -> int:
    ok, messages = sync_project(IOS_DIR, check_only=args.check)
    for msg in messages:
        print(msg)
    if not ok:
        return 1
    errors = verify_project(IOS_DIR)
    if errors:
        for err in errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1
    print("SiteVisit.xcodeproj verified OK.")
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    config = load_config(IOS_DIR)
    failed = False

    print("1/4 Checking project sync...")
    in_sync, msgs = sync_project(IOS_DIR, check_only=True)
    if not in_sync:
        failed = True
        for m in msgs:
            print(f"  FAIL: {m}")
    else:
        print("  OK")

    print("2/4 Verifying pbxproj, xcscheme, and assets...")
    errors = verify_project(IOS_DIR)
    if errors:
        failed = True
        for e in errors:
            print(f"  FAIL: {e}")
    else:
        print("  OK")

    print("3/4 Parsing all Swift source and test files...")
    swift_files = _swift_files(IOS_DIR, config)
    parse_proc = _exec(["swiftc", "-parse", *(str(p) for p in swift_files)], capture=True)
    if parse_proc.returncode != 0:
        failed = True
        print(parse_proc.stderr or parse_proc.stdout)
    else:
        print(f"  OK ({len(swift_files)} Swift files)")

    print("4/4 Running CLI unit tests...")
    test_proc = _exec(
        [sys.executable, "-m", "unittest", "discover", "-s", str(IOS_DIR / "tools"), "-p", "test_*.py"],
        cwd=IOS_DIR,
        capture=True,
    )
    if test_proc.returncode != 0:
        failed = True
        print(test_proc.stderr or test_proc.stdout)
    else:
        summary = [line for line in test_proc.stderr.splitlines() if line.startswith("Ran ") or line == "OK"]
        print("  " + " - ".join(summary))

    if failed:
        return 1

    if args.with_build:
        build_ns = argparse.Namespace(
            configuration="Debug",
            sim=None,
            generic=True,
            engine="auto",
            no_sync=True,
            verbose=args.verbose,
        )
        return cmd_build(build_ns)

    print("All offline checks passed.")
    return 0


def _resolve_build_destination(dev_dir: str, sim_arg: str | None, generic: bool) -> tuple[str, SimulatorDevice | None]:
    if generic:
        return "generic/platform=iOS Simulator", None
    sims = list_simulators(dev_dir)
    selected = pick_simulator(sims, sim_arg)
    if selected:
        return f"platform=iOS Simulator,id={selected.udid}", selected
    if sim_arg:
        raise RuntimeError(f"No available iPhone simulator matching '{sim_arg}'. Run `./ios/cli sim list`.")
    return "generic/platform=iOS Simulator", None


def cmd_build(args: argparse.Namespace) -> int:
    dev_dir = require_xcode()
    config = load_config(IOS_DIR)
    _ensure_synced(args.no_sync)

    sdk_ver = get_ios_simulator_sdk_version(dev_dir)
    rt_vers = list_ios_runtime_versions(dev_dir)
    engine, engine_note = resolve_engine_mode(args.engine, sdk_ver, rt_vers)

    if engine == "direct":
        print(f"[build] Engine=direct ({engine_note})")
        print(f"[build] Target={config['app_target']} Config={args.configuration} Triple={_sim_target_triple(config)}")
        code, output, log_path, app_path = _direct_build_app(dev_dir, config, args.configuration, args.verbose)
        if code != 0:
            print("[build] FAILED")
            _print_diagnostic_tail(output, log_path)
            return code
        print(f"[build] SUCCEEDED -> {app_path}")
        return 0

    destination, sim = _resolve_build_destination(dev_dir, args.sim, args.generic)
    label = f"{sim.name} ({sim.runtime})" if sim else destination
    print(f"[build] Engine=xcodebuild Scheme={config['scheme_name']} Config={args.configuration} Dest={label}")

    code, output, log_path = _run_xcodebuild(
        dev_dir,
        [
            "-project",
            f"{config['project_name']}.xcodeproj",
            "-scheme",
            config["scheme_name"],
            "-configuration",
            args.configuration,
            "-destination",
            destination,
            "-derivedDataPath",
            str(DERIVED_DATA_DIR),
            "build",
        ],
        log_name="build.log",
        verbose=args.verbose,
    )
    if code != 0:
        print("[build] FAILED")
        _print_diagnostic_tail(output, log_path)
        return code

    app_path = (
        DERIVED_DATA_DIR
        / "Build"
        / "Products"
        / f"{args.configuration}-iphonesimulator"
        / f"{config['app_target']}.app"
    )
    print(f"[build] SUCCEEDED -> {app_path}")
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    dev_dir = require_xcode()
    config = load_config(IOS_DIR)
    _ensure_synced(args.no_sync)

    sims = list_simulators(dev_dir)
    device = pick_simulator(sims, args.sim)
    if not device:
        print("ERROR: No available iPhone simulator found. Run `./ios/cli setup`.", file=sys.stderr)
        return 1

    sdk_ver = get_ios_simulator_sdk_version(dev_dir)
    rt_vers = list_ios_runtime_versions(dev_dir)
    engine, engine_note = resolve_engine_mode(args.engine, sdk_ver, rt_vers)

    _boot_simulator(dev_dir, device, open_gui=False)
    print(f"[test] Engine={engine} Target={config['test_target']} Sim={device.name} ({device.runtime})")
    if engine == "direct":
        print(f"[test] Note: {engine_note}")
        code, output, log_path = _direct_test(dev_dir, config, device, args.only, args.verbose)
    else:
        xb_args = [
            "-project",
            f"{config['project_name']}.xcodeproj",
            "-scheme",
            config["scheme_name"],
            "-destination",
            f"platform=iOS Simulator,id={device.udid}",
            "-derivedDataPath",
            str(DERIVED_DATA_DIR),
        ]
        if args.only:
            filter_spec = args.only if args.only.startswith(config["test_target"]) else f"{config['test_target']}/{args.only}"
            xb_args.append(f"-only-testing:{filter_spec}")
        xb_args.append("test")

        code, output, log_path = _run_xcodebuild(
            dev_dir,
            xb_args,
            log_name="test.log",
            verbose=args.verbose,
        )

    summary_lines = [
        line.strip()
        for line in output.splitlines()
        if any(k in line for k in ("Test Case", "Executed ", "TEST SUCCEEDED", "TEST FAILED"))
    ]
    if code != 0:
        print("[test] FAILED")
        _print_diagnostic_tail(output, log_path)
        return code

    for line in summary_lines[-20:]:
        print(f"  {line}")
    print("[test] SUCCEEDED")
    return 0


UI_TEST_PRIVACY_SERVICES = ("camera", "microphone", "photos")


def ui_test_filter(ui_target: str, only_arg: str | None) -> str:
    """Map `--only Foo` / `--only Foo/testBar` to an xcodebuild -only-testing spec."""
    if not only_arg:
        return ui_target
    cleaned = only_arg.strip()
    if cleaned.startswith(f"{ui_target}/"):
        return cleaned
    return f"{ui_target}/{cleaned}"


def _grant_ui_test_privacy(dev_dir: str, device: SimulatorDevice, bundle_id: str) -> None:
    env = xcode_env(dev_dir)
    for service in UI_TEST_PRIVACY_SERVICES:
        res = _exec(
            ["xcrun", "simctl", "privacy", device.udid, "grant", service, bundle_id],
            env=env,
            capture=True,
        )
        if res.returncode != 0:
            # Not fatal: the UI tests also install an interruption monitor for system alerts.
            print(f"[uitest] Note: privacy grant {service} failed: {(res.stderr or res.stdout).strip()}")


def cmd_uitest(args: argparse.Namespace) -> int:
    dev_dir = require_xcode()
    config = load_config(IOS_DIR)
    ui_target = config.get("ui_test_target")
    if not ui_target:
        print("ERROR: project.config.json has no ui_test_target.", file=sys.stderr)
        return 1
    _ensure_synced(args.no_sync)

    sims = list_simulators(dev_dir)
    device = pick_simulator(sims, args.sim)
    if not device:
        print("ERROR: No available iPhone simulator found. Run `./ios/cli setup`.", file=sys.stderr)
        return 1

    _boot_simulator(dev_dir, device, open_gui=False)
    _grant_ui_test_privacy(dev_dir, device, resolve_app_bundle_id(config, "Debug"))
    print(f"[uitest] Target={ui_target} Sim={device.name} ({device.runtime})")

    result_bundle = LOGS_DIR / "uitest.xcresult"
    if result_bundle.exists():
        shutil.rmtree(result_bundle)
    xb_args = [
        "-project",
        f"{config['project_name']}.xcodeproj",
        "-scheme",
        ui_target,
        "-destination",
        f"platform=iOS Simulator,id={device.udid}",
        "-derivedDataPath",
        str(DERIVED_DATA_DIR),
        "-resultBundlePath",
        str(result_bundle),
        "-parallel-testing-enabled",
        "NO",
        f"-only-testing:{ui_test_filter(ui_target, args.only)}",
        "test",
    ]
    code, output, log_path = _run_xcodebuild(dev_dir, xb_args, log_name="uitest.log", verbose=args.verbose)

    summary_lines = [
        line.strip()
        for line in output.splitlines()
        if any(k in line for k in ("Test Case", "Executed ", "TEST SUCCEEDED", "TEST FAILED"))
    ]
    if code != 0:
        print("[uitest] FAILED")
        _print_diagnostic_tail(output, log_path)
        print(f"Result bundle (screenshots): {result_bundle}")
        return code

    for line in summary_lines:
        print(f"  {line}")
    print(f"Result bundle (screenshots): {result_bundle}")
    print("[uitest] SUCCEEDED")
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    dev_dir = require_xcode()
    config = load_config(IOS_DIR)
    _ensure_synced(args.no_sync)

    sims = list_simulators(dev_dir)
    device = pick_simulator(sims, args.sim)
    if not device:
        print("ERROR: No available iPhone simulator found. Run `./ios/cli setup`.", file=sys.stderr)
        return 1

    print(f"[run] Target simulator: {device.name} ({device.runtime}, {device.udid})")
    build_code = cmd_build(
        argparse.Namespace(
            configuration="Debug",
            sim=device.udid,
            generic=False,
            engine=args.engine,
            no_sync=True,
            verbose=args.verbose,
        )
    )
    if build_code != 0:
        return build_code

    _boot_simulator(dev_dir, device, open_gui=not args.headless)

    app_path = (
        DERIVED_DATA_DIR
        / "Build"
        / "Products"
        / "Debug-iphonesimulator"
        / f"{config['app_target']}.app"
    )
    if not app_path.exists():
        print(f"ERROR: Expected built app bundle at {app_path}", file=sys.stderr)
        return 1

    env = xcode_env(dev_dir)
    bundle_id = resolve_app_bundle_id(config, "Debug")

    print(f"[run] Installing {app_path.name}...")
    _exec(["xcrun", "simctl", "install", device.udid, str(app_path)], env=env, check=True)

    # Terminate existing instance if running so launch starts cleanly
    _exec(["xcrun", "simctl", "terminate", device.udid, bundle_id], env=env, capture=True)

    launch_env = env.copy()
    for pair in getattr(args, "env", None) or []:
        if "=" not in pair:
            print(f"ERROR: Invalid --env value '{pair}'. Expected KEY=VALUE.", file=sys.stderr)
            return 1
        key, value = pair.split("=", 1)
        if not key.strip():
            print(f"ERROR: Empty key in --env value '{pair}'.", file=sys.stderr)
            return 1
        launch_env[f"SIMCTL_CHILD_{key.strip()}"] = value

    print(f"[run] Launching {bundle_id}...")
    launch = _exec(["xcrun", "simctl", "launch", device.udid, bundle_id], env=launch_env, capture=True, check=True)
    if launch.stdout.strip():
        print(f"[run] {launch.stdout.strip()}")

    if args.screenshot:
        time.sleep(args.delay)
        out_path = Path(args.screenshot)
        if not out_path.is_absolute():
            out_path = (IOS_DIR / out_path).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        _exec(["xcrun", "simctl", "io", device.udid, "screenshot", str(out_path)], env=env, check=True)
        print(f"[run] Screenshot saved: {out_path}")

    return 0


def cmd_sim(args: argparse.Namespace) -> int:
    dev_dir = require_xcode()
    config = load_config(IOS_DIR)
    env = xcode_env(dev_dir)
    sims = list_simulators(dev_dir)

    if args.sim_cmd == "list":
        if not sims:
            print("No available iPhone simulators found.")
            return 1
        for d in sorted(sims, key=_iphone_sort_key, reverse=True):
            marker = "*" if d.state == "Booted" else " "
            print(f"{marker} {d.name:28} {d.runtime:10} {d.state:10} {d.udid}")
        return 0

    device = pick_simulator(sims, getattr(args, "sim", None))
    if not device:
        print("ERROR: No matching available iPhone simulator found.", file=sys.stderr)
        return 1

    if args.sim_cmd == "boot":
        _boot_simulator(dev_dir, device, open_gui=not args.headless)
        print(f"Booted {device.name} ({device.udid})")
        return 0

    if args.sim_cmd == "screenshot":
        _boot_simulator(dev_dir, device, open_gui=False)
        out_path = Path(args.output) if args.output else (SCREENSHOTS_DIR / "latest.png")
        if not out_path.is_absolute():
            out_path = (IOS_DIR / out_path).resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        _exec(["xcrun", "simctl", "io", device.udid, "screenshot", str(out_path)], env=env, check=True)
        print(str(out_path))
        return 0

    if args.sim_cmd == "logs":
        proc = _exec(
            [
                "xcrun",
                "simctl",
                "spawn",
                device.udid,
                "log",
                "show",
                "--style",
                "compact",
                "--last",
                f"{args.seconds}s",
                "--predicate",
                f'process == "{config["app_target"]}"',
            ],
            env=env,
        )
        return proc.returncode

    if args.sim_cmd == "reset":
        for bid in dict.fromkeys([resolve_app_bundle_id(config, "Debug"), str(config["bundle_id"])]):
            _exec(["xcrun", "simctl", "uninstall", device.udid, bid], env=env)
            print(f"Uninstalled {bid} from {device.name} ({device.udid})")
        return 0

    return 1


def cmd_device(args: argparse.Namespace) -> int:
    dev_dir = require_xcode()
    config = load_config(IOS_DIR)
    env = xcode_env(dev_dir)

    if args.device_cmd == "list":
        proc = _exec(["xcrun", "devicectl", "list", "devices"], env=env)
        return proc.returncode

    if args.device_cmd == "run":
        team = args.team or os.environ.get("IOS_TEAM_ID")
        if not team:
            print("ERROR: Pass --team <APPLE_TEAM_ID> or set IOS_TEAM_ID.", file=sys.stderr)
            return 1
        _ensure_synced(args.no_sync)
        bundle_id = args.bundle_id or os.environ.get("IOS_BUNDLE_ID") or resolve_app_bundle_id(config, "Debug")
        dest = f"platform=iOS,id={args.udid}" if args.udid else "generic/platform=iOS"
        code, output, log_path = _run_xcodebuild(
            dev_dir,
            [
                "-project",
                f"{config['project_name']}.xcodeproj",
                "-scheme",
                config["scheme_name"],
                "-configuration",
                "Debug",
                "-destination",
                dest,
                "-derivedDataPath",
                str(DERIVED_DATA_DIR),
                "-allowProvisioningUpdates",
                f"DEVELOPMENT_TEAM={team}",
                f"PRODUCT_BUNDLE_IDENTIFIER={bundle_id}",
                "build",
            ],
            log_name="device-build.log",
            verbose=args.verbose,
        )
        if code != 0:
            print("[device] BUILD FAILED")
            _print_diagnostic_tail(output, log_path)
            return code

        if not args.udid:
            print("[device] Build succeeded. Pass --udid <DEVICE_ID> (from `./ios/cli device list`) to install and launch.")
            return 0

        app_path = (
            DERIVED_DATA_DIR
            / "Build"
            / "Products"
            / "Debug-iphoneos"
            / f"{config['app_target']}.app"
        )
        _exec(
            ["xcrun", "devicectl", "device", "install", "app", "--device", args.udid, str(app_path)],
            env=env,
            check=True,
        )
        _exec(
            ["xcrun", "devicectl", "device", "process", "launch", "--device", args.udid, bundle_id],
            env=env,
            check=True,
        )
        return 0

    return 1


def cmd_setup(args: argparse.Namespace) -> int:
    dev_dir = require_xcode()
    arch_variant = "universal" if args.universal else ("arm64" if platform.machine() == "arm64" else "universal")
    print(f"[setup] Downloading iOS Simulator runtime ({arch_variant}) using {dev_dir}...")
    proc = _exec(
        ["xcodebuild", "-downloadPlatform", "iOS", "-architectureVariant", arch_variant],
        env=xcode_env(dev_dir),
    )
    if proc.returncode != 0:
        return proc.returncode
    return cmd_doctor(argparse.Namespace(json=False))


def cmd_clean(_args: argparse.Namespace) -> int:
    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
        print(f"Removed {BUILD_DIR}")
    else:
        print("Already clean.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="./ios/cli",
        description="Zero-Xcode CLI for building, testing, and running SiteVisit (iOS).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="Check Xcode, iOS Simulator runtimes, and project health.")
    p_doc.add_argument("--json", action="store_true", help="Output machine-readable JSON.")
    p_doc.set_defaults(func=cmd_doctor)

    p_set = sub.add_parser("setup", help="Download the matching iOS Simulator runtime for the installed Xcode.")
    p_set.add_argument("--universal", action="store_true", help="Download universal runtime instead of arm64-only.")
    p_set.set_defaults(func=cmd_setup)

    p_sync = sub.add_parser("sync", help="Regenerate SiteVisit.xcodeproj and shared scheme from disk.")
    p_sync.add_argument("--check", action="store_true", help="Exit non-zero if project files are out of sync.")
    p_sync.set_defaults(func=cmd_sync)

    p_chk = sub.add_parser("check", help="Run fast offline checks (sync, lint, Swift parse, CLI unit tests).")
    p_chk.add_argument("--with-build", action="store_true", help="Also run generic iOS Simulator build via xcodebuild.")
    p_chk.add_argument("--verbose", action="store_true", help="Stream full xcodebuild output.")
    p_chk.set_defaults(func=cmd_check)

    p_bld = sub.add_parser("build", help="Sync project and build SiteVisit for iOS Simulator.")
    p_bld.add_argument("--configuration", choices=["Debug", "Release"], default="Debug")
    p_bld.add_argument("--sim", help="Simulator name or UDID (defaults to booted or newest iPhone).")
    p_bld.add_argument("--generic", action="store_true", help="Build against generic/platform=iOS Simulator.")
    p_bld.add_argument("--engine", choices=["auto", "xcodebuild", "direct"], default="auto")
    p_bld.add_argument("--no-sync", action="store_true", help="Skip regenerating SiteVisit.xcodeproj.")
    p_bld.add_argument("--verbose", action="store_true", help="Stream full build output.")
    p_bld.set_defaults(func=cmd_build)

    p_tst = sub.add_parser("test", help="Sync project and run XCTest suite on iOS Simulator.")
    p_tst.add_argument("--sim", help="Simulator name or UDID.")
    p_tst.add_argument("--only", help="Run a single test class or method (e.g. AppTabTests/testTabTitles).")
    p_tst.add_argument("--engine", choices=["auto", "xcodebuild", "direct"], default="auto")
    p_tst.add_argument("--no-sync", action="store_true", help="Skip regenerating SiteVisit.xcodeproj.")
    p_tst.add_argument("--verbose", action="store_true", help="Stream full test output.")
    p_tst.set_defaults(func=cmd_test)

    p_ut = sub.add_parser("uitest", help="Sync project and run the XCUITest suite on iOS Simulator.")
    p_ut.add_argument("--sim", help="Simulator name or UDID.")
    p_ut.add_argument("--only", help="Run one UI test class or method (e.g. HomeUITests/testOpenVisit).")
    p_ut.add_argument("--no-sync", action="store_true", help="Skip regenerating SiteVisit.xcodeproj.")
    p_ut.add_argument("--verbose", action="store_true", help="Stream full test output.")
    p_ut.set_defaults(func=cmd_uitest)

    p_run = sub.add_parser("run", help="Sync, build, boot Simulator, install, and launch SiteVisit.")
    p_run.add_argument("--sim", help="Simulator name or UDID.")
    p_run.add_argument("--headless", action="store_true", help="Do not open Simulator.app GUI window.")
    p_run.add_argument("--screenshot", help="Capture PNG screenshot after launch to this path.")
    p_run.add_argument("--delay", type=float, default=1.5, help="Seconds to wait before taking --screenshot.")
    p_run.add_argument(
        "--env",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Pass runtime environment variable to the launched Simulator app (repeatable).",
    )
    p_run.add_argument("--engine", choices=["auto", "xcodebuild", "direct"], default="auto")
    p_run.add_argument("--no-sync", action="store_true", help="Skip regenerating SiteVisit.xcodeproj.")
    p_run.add_argument("--verbose", action="store_true", help="Stream full build output.")
    p_run.set_defaults(func=cmd_run)

    p_sim = sub.add_parser("sim", help="Manage iOS Simulators (list, boot, screenshot, logs, reset).")
    sim_sub = p_sim.add_subparsers(dest="sim_cmd", required=True)

    sim_sub.add_parser("list", help="List available iPhone simulators.")

    p_sb = sim_sub.add_parser("boot", help="Boot a simulator.")
    p_sb.add_argument("--sim", help="Simulator name or UDID.")
    p_sb.add_argument("--headless", action="store_true", help="Boot without opening Simulator.app.")

    p_ss = sim_sub.add_parser("screenshot", help="Capture PNG screenshot from simulator.")
    p_ss.add_argument("output", nargs="?", help="Output PNG path (defaults to .build/screenshots/latest.png).")
    p_ss.add_argument("--sim", help="Simulator name or UDID.")

    p_sl = sim_sub.add_parser("logs", help="Show recent unified logs from SiteVisit process.")
    p_sl.add_argument("--sim", help="Simulator name or UDID.")
    p_sl.add_argument("--seconds", type=int, default=30, help="Lookback window in seconds.")

    p_sr = sim_sub.add_parser("reset", help="Uninstall SiteVisit from the simulator.")
    p_sr.add_argument("--sim", help="Simulator name or UDID.")
    p_sim.set_defaults(func=cmd_sim)

    p_dev = sub.add_parser("device", help="List or deploy to a connected physical iPhone.")
    dev_sub = p_dev.add_subparsers(dest="device_cmd", required=True)
    dev_sub.add_parser("list", help="List connected physical devices via devicectl.")
    p_dr = dev_sub.add_parser("run", help="Build, install, and launch on a physical iPhone.")
    p_dr.add_argument("--team", help="Apple Development Team ID (or IOS_TEAM_ID env var).")
    p_dr.add_argument("--udid", help="Target device identifier from `./ios/cli device list`.")
    p_dr.add_argument("--bundle-id", help="Override bundle ID if needed for free Apple ID signing.")
    p_dr.add_argument("--no-sync", action="store_true", help="Skip regenerating SiteVisit.xcodeproj.")
    p_dr.add_argument("--verbose", action="store_true", help="Stream full xcodebuild output.")
    p_dev.set_defaults(func=cmd_device)

    p_cln = sub.add_parser("clean", help="Delete local ios/.build artifacts (DerivedData, logs, screenshots).")
    p_cln.set_defaults(func=cmd_clean)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
