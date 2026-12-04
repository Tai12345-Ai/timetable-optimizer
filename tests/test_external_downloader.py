"""Offline tests for archive safety and transparent external-data provenance.

These tests never contact the internet. Small ZIP/XML fixtures are made inside
pytest's temporary directory; no remote benchmark or solver code is executed.
"""
from __future__ import annotations

import io
import json
from pathlib import Path
import stat
import urllib.error
import zipfile

import pytest

from scripts import fetch_external_data as downloader


MINIMAL_XML = b'''<?xml version="1.0" encoding="utf-8"?>
<HighSchoolTimetableArchive xmlns="urn:test:xhstt"><Instances><Instance Id="toy">
  <MetaData><Name>Offline inspection fixture</Name></MetaData>
  <Times><Time Id="p1"/><Time Id="p2"/></Times>
  <Resources>
    <ResourceTypes><ResourceType Id="Teacher"/><ResourceType Id="Class"/></ResourceTypes>
    <Resource Id="t1"><ResourceType Reference="Teacher"/></Resource>
    <Resource Id="c1"><ResourceType Reference="Class"/></Resource>
  </Resources>
  <Events>
    <Event Id="e1"><Duration>2</Duration><Resources>
      <Resource Reference="t1"/><Resource Reference="c1"/>
    </Resources></Event>
    <Event Id="e2"><Duration>1</Duration><Resources>
      <Resource><Role>Teacher</Role><ResourceType Reference="Teacher"/></Resource>
    </Resources></Event>
  </Events>
  <Constraints>
    <AssignTimeConstraint><Required>true</Required></AssignTimeConstraint>
    <PreferTimesConstraint><Required>false</Required></PreferTimesConstraint>
  </Constraints>
</Instance></Instances></HighSchoolTimetableArchive>'''


