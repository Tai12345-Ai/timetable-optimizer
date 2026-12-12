#!/usr/bin/env python3
"""Fetch original XHSTT archives from their official host and record provenance.

Only Python's standard library is used. Remote code is never executed. ZIP
members are checked before extraction; symlinks, traversal and oversized data
are rejected. The XML inspection is descriptive, NOT a Topic8 conversion.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import sys
import tempfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OFFICIAL_HOST = "www.utwente.nl"
BASE = f"https://{OFFICIAL_HOST}/en/eemcs/dmmp/hstt/archives"
CATALOG = {
    "XHSTT-2014A": {
        "url": f"{BASE}/XHSTT-2014A/XHSTT-2014A.zip",
        "landing_page": f"{BASE}/XHSTT-2014A/",
        "description": "Official artificial high-school timetabling archive",
        "expected_instance_count_from_landing_page": 9,
    },
    "XHSTT-2014": {
        "url": f"{BASE}/XHSTT-2014/XHSTT-2014.zip",
        "landing_page": f"{BASE}/XHSTT-2014/",
        "description": "Official high-school timetabling archive without solutions",
        "expected_instance_count_from_landing_page": 25,
    },
    "ALL_INSTANCES": {
        "url": f"{BASE}/ALL_INSTANCES.zip",
        "landing_page": f"{BASE}/",
        "description": "Official archive of the latest version of every contributed instance "
                       "(version 16 Nov 2022, 12 countries, 48 datasets per the archives table)",
        "expected_instance_count_from_landing_page": 48,
    },
}
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
MAX_MEMBER_BYTES = 64 * 1024 * 1024
MAX_TOTAL_BYTES = 256 * 1024 * 1024
MAX_MEMBERS = 10000
MAX_XML_BYTES = 64 * 1024 * 1024
CHUNK = 1024 * 1024


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for data in iter(lambda: stream.read(CHUNK), b""):
            result.update(data)
    return result.hexdigest()


def require_official_url(url: str) -> None:
    parsed = urllib.parse.urlsplit(url)
    if (parsed.scheme != "https" or parsed.hostname != OFFICIAL_HOST
            or parsed.username or parsed.password or parsed.port not in (None, 443)):
        raise ValueError(f"Refusing non-official or non-HTTPS redirect: {url}")


class OfficialRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        require_official_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url: str, target: Path, timeout: float) -> dict:
    require_official_url(url)
    target.parent.mkdir(parents=True, exist_ok=True)
    opener = urllib.request.build_opener(OfficialRedirectHandler())
    request = urllib.request.Request(url, headers={"User-Agent": "Topic8-research-data-fetcher/1.0"})
    partial = target.with_name(target.name + ".part")
    partial.unlink(missing_ok=True)
    try:
        with opener.open(request, timeout=timeout) as response, partial.open("xb") as out:
            require_official_url(response.geturl())
            length = response.headers.get("Content-Length")
            if length is not None and int(length) > MAX_ARCHIVE_BYTES:
                raise ValueError("Archive exceeds the configured download size limit")
            received = 0
            sha = hashlib.sha256()
            while True:
                chunk = response.read(CHUNK)
                if not chunk:
                    break
                received += len(chunk)
                if received > MAX_ARCHIVE_BYTES:
                    raise ValueError("Archive exceeds the configured download size limit")
                out.write(chunk)
                sha.update(chunk)
            metadata = {
                "final_url": response.geturl(),
                "http_status": response.status,
                "content_type": response.headers.get("Content-Type"),
                "etag": response.headers.get("ETag"),
                "last_modified": response.headers.get("Last-Modified"),
                "bytes": received,
                "sha256": sha.hexdigest(),
            }
        if not zipfile.is_zipfile(partial):
            raise ValueError("Server response is not a ZIP archive; no archive was installed")
        partial.replace(target)
        return metadata
    finally:
        partial.unlink(missing_ok=True)


def member_relative_path(info: zipfile.ZipInfo) -> Path:
    name = info.filename
    # On Windows, zipfile rewrites "\" to "/" in ``filename`` when reading an
    # archive; the raw member name survives only in ``orig_filename``. Check
    # both so the same archive is rejected on every platform.
    raw = getattr(info, "orig_filename", name) or name
    if (not name or "\x00" in name or "\\" in name or "\\" in raw
            or name.startswith("/")):
        raise ValueError(f"Unsafe archive path: {raw!r}")
    relative = PurePosixPath(name)
    if (not relative.parts or relative.is_absolute()
            or any(part in ("..", ".") or ":" in part for part in name.split("/") if part)):
        raise ValueError(f"Unsafe archive path: {name!r}")
    mode = (info.external_attr >> 16) & 0xFFFF
    file_type = stat.S_IFMT(mode)
    if stat.S_ISLNK(mode) or file_type not in (0, stat.S_IFREG, stat.S_IFDIR):
        raise ValueError(f"Refusing symlink or special ZIP member: {name!r}")
    if info.flag_bits & 1:
        raise ValueError(f"Encrypted ZIP member is not supported: {name!r}")
    if info.file_size > MAX_MEMBER_BYTES:
        raise ValueError(f"Oversized ZIP member: {name!r}")
    return Path(*relative.parts)


def safe_extract(archive: Path, destination: Path) -> list[dict]:
    """Extract into a fresh directory; never follow archive-provided links."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(f"Extraction directory already exists: {destination}")
    with zipfile.ZipFile(archive) as bundle:
        members = bundle.infolist()
        if len(members) > MAX_MEMBERS or sum(i.file_size for i in members) > MAX_TOTAL_BYTES:
            raise ValueError("Archive exceeds member-count or expanded-size limit")
        checked = [(info, member_relative_path(info)) for info in members]
        names = [str(relative).casefold() for _, relative in checked]
        if len(names) != len(set(names)):
            raise ValueError("Archive contains duplicate or case-colliding paths")
        receipts = []
        with tempfile.TemporaryDirectory(prefix=".xhstt-extract-", dir=destination.parent) as temp_name:
            staging = Path(temp_name) / "content"
            staging.mkdir()
            for info, relative in checked:
                target = staging / relative
                if info.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                copied = 0
                sha = hashlib.sha256()
                with bundle.open(info) as source, target.open("xb") as output:
                    while True:
                        chunk = source.read(CHUNK)
                        if not chunk:
                            break
                        copied += len(chunk)
                        if copied > MAX_MEMBER_BYTES or copied > info.file_size:
                            raise ValueError(f"ZIP member size mismatch: {info.filename}")
                        output.write(chunk)
                        sha.update(chunk)
                if copied != info.file_size:
                    raise ValueError(f"ZIP member size mismatch: {info.filename}")
                os.chmod(target, 0o644)
                receipts.append({"path": relative.as_posix(), "bytes": copied, "sha256": sha.hexdigest()})
            staging.replace(destination)
    return receipts


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def child(element: ET.Element | None, name: str) -> ET.Element | None:
    if element is not None:
        for item in element:
            if local_name(item.tag) == name:
                return item
    return None


