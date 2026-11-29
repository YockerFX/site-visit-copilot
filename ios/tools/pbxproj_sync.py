"""Deterministic generator and validator for SiteVisit.xcodeproj and SiteVisit.xcscheme.

Keeps Xcode project files synchronized with the Swift source tree and project.config.json
so developers and agents never need to open Xcode or hand-edit project.pbxproj.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ATOMIC_BUNDLE_SUFFIXES = {
    ".xcassets",
    ".bundle",
    ".lproj",
    ".framework",
    ".mlmodelc",
    ".storyboardc",
}

FILE_TYPES = {
    ".swift": "sourcecode.swift",
    ".xcassets": "folder.assetcatalog",
    ".json": "text.json",
    ".plist": "text.plist.xml",
    ".strings": "text.plist.strings",
    ".xcstrings": "text.json.xcstrings",
    ".storyboard": "file.storyboard",
    ".xib": "file.xib",
    ".png": "image.png",
    ".jpg": "image.jpeg",
    ".jpeg": "image.jpeg",
    ".heic": "image.heic",
    ".webp": "image.webp",
    ".pdf": "image.pdf",
    ".svg": "image.svg",
    ".wav": "audio.wav",
    ".mp3": "audio.mp3",
    ".m4a": "audio.m4a",
    ".txt": "text",
    ".bundle": "wrapper.plug-in",
}

RESOURCE_SUFFIXES = {
    ".xcassets",
    ".json",
    ".strings",
    ".xcstrings",
    ".storyboard",
    ".xib",
    ".png",
    ".jpg",
    ".jpeg",
    ".heic",
    ".webp",
    ".pdf",
    ".svg",
    ".wav",
    ".mp3",
    ".m4a",
    ".txt",
    ".bundle",
}

SAFE_PBX_BARE_RE = re.compile(r"^[A-Za-z0-9_./$]+$")


def stable_uuid(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:24].upper()


def pbx_quote(value: str) -> str:
    if value and SAFE_PBX_BARE_RE.match(value):
        return value
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def pbx_format_value(value: Any, indent: str) -> str:
    if isinstance(value, list):
        lines = ["("]
        for item in value:
            lines.append(f"{indent}\t{pbx_quote(str(item))},")
        lines.append(f"{indent})")
        return "\n".join(lines)
    return pbx_quote(str(value))


@dataclass
class FileEntry:
    uuid: str
    rel_path: str
    name: str
    file_type: str
    role: str  # "source" | "resource" | "other"
    build_uuid: str | None = None


@dataclass
class GroupNode:
    uuid: str
    name: str
    path: str | None
    rel_path: str
    children: list[GroupNode | FileEntry] = field(default_factory=list)


def load_config(ios_dir: Path) -> dict[str, Any]:
    config_path = ios_dir / "project.config.json"
    if not config_path.exists():
        raise FileNotFoundError(f"Missing {config_path}")
    return json.loads(config_path.read_text(encoding="utf-8"))


def _scan_directory(
    root_dir: Path,
    current_dir: Path,
    target_name: str,
    sources: list[FileEntry],
    resources: list[FileEntry],
) -> GroupNode:
    rel_dir = current_dir.relative_to(root_dir).as_posix()
    group = GroupNode(
        uuid=stable_uuid(f"group:{rel_dir}"),
        name=current_dir.name,
        path=current_dir.name,
        rel_path=rel_dir,
    )

    entries = sorted(current_dir.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    for entry in entries:
        if entry.name.startswith(".") or entry.name == "__pycache__":
            continue

        rel_path = entry.relative_to(root_dir).as_posix()
        suffix = entry.suffix.lower()

        if entry.is_dir() and suffix not in ATOMIC_BUNDLE_SUFFIXES:
            child_group = _scan_directory(root_dir, entry, target_name, sources, resources)
            if child_group.children:
                group.children.append(child_group)
            continue

        if suffix == ".swift":
            role = "source"
        elif suffix in RESOURCE_SUFFIXES:
            role = "resource"
        else:
            continue

        file_type = FILE_TYPES.get(suffix, "file")
        file_uuid = stable_uuid(f"file:{rel_path}")
        build_uuid = stable_uuid(f"build:{target_name}:{rel_path}")
        file_entry = FileEntry(
            uuid=file_uuid,
            rel_path=rel_path,
            name=entry.name,
            file_type=file_type,
            role=role,
            build_uuid=build_uuid,
        )
        group.children.append(file_entry)
        if role == "source":
            sources.append(file_entry)
        elif role == "resource":
            resources.append(file_entry)

    return group


def _collect_groups_and_files(
    node: GroupNode,
    groups: list[GroupNode],
    files: list[FileEntry],
) -> None:
    groups.append(node)
    for child in node.children:
        if isinstance(child, GroupNode):
            _collect_groups_and_files(child, groups, files)
        else:
            files.append(child)


def _format_build_settings(settings: dict[str, Any], indent: str = "\t\t\t\t") -> str:
    lines = []
    for key in sorted(settings.keys()):
        val = settings[key]
        lines.append(f"{indent}{pbx_quote(key)} = {pbx_format_value(val, indent)};")
    return "\n".join(lines)


def render_pbxproj(ios_dir: Path, config: dict[str, Any]) -> tuple[str, dict[str, str]]:
    project_name = config["project_name"]
    app_target = config["app_target"]
    deployment_target = config["deployment_target"]
    swift_version = config["swift_version"]
    marketing_version = config["marketing_version"]
    current_project_version = config["current_project_version"]

    app_dir = ios_dir / app_target
    if not app_dir.is_dir():
        raise FileNotFoundError(f"Expected app source directory at {app_dir}")

    app_sources: list[FileEntry] = []
    app_resources: list[FileEntry] = []
    app_group = _scan_directory(ios_dir, app_dir, app_target, app_sources, app_resources)

    # Each test bundle (unit, optional UI) is one spec; its key prefixes the stable ids.
    test_specs: list[dict[str, Any]] = []
    for key, name_key, kind in (("test", "test_target", "unit"), ("uitest", "ui_test_target", "ui")):
        tname = config.get(name_key)
        if not tname:
            continue
        tdir = ios_dir / tname
        if not tdir.is_dir():
            continue
        t_sources: list[FileEntry] = []
        t_resources: list[FileEntry] = []
        scanned = _scan_directory(ios_dir, tdir, tname, t_sources, t_resources)
        if t_sources:
            test_specs.append(
                {
                    "key": key,
                    "name": tname,
                    "kind": kind,
                    "sources": t_sources,
                    "resources": t_resources,
                    "group": scanned,
                }
            )
    test_sources: list[FileEntry] = [f for spec in test_specs for f in spec["sources"]]
    test_resources: list[FileEntry] = [f for spec in test_specs for f in spec["resources"]]

    # Stable IDs for core project graph objects
    ids = {
        "project": stable_uuid(f"project:{project_name}"),
        "main_group": stable_uuid(f"group:ROOT:{project_name}"),
        "products_group": stable_uuid(f"group:Products:{project_name}"),
        "app_product": stable_uuid(f"product:{app_target}.app"),
        "app_target": stable_uuid(f"target:{app_target}"),
        "app_sources_phase": stable_uuid(f"phase:sources:{app_target}"),
        "app_frameworks_phase": stable_uuid(f"phase:frameworks:{app_target}"),
        "app_resources_phase": stable_uuid(f"phase:resources:{app_target}"),
        "project_config_list": stable_uuid(f"configlist:project:{project_name}"),
        "project_debug": stable_uuid(f"config:project:Debug:{project_name}"),
        "project_release": stable_uuid(f"config:project:Release:{project_name}"),
        "app_config_list": stable_uuid(f"configlist:target:{app_target}"),
        "app_debug": stable_uuid(f"config:target:Debug:{app_target}"),
        "app_release": stable_uuid(f"config:target:Release:{app_target}"),
    }
    for spec in test_specs:
        k = spec["key"]
        tn = spec["name"]
        ids.update(
            {
                f"{k}_product": stable_uuid(f"product:{tn}.xctest"),
                f"{k}_target": stable_uuid(f"target:{tn}"),
                f"{k}_sources_phase": stable_uuid(f"phase:sources:{tn}"),
                f"{k}_frameworks_phase": stable_uuid(f"phase:frameworks:{tn}"),
                f"{k}_resources_phase": stable_uuid(f"phase:resources:{tn}"),
                f"{k}_config_list": stable_uuid(f"configlist:target:{tn}"),
                f"{k}_debug": stable_uuid(f"config:target:Debug:{tn}"),
                f"{k}_release": stable_uuid(f"config:target:Release:{tn}"),
                f"{k}_proxy": stable_uuid(f"proxy:{tn}:{app_target}"),
                f"{k}_dependency": stable_uuid(f"dep:{tn}:{app_target}"),
            }
        )

    all_groups: list[GroupNode] = []
    all_files: list[FileEntry] = []
    _collect_groups_and_files(app_group, all_groups, all_files)
    for spec in test_specs:
        _collect_groups_and_files(spec["group"], all_groups, all_files)

    # Guard against any accidental UUID collision
    seen_uuids: set[str] = set()
    for uid in [
        *ids.values(),
        *(g.uuid for g in all_groups),
        *(f.uuid for f in all_files),
        *(f.build_uuid for f in all_files if f.build_uuid),
    ]:
        if uid in seen_uuids:
            raise RuntimeError(f"UUID collision detected: {uid}")
        seen_uuids.add(uid)

    # Build file section
    build_file_lines: list[str] = []
    for f in app_sources + test_sources:
        build_file_lines.append(
            f"\t\t{f.build_uuid} /* {f.name} in Sources */ = {{isa = PBXBuildFile; fileRef = {f.uuid} /* {f.name} */; }};"
        )
    for f in app_resources + test_resources:
        build_file_lines.append(
            f"\t\t{f.build_uuid} /* {f.name} in Resources */ = {{isa = PBXBuildFile; fileRef = {f.uuid} /* {f.name} */; }};"
        )

    # Optional Swift Package dependencies from project.config.json
    swift_packages: list[dict[str, Any]] = config.get("swift_packages", [])
    pkg_ref_blocks: list[str] = []
    pkg_ref_entries: list[str] = []
    pkg_prod_blocks: list[str] = []
    app_pkg_dep_entries: list[str] = []
    app_framework_file_entries: list[str] = []

    for pkg in swift_packages:
        repo_url = str(pkg["url"])
        pkg_name = repo_url.rstrip("/").split("/")[-1].removesuffix(".git")
        pkg_ref_id = stable_uuid(f"spm_pkg:{repo_url}")
        requirement = pkg.get("requirement", {})
        req_lines = [
            f"\t\t\t\t{pbx_quote(str(k))} = {pbx_quote(str(v))};"
            for k, v in sorted(requirement.items())
        ]
        pkg_ref_blocks.append(
            "\n".join(
                [
                    f'\t\t{pkg_ref_id} /* XCRemoteSwiftPackageReference "{pkg_name}" */ = {{',
                    "\t\t\tisa = XCRemoteSwiftPackageReference;",
                    f"\t\t\trepositoryURL = {pbx_quote(repo_url)};",
                    "\t\t\trequirement = {",
                    *req_lines,
                    "\t\t\t};",
                    "\t\t};",
                ]
            )
        )
        pkg_ref_entries.append(
            f'\t\t\t\t{pkg_ref_id} /* XCRemoteSwiftPackageReference "{pkg_name}" */,'
        )

        for product in pkg.get("products", []):
            product_name = str(product)
            prod_dep_id = stable_uuid(f"spm_prod:{repo_url}:{product_name}")
            prod_build_id = stable_uuid(f"spm_build:{app_target}:{repo_url}:{product_name}")
            build_file_lines.append(
                f"\t\t{prod_build_id} /* {product_name} in Frameworks */ = {{isa = PBXBuildFile; productRef = {prod_dep_id} /* {product_name} */; }};"
            )
            app_framework_file_entries.append(
                f"\t\t\t\t{prod_build_id} /* {product_name} in Frameworks */,"
            )
            app_pkg_dep_entries.append(
                f"\t\t\t\t{prod_dep_id} /* {product_name} */,"
            )
            pkg_prod_blocks.append(
                "\n".join(
                    [
                        f"\t\t{prod_dep_id} /* {product_name} */ = {{",
                        "\t\t\tisa = XCSwiftPackageProductDependency;",
                        f'\t\t\tpackage = {pkg_ref_id} /* XCRemoteSwiftPackageReference "{pkg_name}" */;',
                        f"\t\t\tproductName = {pbx_quote(product_name)};",
                        "\t\t};",
                    ]
                )
            )

    # File reference section
    file_ref_lines = [
        f"\t\t{ids['app_product']} /* {app_target}.app */ = {{isa = PBXFileReference; explicitFileType = wrapper.application; includeInIndex = 0; path = {pbx_quote(app_target + '.app')}; sourceTree = BUILT_PRODUCTS_DIR; }};"
    ]
    for spec in test_specs:
        k, tn = spec["key"], spec["name"]
        file_ref_lines.append(
            f"\t\t{ids[k + '_product']} /* {tn}.xctest */ = {{isa = PBXFileReference; explicitFileType = wrapper.cfbundle; includeInIndex = 0; path = {pbx_quote(tn + '.xctest')}; sourceTree = BUILT_PRODUCTS_DIR; }};"
        )
    for f in sorted(all_files, key=lambda x: x.rel_path):
        file_ref_lines.append(
            f'\t\t{f.uuid} /* {f.name} */ = {{isa = PBXFileReference; lastKnownFileType = {pbx_quote(f.file_type)}; path = {pbx_quote(f.name)}; sourceTree = "<group>"; }};'
        )

    # Group section
    main_children = [f"\t\t\t\t{app_group.uuid} /* {app_group.name} */,"]
    for spec in test_specs:
        main_children.append(f"\t\t\t\t{spec['group'].uuid} /* {spec['group'].name} */,")
    main_children.append(f"\t\t\t\t{ids['products_group']} /* Products */,")

    products_children = [f"\t\t\t\t{ids['app_product']} /* {app_target}.app */,"]
    for spec in test_specs:
        products_children.append(f"\t\t\t\t{ids[spec['key'] + '_product']} /* {spec['name']}.xctest */,")

    group_blocks = [
        "\n".join(
            [
                f"\t\t{ids['main_group']} = {{",
                "\t\t\tisa = PBXGroup;",
                "\t\t\tchildren = (",
                *main_children,
                "\t\t\t);",
                '\t\t\tsourceTree = "<group>";',
                "\t\t};",
            ]
        ),
        "\n".join(
            [
                f"\t\t{ids['products_group']} /* Products */ = {{",
                "\t\t\tisa = PBXGroup;",
                "\t\t\tchildren = (",
                *products_children,
                "\t\t\t);",
                "\t\t\tname = Products;",
                '\t\t\tsourceTree = "<group>";',
                "\t\t};",
            ]
        ),
    ]
    for g in all_groups:
        child_lines = [f"\t\t\t\t{c.uuid} /* {c.name} */," for c in g.children]
        group_blocks.append(
            "\n".join(
                [
                    f"\t\t{g.uuid} /* {g.name} */ = {{",
                    "\t\t\tisa = PBXGroup;",
                    "\t\t\tchildren = (",
                    *child_lines,
                    "\t\t\t);",
                    f"\t\t\tpath = {pbx_quote(g.path or g.name)};",
                    '\t\t\tsourceTree = "<group>";',
                    "\t\t};",
                ]
            )
        )

    # Project build settings
    common_project_settings: dict[str, Any] = {
        "ALWAYS_SEARCH_USER_PATHS": "NO",
        "ASSETCATALOG_COMPILER_GENERATE_SWIFT_ASSET_SYMBOL_EXTENSIONS": "YES",
        "CLANG_ANALYZER_NONNULL": "YES",
        "CLANG_ANALYZER_NUMBER_OBJECT_CONVERSION": "YES_AGGRESSIVE",
        "CLANG_CXX_LANGUAGE_STANDARD": "gnu++20",
        "CLANG_ENABLE_MODULES": "YES",
        "CLANG_ENABLE_OBJC_ARC": "YES",
        "CLANG_ENABLE_OBJC_WEAK": "YES",
        "CLANG_WARN_BLOCK_CAPTURE_AUTORELEASING": "YES",
        "CLANG_WARN_BOOL_CONVERSION": "YES",
        "CLANG_WARN_COMMA": "YES",
        "CLANG_WARN_CONSTANT_CONVERSION": "YES",
        "CLANG_WARN_DEPRECATED_OBJC_IMPLEMENTATIONS": "YES",
        "CLANG_WARN_DIRECT_OBJC_ISA_USAGE": "YES_ERROR",
        "CLANG_WARN_DOCUMENTATION_COMMENTS": "YES",
        "CLANG_WARN_EMPTY_BODY": "YES",
        "CLANG_WARN_ENUM_CONVERSION": "YES",
        "CLANG_WARN_INFINITE_RECURSION": "YES",
        "CLANG_WARN_INT_CONVERSION": "YES",
        "CLANG_WARN_NON_LITERAL_NULL_CONVERSION": "YES",
        "CLANG_WARN_OBJC_IMPLICIT_RETAIN_SELF": "YES",
        "CLANG_WARN_OBJC_LITERAL_CONVERSION": "YES",
        "CLANG_WARN_OBJC_ROOT_CLASS": "YES_ERROR",
        "CLANG_WARN_QUOTED_INCLUDE_IN_FRAMEWORK_HEADER": "YES",
        "CLANG_WARN_RANGE_LOOP_ANALYSIS": "YES",
        "CLANG_WARN_STRICT_PROTOTYPES": "YES",
        "CLANG_WARN_SUSPICIOUS_MOVE": "YES",
        "CLANG_WARN_UNGUARDED_AVAILABILITY": "YES_AGGRESSIVE",
        "CLANG_WARN_UNREACHABLE_CODE": "YES",
        "CLANG_WARN__DUPLICATE_METHOD_MATCH": "YES",
        "COPY_PHASE_STRIP": "NO",
        "ENABLE_STRICT_OBJC_MSGSEND": "YES",
        "ENABLE_USER_SCRIPT_SANDBOXING": "YES",
        "GCC_C_LANGUAGE_STANDARD": "gnu17",
        "GCC_NO_COMMON_BLOCKS": "YES",
        "GCC_WARN_64_BIT_CAST_CONVERSION": "YES",
        "GCC_WARN_ABOUT_RETURN_TYPE": "YES_ERROR",
        "GCC_WARN_UNDECLARED_SELECTOR": "YES",
        "GCC_WARN_UNINITIALIZED_AUTOS": "YES_AGGRESSIVE",
        "GCC_WARN_UNUSED_FUNCTION": "YES",
        "GCC_WARN_UNUSED_VARIABLE": "YES",
        "IPHONEOS_DEPLOYMENT_TARGET": deployment_target,
        "LOCALIZATION_PREFERS_STRING_CATALOGS": "YES",
        "MTL_FAST_MATH": "YES",
        "SDKROOT": "iphoneos",
    }

    project_debug_settings = {
        **common_project_settings,
        "DEBUG_INFORMATION_FORMAT": "dwarf",
        "ENABLE_TESTABILITY": "YES",
        "GCC_DYNAMIC_NO_PIC": "NO",
        "GCC_OPTIMIZATION_LEVEL": "0",
        "GCC_PREPROCESSOR_DEFINITIONS": ["DEBUG=1", "$(inherited)"],
        "MTL_ENABLE_DEBUG_INFO": "INCLUDE_SOURCE",
        "ONLY_ACTIVE_ARCH": "YES",
        "SWIFT_ACTIVE_COMPILATION_CONDITIONS": "DEBUG $(inherited)",
        "SWIFT_OPTIMIZATION_LEVEL": "-Onone",
    }

    project_release_settings = {
        **common_project_settings,
        "DEBUG_INFORMATION_FORMAT": "dwarf-with-dsym",
        "ENABLE_NS_ASSERTIONS": "NO",
        "MTL_ENABLE_DEBUG_INFO": "NO",
        "SWIFT_COMPILATION_MODE": "wholemodule",
        "VALIDATE_PRODUCT": "YES",
    }

    app_target_settings: dict[str, Any] = {
        "ASSETCATALOG_COMPILER_APPICON_NAME": "AppIcon",
        "ASSETCATALOG_COMPILER_GLOBAL_ACCENT_COLOR_NAME": "AccentColor",
        "CODE_SIGN_STYLE": "Automatic",
        "CURRENT_PROJECT_VERSION": current_project_version,
        "DEVELOPMENT_TEAM": "",
        "ENABLE_PREVIEWS": "YES",
        "GENERATE_INFOPLIST_FILE": "YES",
        "INFOPLIST_KEY_CFBundleDisplayName": config["display_name"],
        "INFOPLIST_KEY_UIApplicationSceneManifest_Generation": "YES",
        "INFOPLIST_KEY_UIApplicationSupportsIndirectInputEvents": "YES",
        "INFOPLIST_KEY_UILaunchScreen_Generation": "YES",
        "INFOPLIST_KEY_UISupportedInterfaceOrientations_iPad": (
            "UIInterfaceOrientationPortrait UIInterfaceOrientationPortraitUpsideDown "
            "UIInterfaceOrientationLandscapeLeft UIInterfaceOrientationLandscapeRight"
        ),
        "INFOPLIST_KEY_UISupportedInterfaceOrientations_iPhone": (
            "UIInterfaceOrientationPortrait UIInterfaceOrientationLandscapeLeft "
            "UIInterfaceOrientationLandscapeRight"
        ),
        "LD_RUNPATH_SEARCH_PATHS": ["$(inherited)", "@executable_path/Frameworks"],
        "MARKETING_VERSION": marketing_version,
        "PRODUCT_BUNDLE_IDENTIFIER": config["bundle_id"],
        "PRODUCT_NAME": "$(TARGET_NAME)",
        "SUPPORTED_PLATFORMS": "iphoneos iphonesimulator",
        "SUPPORTS_MACCATALYST": "NO",
        "SUPPORTS_MAC_DESIGNED_FOR_IPHONE_IPAD": "NO",
        "SWIFT_EMIT_LOC_STRINGS": "YES",
        "SWIFT_VERSION": swift_version,
        "TARGETED_DEVICE_FAMILY": "1,2",
    }

    if (app_dir / "Preview Content").is_dir():
        app_target_settings["DEVELOPMENT_ASSET_PATHS"] = f'"{app_target}/Preview Content"'

    if (app_dir / "Info.plist").is_file():
        app_target_settings["INFOPLIST_FILE"] = f"{app_target}/Info.plist"

    for k, v in (config.get("info_plist_keys") or {}).items():
        key_name = k if k.startswith("INFOPLIST_KEY_") else f"INFOPLIST_KEY_{k}"
        app_target_settings[key_name] = str(v)

    app_debug_settings: dict[str, Any] = {
        **app_target_settings,
        "INFOPLIST_KEY_CFBundleDisplayName": config.get("dev_display_name") or config["display_name"],
        "PRODUCT_BUNDLE_IDENTIFIER": config.get("dev_bundle_id") or config["bundle_id"],
        "SWIFT_ACTIVE_COMPILATION_CONDITIONS": "DEBUG DEV_BUILD $(inherited)",
    }
    app_release_settings: dict[str, Any] = {**app_target_settings}

    test_target_settings: dict[str, Any] = {
        "BUNDLE_LOADER": "$(TEST_HOST)",
        "CODE_SIGN_STYLE": "Automatic",
        "CURRENT_PROJECT_VERSION": current_project_version,
        "DEVELOPMENT_TEAM": "",
        "GENERATE_INFOPLIST_FILE": "YES",
        "IPHONEOS_DEPLOYMENT_TARGET": deployment_target,
        "LD_RUNPATH_SEARCH_PATHS": [
            "$(inherited)",
            "@executable_path/Frameworks",
            "@loader_path/Frameworks",
        ],
        "MARKETING_VERSION": marketing_version,
        "PRODUCT_BUNDLE_IDENTIFIER": config["test_bundle_id"],
        "PRODUCT_NAME": "$(TARGET_NAME)",
        "SUPPORTED_PLATFORMS": "iphoneos iphonesimulator",
        "SUPPORTS_MACCATALYST": "NO",
        "SUPPORTS_MAC_DESIGNED_FOR_IPHONE_IPAD": "NO",
        "SWIFT_EMIT_LOC_STRINGS": "NO",
        "SWIFT_VERSION": swift_version,
        "TARGETED_DEVICE_FAMILY": "1,2",
        "TEST_HOST": f"$(BUILT_PRODUCTS_DIR)/{app_target}.app/$(BUNDLE_EXECUTABLE_FOLDER_PATH)/{app_target}",
    }

    ui_test_target_settings: dict[str, Any] = {
        k: v for k, v in test_target_settings.items() if k not in ("BUNDLE_LOADER", "TEST_HOST")
    }
    ui_test_target_settings["PRODUCT_BUNDLE_IDENTIFIER"] = config.get(
        "ui_test_bundle_id", f"{config['bundle_id']}.uitests"
    )
    ui_test_target_settings["TEST_TARGET_NAME"] = app_target
    for spec in test_specs:
        if spec["kind"] == "ui":
            spec["settings"] = ui_test_target_settings
            spec["product_type"] = "com.apple.product-type.bundle.ui-testing"
        else:
            spec["settings"] = test_target_settings
            spec["product_type"] = "com.apple.product-type.bundle.unit-test"

    sections: list[str] = []

    sections.append(
        "\n".join(
            [
                "/* Begin PBXBuildFile section */",
                *build_file_lines,
                "/* End PBXBuildFile section */",
            ]
        )
    )

    if test_specs:
        proxy_lines: list[str] = []
        for spec in test_specs:
            proxy_lines.extend(
                [
                    f"\t\t{ids[spec['key'] + '_proxy']} /* PBXContainerItemProxy */ = {{",
                    "\t\t\tisa = PBXContainerItemProxy;",
                    f"\t\t\tcontainerPortal = {ids['project']} /* Project object */;",
                    "\t\t\tproxyType = 1;",
                    f"\t\t\tremoteGlobalIDString = {ids['app_target']};",
                    f"\t\t\tremoteInfo = {pbx_quote(app_target)};",
                    "\t\t};",
                ]
            )
        sections.append(
            "\n".join(
                [
                    "/* Begin PBXContainerItemProxy section */",
                    *proxy_lines,
                    "/* End PBXContainerItemProxy section */",
                ]
            )
        )

    sections.append(
        "\n".join(
            [
                "/* Begin PBXFileReference section */",
                *file_ref_lines,
                "/* End PBXFileReference section */",
            ]
        )
    )

    frameworks_blocks = [
        "\n".join(
            [
                f"\t\t{ids['app_frameworks_phase']} /* Frameworks */ = {{",
                "\t\t\tisa = PBXFrameworksBuildPhase;",
                "\t\t\tbuildActionMask = 2147483647;",
                "\t\t\tfiles = (",
                *app_framework_file_entries,
                "\t\t\t);",
                "\t\t\trunOnlyForDeploymentPostprocessing = 0;",
                "\t\t};",
            ]
        )
    ]
    for spec in test_specs:
        frameworks_blocks.append(
            "\n".join(
                [
                    f"\t\t{ids[spec['key'] + '_frameworks_phase']} /* Frameworks */ = {{",
                    "\t\t\tisa = PBXFrameworksBuildPhase;",
                    "\t\t\tbuildActionMask = 2147483647;",
                    "\t\t\tfiles = (",
                    "\t\t\t);",
                    "\t\t\trunOnlyForDeploymentPostprocessing = 0;",
                    "\t\t};",
                ]
            )
        )

    sections.append(
        "\n".join(
            [
                "/* Begin PBXFrameworksBuildPhase section */",
                *frameworks_blocks,
                "/* End PBXFrameworksBuildPhase section */",
            ]
        )
    )

    sections.append(
        "\n".join(
            [
                "/* Begin PBXGroup section */",
                *group_blocks,
                "/* End PBXGroup section */",
            ]
        )
    )

    app_pkg_dep_section: list[str] = []
    if app_pkg_dep_entries:
        app_pkg_dep_section = [
            "\t\t\tpackageProductDependencies = (",
            *app_pkg_dep_entries,
            "\t\t\t);",
        ]

    native_targets = [
        "\n".join(
            [
                f"\t\t{ids['app_target']} /* {app_target} */ = {{",
                "\t\t\tisa = PBXNativeTarget;",
                f'\t\t\tbuildConfigurationList = {ids["app_config_list"]} /* Build configuration list for PBXNativeTarget "{app_target}" */;',
                "\t\t\tbuildPhases = (",
                f"\t\t\t\t{ids['app_sources_phase']} /* Sources */,",
                f"\t\t\t\t{ids['app_frameworks_phase']} /* Frameworks */,",
                f"\t\t\t\t{ids['app_resources_phase']} /* Resources */,",
                "\t\t\t);",
                "\t\t\tbuildRules = (",
                "\t\t\t);",
                "\t\t\tdependencies = (",
                "\t\t\t);",
                f"\t\t\tname = {pbx_quote(app_target)};",
                *app_pkg_dep_section,
                f"\t\t\tproductName = {pbx_quote(app_target)};",
                f"\t\t\tproductReference = {ids['app_product']} /* {app_target}.app */;",
                '\t\t\tproductType = "com.apple.product-type.application";',
                "\t\t};",
            ]
        )
    ]
    for spec in test_specs:
        k, test_target = spec["key"], spec["name"]
        native_targets.append(
            "\n".join(
                [
                    f"\t\t{ids[k + '_target']} /* {test_target} */ = {{",
                    "\t\t\tisa = PBXNativeTarget;",
                    f'\t\t\tbuildConfigurationList = {ids[k + "_config_list"]} /* Build configuration list for PBXNativeTarget "{test_target}" */;',
                    "\t\t\tbuildPhases = (",
                    f"\t\t\t\t{ids[k + '_sources_phase']} /* Sources */,",
                    f"\t\t\t\t{ids[k + '_frameworks_phase']} /* Frameworks */,",
                    f"\t\t\t\t{ids[k + '_resources_phase']} /* Resources */,",
                    "\t\t\t);",
                    "\t\t\tbuildRules = (",
                    "\t\t\t);",
                    "\t\t\tdependencies = (",
                    f"\t\t\t\t{ids[k + '_dependency']} /* PBXTargetDependency */,",
                    "\t\t\t);",
                    f"\t\t\tname = {pbx_quote(test_target)};",
                    f"\t\t\tproductName = {pbx_quote(test_target)};",
                    f"\t\t\tproductReference = {ids[k + '_product']} /* {test_target}.xctest */;",
                    f'\t\t\tproductType = "{spec["product_type"]}";',
                    "\t\t};",
                ]
            )
        )

    sections.append(
        "\n".join(
            [
                "/* Begin PBXNativeTarget section */",
                *native_targets,
                "/* End PBXNativeTarget section */",
            ]
        )
    )

    target_attr_lines = [
        f"\t\t\t\t\t{ids['app_target']} = {{",
        "\t\t\t\t\t\tCreatedOnToolsVersion = 16.0;",
        "\t\t\t\t\t};",
    ]
    project_targets = [f"\t\t\t\t{ids['app_target']} /* {app_target} */,"]
    for spec in test_specs:
        target_attr_lines.extend(
            [
                f"\t\t\t\t\t{ids[spec['key'] + '_target']} = {{",
                "\t\t\t\t\t\tCreatedOnToolsVersion = 16.0;",
                f"\t\t\t\t\t\tTestTargetID = {ids['app_target']};",
                "\t\t\t\t\t};",
            ]
        )
        project_targets.append(f"\t\t\t\t{ids[spec['key'] + '_target']} /* {spec['name']} */,")

    pkg_ref_project_section: list[str] = []
    if pkg_ref_entries:
        pkg_ref_project_section = [
            "\t\t\tpackageReferences = (",
            *pkg_ref_entries,
            "\t\t\t);",
        ]

    sections.append(
        "\n".join(
            [
                "/* Begin PBXProject section */",
                f"\t\t{ids['project']} /* Project object */ = {{",
                "\t\t\tisa = PBXProject;",
                "\t\t\tattributes = {",
                "\t\t\t\tBuildIndependentTargetsInParallel = 1;",
                "\t\t\t\tLastSwiftUpdateCheck = 1600;",
                "\t\t\t\tLastUpgradeCheck = 1600;",
                "\t\t\t\tTargetAttributes = {",
                *target_attr_lines,
                "\t\t\t\t};",
                "\t\t\t};",
                f'\t\t\tbuildConfigurationList = {ids["project_config_list"]} /* Build configuration list for PBXProject "{project_name}" */;',
                '\t\t\tcompatibilityVersion = "Xcode 14.0";',
                "\t\t\tdevelopmentRegion = en;",
                "\t\t\thasScannedForEncodings = 0;",
                "\t\t\tknownRegions = (",
                "\t\t\t\ten,",
                "\t\t\t\tBase,",
                "\t\t\t);",
                f"\t\t\tmainGroup = {ids['main_group']};",
                *pkg_ref_project_section,
                f"\t\t\tproductRefGroup = {ids['products_group']} /* Products */;",
                '\t\t\tprojectDirPath = "";',
                '\t\t\tprojectRoot = "";',
                "\t\t\ttargets = (",
                *project_targets,
                "\t\t\t);",
                "\t\t};",
                "/* End PBXProject section */",
            ]
        )
    )

    resources_blocks = [
        "\n".join(
            [
                f"\t\t{ids['app_resources_phase']} /* Resources */ = {{",
                "\t\t\tisa = PBXResourcesBuildPhase;",
                "\t\t\tbuildActionMask = 2147483647;",
                "\t\t\tfiles = (",
                *(f"\t\t\t\t{f.build_uuid} /* {f.name} in Resources */," for f in app_resources),
                "\t\t\t);",
                "\t\t\trunOnlyForDeploymentPostprocessing = 0;",
                "\t\t};",
            ]
        )
    ]
    for spec in test_specs:
        resources_blocks.append(
            "\n".join(
                [
                    f"\t\t{ids[spec['key'] + '_resources_phase']} /* Resources */ = {{",
                    "\t\t\tisa = PBXResourcesBuildPhase;",
                    "\t\t\tbuildActionMask = 2147483647;",
                    "\t\t\tfiles = (",
                    *(f"\t\t\t\t{f.build_uuid} /* {f.name} in Resources */," for f in spec["resources"]),
                    "\t\t\t);",
                    "\t\t\trunOnlyForDeploymentPostprocessing = 0;",
                    "\t\t};",
                ]
            )
        )

    sections.append(
        "\n".join(
            [
                "/* Begin PBXResourcesBuildPhase section */",
                *resources_blocks,
                "/* End PBXResourcesBuildPhase section */",
            ]
        )
    )

    sources_blocks = [
        "\n".join(
            [
                f"\t\t{ids['app_sources_phase']} /* Sources */ = {{",
                "\t\t\tisa = PBXSourcesBuildPhase;",
                "\t\t\tbuildActionMask = 2147483647;",
                "\t\t\tfiles = (",
                *(f"\t\t\t\t{f.build_uuid} /* {f.name} in Sources */," for f in app_sources),
                "\t\t\t);",
                "\t\t\trunOnlyForDeploymentPostprocessing = 0;",
                "\t\t};",
            ]
        )
    ]
    for spec in test_specs:
        sources_blocks.append(
            "\n".join(
                [
                    f"\t\t{ids[spec['key'] + '_sources_phase']} /* Sources */ = {{",
                    "\t\t\tisa = PBXSourcesBuildPhase;",
                    "\t\t\tbuildActionMask = 2147483647;",
                    "\t\t\tfiles = (",
                    *(f"\t\t\t\t{f.build_uuid} /* {f.name} in Sources */," for f in spec["sources"]),
                    "\t\t\t);",
                    "\t\t\trunOnlyForDeploymentPostprocessing = 0;",
                    "\t\t};",
                ]
            )
        )

    sections.append(
        "\n".join(
            [
                "/* Begin PBXSourcesBuildPhase section */",
                *sources_blocks,
                "/* End PBXSourcesBuildPhase section */",
            ]
        )
    )

    if test_specs:
        dep_lines: list[str] = []
        for spec in test_specs:
            dep_lines.extend(
                [
                    f"\t\t{ids[spec['key'] + '_dependency']} /* PBXTargetDependency */ = {{",
                    "\t\t\tisa = PBXTargetDependency;",
                    f"\t\t\ttarget = {ids['app_target']} /* {app_target} */;",
                    f"\t\t\ttargetProxy = {ids[spec['key'] + '_proxy']} /* PBXContainerItemProxy */;",
                    "\t\t};",
                ]
            )
        sections.append(
            "\n".join(
                [
                    "/* Begin PBXTargetDependency section */",
                    *dep_lines,
                    "/* End PBXTargetDependency section */",
                ]
            )
        )

    build_config_blocks = [
        "\n".join(
            [
                f"\t\t{ids['project_debug']} /* Debug */ = {{",
                "\t\t\tisa = XCBuildConfiguration;",
                "\t\t\tbuildSettings = {",
                _format_build_settings(project_debug_settings),
                "\t\t\t};",
                "\t\t\tname = Debug;",
                "\t\t};",
            ]
        ),
        "\n".join(
            [
                f"\t\t{ids['project_release']} /* Release */ = {{",
                "\t\t\tisa = XCBuildConfiguration;",
                "\t\t\tbuildSettings = {",
                _format_build_settings(project_release_settings),
                "\t\t\t};",
                "\t\t\tname = Release;",
                "\t\t};",
            ]
        ),
        "\n".join(
            [
                f"\t\t{ids['app_debug']} /* Debug */ = {{",
                "\t\t\tisa = XCBuildConfiguration;",
                "\t\t\tbuildSettings = {",
                _format_build_settings(app_debug_settings),
                "\t\t\t};",
                "\t\t\tname = Debug;",
                "\t\t};",
            ]
        ),
        "\n".join(
            [
                f"\t\t{ids['app_release']} /* Release */ = {{",
                "\t\t\tisa = XCBuildConfiguration;",
                "\t\t\tbuildSettings = {",
                _format_build_settings(app_release_settings),
                "\t\t\t};",
                "\t\t\tname = Release;",
                "\t\t};",
            ]
        ),
    ]
    for spec in test_specs:
        k = spec["key"]
        build_config_blocks.extend(
            [
                "\n".join(
                    [
                        f"\t\t{ids[k + '_debug']} /* Debug */ = {{",
                        "\t\t\tisa = XCBuildConfiguration;",
                        "\t\t\tbuildSettings = {",
                        _format_build_settings(spec["settings"]),
                        "\t\t\t};",
                        "\t\t\tname = Debug;",
                        "\t\t};",
                    ]
                ),
                "\n".join(
                    [
                        f"\t\t{ids[k + '_release']} /* Release */ = {{",
                        "\t\t\tisa = XCBuildConfiguration;",
                        "\t\t\tbuildSettings = {",
                        _format_build_settings(spec["settings"]),
                        "\t\t\t};",
                        "\t\t\tname = Release;",
                        "\t\t};",
                    ]
                ),
            ]
        )

    sections.append(
        "\n".join(
            [
                "/* Begin XCBuildConfiguration section */",
                *build_config_blocks,
                "/* End XCBuildConfiguration section */",
            ]
        )
    )

    config_list_blocks = [
        "\n".join(
            [
                f'\t\t{ids["project_config_list"]} /* Build configuration list for PBXProject "{project_name}" */ = {{',
                "\t\t\tisa = XCConfigurationList;",
                "\t\t\tbuildConfigurations = (",
                f"\t\t\t\t{ids['project_debug']} /* Debug */,",
                f"\t\t\t\t{ids['project_release']} /* Release */,",
                "\t\t\t);",
                "\t\t\tdefaultConfigurationIsVisible = 0;",
                "\t\t\tdefaultConfigurationName = Release;",
                "\t\t};",
            ]
        ),
        "\n".join(
            [
                f'\t\t{ids["app_config_list"]} /* Build configuration list for PBXNativeTarget "{app_target}" */ = {{',
                "\t\t\tisa = XCConfigurationList;",
                "\t\t\tbuildConfigurations = (",
                f"\t\t\t\t{ids['app_debug']} /* Debug */,",
                f"\t\t\t\t{ids['app_release']} /* Release */,",
                "\t\t\t);",
                "\t\t\tdefaultConfigurationIsVisible = 0;",
                "\t\t\tdefaultConfigurationName = Release;",
                "\t\t};",
            ]
        ),
    ]
    for spec in test_specs:
        k, test_target = spec["key"], spec["name"]
        config_list_blocks.append(
            "\n".join(
                [
                    f'\t\t{ids[k + "_config_list"]} /* Build configuration list for PBXNativeTarget "{test_target}" */ = {{',
                    "\t\t\tisa = XCConfigurationList;",
                    "\t\t\tbuildConfigurations = (",
                    f"\t\t\t\t{ids[k + '_debug']} /* Debug */,",
                    f"\t\t\t\t{ids[k + '_release']} /* Release */,",
                    "\t\t\t);",
                    "\t\t\tdefaultConfigurationIsVisible = 0;",
                    "\t\t\tdefaultConfigurationName = Release;",
                    "\t\t};",
                ]
            )
        )

    sections.append(
        "\n".join(
            [
                "/* Begin XCConfigurationList section */",
                *config_list_blocks,
                "/* End XCConfigurationList section */",
            ]
        )
    )

    if pkg_ref_blocks:
        sections.append(
            "\n".join(
                [
                    "/* Begin XCRemoteSwiftPackageReference section */",
                    *pkg_ref_blocks,
                    "/* End XCRemoteSwiftPackageReference section */",
                ]
            )
        )

    if pkg_prod_blocks:
        sections.append(
            "\n".join(
                [
                    "/* Begin XCSwiftPackageProductDependency section */",
                    *pkg_prod_blocks,
                    "/* End XCSwiftPackageProductDependency section */",
                ]
            )
        )

    body = "\n\n".join(sections)
    pbxproj = (
        "// !$*UTF8*$!\n"
        "{\n"
        "\tarchiveVersion = 1;\n"
        "\tclasses = {\n"
        "\t};\n"
        "\tobjectVersion = 56;\n"
        "\tobjects = {\n\n"
        f"{body}\n"
        "\t};\n"
        f"\trootObject = {ids['project']} /* Project object */;\n"
        "}\n"
    )
    return pbxproj, ids


def render_xcscheme(config: dict[str, Any], ids: dict[str, str], test_key: str = "test") -> str:
    """Render a shared scheme whose test action runs the bundle identified by test_key.

    test_key "test" is the unit bundle (main scheme); "uitest" is the UI bundle, which
    gets its own scheme so `cli test` never pays for slow UI runs. UI tests share one
    simulator, so they are not parallelizable.
    """
    project_name = config["project_name"]
    app_target = config["app_target"]
    test_target = config["test_target"] if test_key == "test" else config.get("ui_test_target", "")
    app_id = ids["app_target"]
    test_id = ids.get(f"{test_key}_target")
    parallelizable = "YES" if test_key == "test" else "NO"

    testables_block = ""
    if test_id:
        testables_block = (
            "      <Testables>\n"
            "         <TestableReference\n"
            '            skipped = "NO"\n'
            f'            parallelizable = "{parallelizable}">\n'
            "            <BuildableReference\n"
            '               BuildableIdentifier = "primary"\n'
            f'               BlueprintIdentifier = "{test_id}"\n'
            f'               BuildableName = "{test_target}.xctest"\n'
            f'               BlueprintName = "{test_target}"\n'
            f'               ReferencedContainer = "container:{project_name}.xcodeproj">\n'
            "            </BuildableReference>\n"
            "         </TestableReference>\n"
            "      </Testables>\n"
        )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<Scheme\n"
        '   LastUpgradeVersion = "1600"\n'
        '   version = "1.7">\n'
        "   <BuildAction\n"
        '      parallelizeBuildables = "YES"\n'
        '      buildImplicitDependencies = "YES"\n'
        '      buildArchitectures = "Automatic">\n'
        "      <BuildActionEntries>\n"
        "         <BuildActionEntry\n"
        '            buildForTesting = "YES"\n'
        '            buildForRunning = "YES"\n'
        '            buildForProfiling = "YES"\n'
        '            buildForArchiving = "YES"\n'
        '            buildForAnalyzing = "YES">\n'
        "            <BuildableReference\n"
        '               BuildableIdentifier = "primary"\n'
        f'               BlueprintIdentifier = "{app_id}"\n'
        f'               BuildableName = "{app_target}.app"\n'
        f'               BlueprintName = "{app_target}"\n'
        f'               ReferencedContainer = "container:{project_name}.xcodeproj">\n'
        "            </BuildableReference>\n"
        "         </BuildActionEntry>\n"
        "      </BuildActionEntries>\n"
        "   </BuildAction>\n"
        "   <TestAction\n"
        '      buildConfiguration = "Debug"\n'
        '      selectedDebuggerIdentifier = "Xcode.DebuggerFoundation.Debugger.LLDB"\n'
        '      selectedLauncherIdentifier = "Xcode.DebuggerFoundation.Launcher.LLDB"\n'
        '      shouldUseLaunchSchemeArgsEnv = "YES">\n'
        f"{testables_block}"
        "   </TestAction>\n"
        "   <LaunchAction\n"
        '      buildConfiguration = "Debug"\n'
        '      selectedDebuggerIdentifier = "Xcode.DebuggerFoundation.Debugger.LLDB"\n'
        '      selectedLauncherIdentifier = "Xcode.DebuggerFoundation.Launcher.LLDB"\n'
        '      launchStyle = "0"\n'
        '      useCustomWorkingDirectory = "NO"\n'
        '      ignoresPersistentStateOnLaunch = "NO"\n'
        '      debugDocumentVersioning = "YES"\n'
        '      debugServiceExtension = "internal"\n'
        '      allowLocationSimulation = "YES">\n'
        "      <BuildableProductRunnable\n"
        '         runnableDebuggingMode = "0">\n'
        "         <BuildableReference\n"
        '            BuildableIdentifier = "primary"\n'
        f'            BlueprintIdentifier = "{app_id}"\n'
        f'            BuildableName = "{app_target}.app"\n'
        f'            BlueprintName = "{app_target}"\n'
        f'            ReferencedContainer = "container:{project_name}.xcodeproj">\n'
        "         </BuildableReference>\n"
        "      </BuildableProductRunnable>\n"
        "   </LaunchAction>\n"
        "   <ProfileAction\n"
        '      buildConfiguration = "Release"\n'
        '      shouldUseLaunchSchemeArgsEnv = "YES"\n'
        '      savedToolIdentifier = ""\n'
        '      useCustomWorkingDirectory = "NO"\n'
        '      debugDocumentVersioning = "YES">\n'
        "      <BuildableProductRunnable\n"
        '         runnableDebuggingMode = "0">\n'
        "         <BuildableReference\n"
        '            BuildableIdentifier = "primary"\n'
        f'            BlueprintIdentifier = "{app_id}"\n'
        f'            BuildableName = "{app_target}.app"\n'
        f'            BlueprintName = "{app_target}"\n'
        f'            ReferencedContainer = "container:{project_name}.xcodeproj">\n'
        "         </BuildableReference>\n"
        "      </BuildableProductRunnable>\n"
        "   </ProfileAction>\n"
        "   <AnalyzeAction\n"
        '      buildConfiguration = "Debug">\n'
        "   </AnalyzeAction>\n"
        "   <ArchiveAction\n"
        '      buildConfiguration = "Release"\n'
        '      revealArchiveInOrganizer = "YES">\n'
        "   </ArchiveAction>\n"
        "</Scheme>\n"
    )


def sync_project(ios_dir: Path, check_only: bool = False) -> tuple[bool, list[str]]:
    """Regenerate project.pbxproj and SiteVisit.xcscheme from disk.

    Returns (in_sync_or_updated_ok, messages). When check_only=True, returns False if
    any generated file differs from what is on disk.
    """
    config = load_config(ios_dir)
    project_name = config["project_name"]
    scheme_name = config["scheme_name"]

    pbx_content, ids = render_pbxproj(ios_dir, config)
    scheme_content = render_xcscheme(config, ids)

    pbx_path = ios_dir / f"{project_name}.xcodeproj" / "project.pbxproj"
    scheme_path = (
        ios_dir
        / f"{project_name}.xcodeproj"
        / "xcshareddata"
        / "xcschemes"
        / f"{scheme_name}.xcscheme"
    )

    targets = [(pbx_path, pbx_content), (scheme_path, scheme_content)]
    ui_target = config.get("ui_test_target")
    if ui_target and "uitest_target" in ids:
        targets.append(
            (
                scheme_path.parent / f"{ui_target}.xcscheme",
                render_xcscheme(config, ids, test_key="uitest"),
            )
        )
    stale: list[str] = []
    messages: list[str] = []

    for path, expected in targets:
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current != expected:
            rel = path.relative_to(ios_dir).as_posix()
            if check_only:
                stale.append(rel)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(expected, encoding="utf-8")
                messages.append(f"updated {rel}")
        else:
            rel = path.relative_to(ios_dir).as_posix()
            messages.append(f"unchanged {rel}")

    if check_only and stale:
        return False, [f"out of sync: {p} (run ./ios/cli sync)" for p in stale]
    return True, messages


def verify_project(ios_dir: Path) -> list[str]:
    """Validate project.pbxproj, xcscheme, asset catalogs, and file references on disk.

    Returns a list of error strings (empty means valid).
    """
    errors: list[str] = []
    config = load_config(ios_dir)
    project_name = config["project_name"]
    scheme_name = config["scheme_name"]
    app_target = config["app_target"]
    test_target = config["test_target"]

    pbx_path = ios_dir / f"{project_name}.xcodeproj" / "project.pbxproj"
    scheme_path = (
        ios_dir
        / f"{project_name}.xcodeproj"
        / "xcshareddata"
        / "xcschemes"
        / f"{scheme_name}.xcscheme"
    )

    if not pbx_path.exists():
        return [f"Missing {pbx_path}"]
    if not scheme_path.exists():
        return [f"Missing {scheme_path}"]

    plutil_bin = shutil.which("plutil")
    if plutil_bin:
        lint = subprocess.run(  # noqa: S603 - fixed local plutil binary, shell=False
            [plutil_bin, "-lint", str(pbx_path)],
            check=False,
            capture_output=True,
            text=True,
        )
        if lint.returncode != 0:
            errors.append(f"plutil -lint failed: {lint.stderr.strip() or lint.stdout.strip()}")
            return errors

        raw = subprocess.check_output(  # noqa: S603 - fixed local plutil binary, shell=False
            [plutil_bin, "-convert", "json", "-o", "-", str(pbx_path)]
        )
        proj = json.loads(raw)
        objs = proj["objects"]
        root_id = proj["rootObject"]
        if root_id not in objs:
            errors.append(f"Missing rootObject {root_id}")
            return errors

        def walk_group(gid: str, base_path: Path) -> dict[str, Path]:
            g = objs[gid]
            cur_path = base_path / g["path"] if "path" in g else base_path
            resolved: dict[str, Path] = {}
            for cid in g.get("children", []):
                if cid not in objs:
                    errors.append(f"Dangling group child {cid}")
                    continue
                c = objs[cid]
                if c["isa"] == "PBXGroup":
                    resolved.update(walk_group(cid, cur_path))
                elif c["isa"] == "PBXFileReference" and c.get("sourceTree") == "<group>":
                    p = cur_path / c["path"]
                    if not p.exists():
                        errors.append(f"Missing referenced file on disk: {p.relative_to(ios_dir)}")
                    resolved[cid] = p
            return resolved

        root_obj = objs[root_id]
        resolved_files = walk_group(root_obj["mainGroup"], ios_dir)

        target_swift_files: dict[str, set[str]] = {}
        target_ids: set[str] = set()
        for tid in root_obj.get("targets", []):
            target_ids.add(tid)
            t = objs[tid]
            tname = t["name"]
            swifts: set[str] = set()
            for pid in t.get("buildPhases", []):
                p = objs[pid]
                for bfid in p.get("files", []):
                    bf = objs[bfid]
                    if "productRef" in bf:
                        pref = bf["productRef"]
                        if pref not in objs:
                            errors.append(f"Dangling buildFile productRef {pref}")
                        continue
                    fref = bf["fileRef"]
                    if fref not in objs:
                        errors.append(f"Dangling buildFile fileRef {fref}")
                        continue
                    if p["isa"] == "PBXSourcesBuildPhase" and fref in resolved_files:
                        swifts.add(resolved_files[fref].relative_to(ios_dir).as_posix())
            target_swift_files[tname] = swifts

        ui_target = config.get("ui_test_target")
        for tname in (app_target, test_target, *([ui_target] if ui_target else [])):
            tdir = ios_dir / tname
            if not tdir.is_dir():
                continue
            disk_swifts = {
                p.relative_to(ios_dir).as_posix()
                for p in tdir.rglob("*.swift")
                if not any(part.startswith(".") for part in p.relative_to(ios_dir).parts)
            }
            if disk_swifts and target_swift_files.get(tname, set()) != disk_swifts:
                errors.append(
                    f"Swift file mismatch for target {tname}: "
                    f"pbxproj={sorted(target_swift_files.get(tname, set()))} vs disk={sorted(disk_swifts)}"
                )

        # Validate xcscheme XML and BlueprintIdentifiers
        scheme_paths = [scheme_path]
        ui_scheme_path = scheme_path.parent / f"{ui_target}.xcscheme" if ui_target else None
        if ui_scheme_path is not None and ui_scheme_path.exists():
            scheme_paths.append(ui_scheme_path)
        for sp in scheme_paths:
            try:
                tree = ET.parse(sp)  # noqa: S314 - parses only local repo-generated xcscheme file
                scheme_ids = {
                    el.attrib["BlueprintIdentifier"]
                    for el in tree.findall(".//BuildableReference")
                    if "BlueprintIdentifier" in el.attrib
                }
                unknown_ids = scheme_ids - target_ids
                if unknown_ids:
                    errors.append(f"Scheme {sp.name} references unknown target UUIDs: {sorted(unknown_ids)}")
            except ET.ParseError as exc:
                errors.append(f"Invalid XML in {sp.name}: {exc}")

    # Validate optional Info.plist if present
    app_info_plist = ios_dir / app_target / "Info.plist"
    if app_info_plist.is_file() and plutil_bin:
        info_lint = subprocess.run(  # noqa: S603 - fixed local plutil binary, shell=False
            [plutil_bin, "-lint", str(app_info_plist)],
            check=False,
            capture_output=True,
            text=True,
        )
        if info_lint.returncode != 0:
            errors.append(
                f"Invalid Info.plist ({app_info_plist.relative_to(ios_dir)}): "
                f"{info_lint.stderr.strip() or info_lint.stdout.strip()}"
            )

    # Validate asset catalog Contents.json files
    for contents_json in (ios_dir / app_target).rglob("Contents.json"):
        try:
            json.loads(contents_json.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in {contents_json.relative_to(ios_dir)}: {exc}")

    return errors