def make_zip(path: Path, members: dict[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for name, contents in members.items():
            info = zipfile.ZipInfo(name)
            # ZipInfo() turns os.sep into "/" on Windows; restore the raw name
            # so a backslash member really reaches the extractor under test.
            info.filename = name
            info.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(info, contents)


@pytest.mark.parametrize("name", ["../escape.xml", "/escape.xml", "a/../../escape.xml",
                                  "C:/escape.xml", r"a\escape.xml", "a/./escape.xml"])
def test_extraction_rejects_unsafe_paths_without_installing_partial_directory(tmp_path, name):
    archive = tmp_path / "unsafe.zip"
    make_zip(archive, {"ordinary.xml": MINIMAL_XML, name: b"bad"})
    destination = tmp_path / "output"
    with pytest.raises(ValueError):
        downloader.safe_extract(archive, destination)
    assert not destination.exists()
    assert not (tmp_path / "escape.xml").exists()


def test_extraction_rejects_symlink_before_writing(tmp_path):
    archive = tmp_path / "symlink.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        link = zipfile.ZipInfo("reference.xml")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        bundle.writestr(link, "../private.xml")
    with pytest.raises(ValueError, match="symlink"):
        downloader.safe_extract(archive, tmp_path / "output")
    assert not (tmp_path / "output").exists()


def test_extraction_rejects_case_collisions_on_windows_compatible_paths(tmp_path):
    archive = tmp_path / "collision.zip"
    make_zip(archive, {"Instance.xml": b"one", "instance.xml": b"two"})
    with pytest.raises(ValueError, match="case-colliding"):
        downloader.safe_extract(archive, tmp_path / "output")


def test_extraction_limits_expanded_size(tmp_path, monkeypatch):
    archive = tmp_path / "compressed.zip"
    make_zip(archive, {"data.xml": b"x" * 1000})
    monkeypatch.setattr(downloader, "MAX_TOTAL_BYTES", 100)
    with pytest.raises(ValueError, match="expanded-size"):
        downloader.safe_extract(archive, tmp_path / "output")
    assert not (tmp_path / "output").exists()


def test_normal_extraction_records_actual_bytes_and_checksum(tmp_path):
    archive = tmp_path / "ordinary.zip"
    make_zip(archive, {"nested/instance.xml": MINIMAL_XML})
    destination = tmp_path / "output"
    receipts = downloader.safe_extract(archive, destination)
    extracted = destination / "nested/instance.xml"
    assert extracted.read_bytes() == MINIMAL_XML
    assert receipts == [{"path": "nested/instance.xml", "bytes": len(MINIMAL_XML),
                         "sha256": downloader.digest(extracted)}]
    with pytest.raises(FileExistsError):
        downloader.safe_extract(archive, destination)


@pytest.mark.parametrize("url", ["http://www.utwente.nl/archive.zip",
                                 "https://example.com/archive.zip",
                                 "https://www.utwente.nl.evil.example/archive.zip",
                                 "https://user:secret@www.utwente.nl/archive.zip",
                                 "https://www.utwente.nl:444/archive.zip"])
def test_nonofficial_or_unsafe_redirect_destinations_are_rejected(url):
    with pytest.raises(ValueError):
        downloader.require_official_url(url)


def test_html_response_is_not_saved_as_a_benchmark_archive(tmp_path, monkeypatch):
    url = downloader.CATALOG["XHSTT-2014A"]["url"]

    class FakeResponse(io.BytesIO):
        status = 200
        headers = {"Content-Type": "text/html"}

        def geturl(self):
            return url

    class FakeOpener:
        def open(self, request, timeout):
            assert request.full_url == url
            return FakeResponse(b"<html>Download is unavailable</html>")

    monkeypatch.setattr(downloader.urllib.request, "build_opener", lambda *args: FakeOpener())
    target = tmp_path / "archive.zip"
    with pytest.raises(ValueError, match="not a ZIP"):
        downloader.download(url, target, timeout=1.0)
    assert not target.exists()
    assert not target.with_name(target.name + ".part").exists()


def test_xml_inspection_handles_namespaces_without_claiming_conversion(tmp_path):
    path = tmp_path / "fixture.xml"
    path.write_bytes(MINIMAL_XML)
    result = downloader.inspect_xml(path)
    assert result["status"] == "INSPECTED"
    item = result["instances"][0]
    assert item["instance_id"] == "toy"
    assert item["times"] == 2 and item["events"] == 2
    assert item["resource_types"] == {"Class": 1, "Teacher": 1}
    assert item["total_declared_duration"] == 3
    assert item["events_with_duration_gt_1"] == 1
    assert item["unresolved_resource_roles"] == 1
    assert item["constraints_required_true"] == 1
    assert item["constraints_other_or_missing_required"] == 1
    assert item["topic8_conversion"] == "NOT_ATTEMPTED"
    assert item["comparison_label"] == "original_XHSTT_not_a_Topic8_benchmark"


def test_xml_with_entity_declaration_is_not_parsed(tmp_path):
    path = tmp_path / "entities.xml"
    path.write_text('<!DOCTYPE root [<!ENTITY x "expansion">]><root>&x;</root>')
    assert downloader.inspect_xml(path)["status"] == "REJECTED_DTD_OR_ENTITY"


def fake_download(counter):
    def fetch(url, target, timeout):
        counter.append(url)
        make_zip(target, {"fixture.xml": MINIMAL_XML})
        return {"sha256": downloader.digest(target), "bytes": target.stat().st_size,
                "final_url": url, "http_status": 200, "content_type": "application/zip"}
    return fetch


def test_cached_download_verifies_members_and_preserves_acquisition_time(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(downloader, "download", fake_download(calls))
    first = downloader.run_one("XHSTT-2014A", tmp_path, 1.0, extract=True, force=False)
    second = downloader.run_one("XHSTT-2014A", tmp_path, 1.0, extract=True, force=False)
    assert first["status"] == "DOWNLOADED"
    assert second["status"] == "CACHED_VERIFIED"
    assert second["extraction_status"] == "CACHED_VERIFIED"
    assert second["observed_instance_count"] == 1
    assert second["downloaded_at_utc"] == first["downloaded_at_utc"]
    assert len(calls) == 1
    stored = json.loads((tmp_path / "receipts/XHSTT-2014A.json").read_text())
    assert stored["sha256"] == first["sha256"]


@pytest.mark.parametrize("tamper_archive", [True, False])
def test_tampered_archive_or_extracted_member_is_detected(tmp_path, monkeypatch, tamper_archive):
    calls = []
    monkeypatch.setattr(downloader, "download", fake_download(calls))
    first = downloader.run_one("XHSTT-2014A", tmp_path, 1.0, extract=True, force=False)
    assert first["status"] == "DOWNLOADED"
    if tamper_archive:
        (tmp_path / first["archive_path"]).write_bytes(b"replaced archive")
    else:
        (tmp_path / first["extracted_path"] / "fixture.xml").write_bytes(b"replaced XML")
    checked = downloader.run_one("XHSTT-2014A", tmp_path, 1.0, extract=True, force=False)
    assert checked["status"] == "FAILED"
    assert checked["error_type"] == "ValueError"
    assert len(calls) == 1


def test_network_failure_is_recorded_without_alternate_download_attempt(tmp_path, monkeypatch):
    calls = []

    def unavailable(url, target, timeout):
        calls.append(url)
        raise urllib.error.URLError("network unavailable in offline test")

    monkeypatch.setattr(downloader, "download", unavailable)
    result = downloader.run_one("XHSTT-2014", tmp_path, 1.0, extract=True, force=False)
    assert result["status"] == "FAILED"
    assert result["error_type"] == "URLError"
    assert "network unavailable" in result["error"]
    assert calls == [downloader.CATALOG["XHSTT-2014"]["url"]]
    assert not (tmp_path / "archives/XHSTT-2014.zip").exists()
    assert (tmp_path / "receipts/XHSTT-2014.json").is_file()
