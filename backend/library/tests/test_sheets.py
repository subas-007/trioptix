"""The Excel import kit (Spec §2.5): templates carry no text; a filled workbook becomes a library."""

from __future__ import annotations

import io
from typing import Any

import openpyxl
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from conftest import grant
from library import services, sheets
from library.models import RequirementNode, StoredLibrary

pytestmark = pytest.mark.django_db
URL = "/api/stored-libraries/"


def _book(meta: dict[str, str], rows: list[list[str]], groups: list[list[str]] | None = None) -> bytes:
    book = openpyxl.Workbook()
    lib = book.active
    lib.title = "Library"
    for k, v in meta.items():
        lib.append([k, v])
    req = book.create_sheet("Requirements")
    req.append(["ref_id", "parent_ref_id", "name", "description", "assessable", "importance", "groups"])
    for row in rows:
        req.append(row)
    if groups is not None:
        g = book.create_sheet("Groups")
        g.append(["ref_id", "name", "default_selected"])
        for row in groups:
            g.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


META = {"ref_id": "ACME-STD", "name": "Acme standard", "provider": "Acme", "copyright": "Licensed to us"}


def _upload(client: Any, raw: bytes, name: str = "framework.xlsx") -> Any:
    return client.post(f"{URL}upload/", {"file": SimpleUploadedFile(name, raw)}, format="multipart")


def test_workbook_becomes_a_library_and_loads(admin_client, root):
    raw = _book(
        META,
        [
            ["1", "", "Governance", "", "", "", ""],
            ["1.1", "1", "Policy", "Have a policy.", "", "mandatory", "core"],
            ["1.2", 1.0, "Roles", "Name the roles.", "yes", "Nice to have", "core, extra"],
        ],
        groups=[["core", "Core", "yes"], ["extra", "Extra", "no"]],
    )
    resp = _upload(admin_client, raw)
    assert resp.status_code == 201, resp.content
    stored = StoredLibrary.objects.get(urn="urn:custom:risk:library:acme-std")
    assert stored.copyright == "Licensed to us" and stored.provider == "Acme" and not stored.builtin
    library = services.import_library(stored)
    nodes = {n.ref_id: n for n in RequirementNode.objects.filter(framework__library=library)}
    assert not nodes["1"].assessable and nodes["1.1"].assessable  # headings found from the tree
    assert nodes["1.2"].parent_urn == nodes["1"].urn  # a number typed as 1.0 still means "1"
    assert nodes["1.2"].importance == "nice_to_have" and nodes["1.2"].implementation_groups == [
        "core",
        "extra",
    ]


def test_every_problem_is_reported_with_its_row(admin_client):
    raw = _book(
        {"ref_id": "X", "name": "X", "provider": "Acme"},  # no copyright
        [
            ["1", "9", "Bad parent", "", "", "", ""],
            ["1", "", "Duplicate", "", "", "", ""],
            ["2", "", "Odd flag", "", "maybe", "urgent", ""],
        ],
    )
    resp = _upload(admin_client, raw)
    assert resp.status_code == 400
    errors = resp.json()["errors"]
    assert any("copyright is required" in e for e in errors)
    assert any("row 2" in e and "parent_ref_id 9" in e for e in errors)
    assert any("row 3" in e and "also used on row 2" in e for e in errors)
    assert any("row 4" in e and "assessable must be yes or no" in e for e in errors)
    assert any("row 4" in e and "importance must be one of" in e for e in errors)
    assert not StoredLibrary.objects.filter(urn__startswith="urn:custom:").exists()


def test_unknown_group_is_refused_by_the_library_rules(admin_client):
    raw = _book(META, [["1", "", "Req", "", "", "", "missing"]])
    resp = _upload(admin_client, raw)
    assert resp.status_code == 400 and any("unknown implementation group" in e for e in resp.json()["errors"])


def test_not_a_workbook(admin_client):
    resp = _upload(admin_client, b"PK\x03\x04 not really a zip", "broken.xlsx")
    assert resp.status_code == 400 and "Excel workbook" in resp.json()["errors"][0]
    assert openpyxl.xml.DEFUSEDXML  # workbooks are parsed with defusedxml


def test_templates_carry_numbering_only_and_round_trip(admin_client, root):
    listing = admin_client.get(f"{URL}templates/")
    assert listing.status_code == 200
    by_key = {t["key"]: t for t in listing.json()}
    assert by_key["iso-27001-2022"]["requirements"] == 93 + 30  # Annex A controls + clause leaves
    assert by_key["cis-controls-v8.1"]["requirements"] == 153
    assert by_key["csa-ccm-v4"]["requirements"] == 197
    assert by_key["cobit-2019"]["requirements"] == 40
    assert by_key["soc-2"]["requirements"] == 33 + 3 + 2 + 5 + 18

    resp = admin_client.get(f"{URL}templates/iso-27001-2022/")
    assert resp.status_code == 200 and resp["Content-Type"] == sheets.XLSX
    book = openpyxl.load_workbook(io.BytesIO(resp.content))
    req = book["Requirements"]
    rows = list(req.iter_rows(min_row=2, values_only=True))
    assert all(not r[2] and not r[3] for r in rows)  # no names, no descriptions: no copyrighted text
    assert ("A.8.34", "A.8") in {(r[0], r[1]) for r in rows} and ("9.3.3", "9.3") in {
        (r[0], r[1]) for r in rows
    }

    # The customer fills in their licensed text, then uploads the same workbook.
    for row in req.iter_rows(min_row=2):
        row[2].value = f"Name of {row[0].value}"
    lib = book["Library"]
    for row in lib.iter_rows():
        if row[0].value == "copyright":
            row[1].value = "© ISO/IEC; our licensed copy, internal use"
    out = io.BytesIO()
    book.save(out)
    stored = _upload(admin_client, out.getvalue())
    assert stored.status_code == 201, stored.content
    library = services.import_library(StoredLibrary.objects.get(pk=stored.json()["id"]))
    assert RequirementNode.objects.filter(framework__library=library, assessable=True).count() == 123
    assert admin_client.get(f"{URL}templates/nope/").status_code == 404


def test_templates_need_the_upload_right(make_user, make_domain, client_for):
    reader = make_user()
    grant(reader, make_domain("Corp"), "Reader")
    client = client_for(reader)
    assert client.get(f"{URL}templates/").status_code == 403
    assert client.get(f"{URL}templates/blank/").status_code == 403


def test_every_template_downloads_and_parses_once_named(admin_client):
    for key in sheets.TEMPLATES:
        book = openpyxl.load_workbook(io.BytesIO(sheets.template_workbook(key)))
        assert book.sheetnames == ["Read me", "Library", "Requirements", "Groups"], key