def children(element: ET.Element | None, name: str) -> list[ET.Element]:
    return [item for item in element if local_name(item.tag) == name] if element is not None else []


def child_text(element: ET.Element | None, name: str) -> str | None:
    value = child(element, name)
    return value.text.strip() if value is not None and value.text else None


def inspect_xml(path: Path) -> dict:
    """Report schema-level counts, without claiming semantic conversion."""
    if path.stat().st_size > MAX_XML_BYTES:
        return {"file": path.name, "status": "SKIPPED_SIZE_LIMIT"}
    payload = path.read_bytes()
    if b"\x00" in payload:
        return {"file": path.name, "status": "REJECTED_NON_UTF8_BYTE_ENCODING"}
    if b"<!DOCTYPE" in payload.upper() or b"<!ENTITY" in payload.upper():
        return {"file": path.name, "status": "REJECTED_DTD_OR_ENTITY"}
    root = ET.fromstring(payload)
    records = []
    for element in root.iter():
        if local_name(element.tag) != "Instance" or child(element, "Events") is None:
            continue
        times = children(child(element, "Times"), "Time")
        resources = children(child(element, "Resources"), "Resource")
        events = children(child(element, "Events"), "Event")
        constraints = list(child(element, "Constraints")) if child(element, "Constraints") is not None else []
        resource_types = Counter()
        for resource in resources:
            kind = child(resource, "ResourceType")
            resource_types[kind.attrib.get("Reference", "<unknown>") if kind is not None else "<unknown>"] += 1
        durations = []
        unresolved_roles = 0
        for event in events:
            value = child_text(event, "Duration")
            if value is not None and value.isdigit():
                durations.append(int(value))
            unresolved_roles += sum("Reference" not in r.attrib for r in children(child(event, "Resources"), "Resource"))
        types = Counter(local_name(item.tag) for item in constraints)
        hard = sum((child_text(item, "Required") or "").lower() == "true" for item in constraints)
        records.append({
            "instance_id": element.attrib.get("Id"),
            "name": child_text(child(element, "MetaData"), "Name"),
            "times": len(times),
            "resources": len(resources),
            "resource_types": dict(sorted(resource_types.items())),
            "events": len(events),
            "total_declared_duration": sum(durations),
            "events_with_duration_gt_1": sum(value > 1 for value in durations),
            "events_with_missing_or_invalid_duration": len(events) - len(durations),
            "unresolved_resource_roles": unresolved_roles,
            "constraint_types": dict(sorted(types.items())),
            "constraints_required_true": hard,
            "constraints_other_or_missing_required": len(constraints) - hard,
            "topic8_conversion": "NOT_ATTEMPTED",
            "comparison_label": "original_XHSTT_not_a_Topic8_benchmark",
        })
    return {"file": path.name, "status": "INSPECTED" if records else "NO_INSTANCE_ELEMENTS", "instances": records}


def run_one(name: str, output: Path, timeout: float, extract: bool, force: bool) -> dict:
    spec = CATALOG[name]
    archive = output / "archives" / f"{name}.zip"
    receipt_path = output / "receipts" / f"{name}.json"
    prior = json.loads(receipt_path.read_text()) if receipt_path.exists() else None
    receipt = {"dataset": name, **spec, "attempted_at_utc": utc_now(),
               "archive_path": archive.relative_to(output).as_posix(),
               "origin": "official_original", "topic8_conversion": "NOT_ATTEMPTED",
               "checksum_note": "SHA-256 is a locally observed receipt, not an upstream signed checksum."}
    try:
        if archive.exists() and not force:
            sha = digest(archive)
            if not prior or prior.get("sha256") != sha:
                raise ValueError("Existing archive has no matching receipt. Move it away or use --force to download the official URL again.")
            receipt.update({key: prior[key] for key in ("final_url", "http_status", "content_type", "etag", "last_modified") if key in prior})
            receipt.update({"status": "CACHED_VERIFIED", "sha256": sha, "bytes": archive.stat().st_size,
                            "downloaded_at_utc": prior.get("downloaded_at_utc", prior.get("attempted_at_utc"))})
        else:
            receipt.update(download(spec["url"], archive, timeout))
            receipt["status"] = "DOWNLOADED"
            receipt["downloaded_at_utc"] = utc_now()
        if extract:
            destination = output / "extracted" / f"{name}-{receipt['sha256'][:12]}"
            extraction_receipt = destination / "_extraction_receipt.json"
            if destination.exists():
                if destination.is_symlink() or not extraction_receipt.is_file() or extraction_receipt.is_symlink():
                    raise ValueError(f"Existing extraction directory lacks its receipt: {destination}")
                members = json.loads(extraction_receipt.read_text(encoding="utf-8"))
                for member in members:
                    relative = member_relative_path(zipfile.ZipInfo(member["path"]))
                    existing = destination / relative
                    if (not existing.is_file() or any(part.is_symlink() for part in (existing, *existing.parents) if part.is_relative_to(destination))
                            or not existing.resolve().is_relative_to(destination.resolve())
                            or digest(existing) != member["sha256"]):
                        raise ValueError(f"Extracted member differs from receipt: {member['path']}")
                receipt["extraction_status"] = "CACHED_VERIFIED"
            else:
                members = safe_extract(archive, destination)
                write_json(extraction_receipt, members)
                receipt["extraction_status"] = "EXTRACTED"
            receipt["extracted_path"] = destination.relative_to(output).as_posix()
            receipt["extracted_members"] = members
            inspections = []
            for item in members:
                path = destination / item["path"]
                if path.suffix.lower() == ".xml":
                    try:
                        result = inspect_xml(path)
                        result["file"] = item["path"]
                        inspections.append(result)
                    except (ET.ParseError, ValueError, OSError) as error:
                        inspections.append({"file": item["path"], "status": "INSPECTION_ERROR", "error": str(error)})
            receipt["xml_inspection"] = inspections
            receipt["observed_instance_count"] = sum(len(i.get("instances", [])) for i in inspections)
    except Exception as error:
        receipt["status"] = "FAILED"
        receipt["error_type"] = type(error).__name__
        receipt["error"] = str(error)
        receipt["failure_policy"] = "No alternative host, proxy, credentials, or permission escalation attempted."
    receipt["completed_at_utc"] = utc_now()
    write_json(receipt_path, receipt)
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", choices=[*CATALOG, "all"], default="all")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "data" / "external")
    parser.add_argument("--timeout", type=float, default=20.0, help="Per-network-operation timeout in seconds")
    parser.add_argument("--extract", action="store_true", help="Safely extract and inspect XML; never convert or execute it")
    parser.add_argument("--force", action="store_true", help="Fetch the same official URL again instead of reusing a verified archive")
    parser.add_argument("--list", action="store_true", help="Print the verified source catalog without network requests")
    args = parser.parse_args()
    if args.list:
        print(json.dumps(CATALOG, indent=2))
        return 0
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    names = list(CATALOG) if args.dataset == "all" else [args.dataset]
    results = [run_one(name, output, args.timeout, args.extract, args.force) for name in names]
    all_receipts = []
    for name in CATALOG:
        path = output / "receipts" / f"{name}.json"
        if path.exists():
            all_receipts.append(json.loads(path.read_text(encoding="utf-8")))
    write_json(output / "manifest.json", {
        "schema_version": 1, "updated_at_utc": utc_now(),
        "purpose": "Original external archives and provenance; not native Topic8 benchmark instances",
        "semantic_warning": "XHSTT may split events, fix/assign multiple resource types, and optimize weighted hard/soft costs. No lossless general conversion is claimed.",
        "datasets": all_receipts,
    })
    for result in results:
        suffix = result.get("error", result.get("sha256", ""))
        print(f"{result['dataset']}: {result['status']} {suffix}")
    return 1 if any(result["status"] == "FAILED" for result in results) else 0


if __name__ == "__main__":
    sys.exit(main())
