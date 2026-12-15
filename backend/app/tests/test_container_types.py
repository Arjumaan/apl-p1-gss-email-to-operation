import json
from typing import Any

import pytest

from app.services.extract import extract
from app.services.llm import MockClient
from app.services.rules import DATA_PATH, container_types, normalize_container_type
from app.tests.test_ai import FakeClient


@pytest.mark.parametrize(
    "raw,canonical",
    [
        ("20' GP", "20GP"),
        ("20 ft", "20GP"),
        ("20FT", "20GP"),
        ("20 ft container", "20GP"),
        ("40' standard", "40GP"),
        ("40 ft container", "40GP"),
        ("40' HQ", "40HC"),
        ("40 high cube", "40HC"),
        ("40HC", "40HC"),
        ("40 reefer", "40RH"),
        ("40RH", "40RH"),
        ("40' reefer HC", "40RH"),
        ("reefer 40ft", "40RH"),
        ("LCL", "LCL"),
        ("45HC", "45HC"),
        ("40GP", "40GP"),
    ],
)
def test_rule_and_model_use_the_same_canonicalizer(raw: str, canonical: str) -> None:
    assert container_types(f"Please quote {raw} equipment") == [canonical]
    assert normalize_container_type(raw) == canonical
    result = extract(
        {"subject": "Enquiry", "body_text": "Equipment details to follow."},
        FakeClient([json.dumps({"container_type": raw})]),
    )
    assert result.result.container_type == canonical


def test_bare_reefer_uses_explicit_size_context() -> None:
    assert normalize_container_type("reefer", "Please quote a 40 ft reefer") == "40RH"
    assert normalize_container_type("reefer", "Reefer equipment, 40ft please") == "40RH"
    assert normalize_container_type("reefer") == "reefer"


def test_ambiguous_rules_do_not_override_the_model() -> None:
    email = {"subject": "Two options", "body_text": "2 x 40HC or 1 x 20GP."}
    result = extract(email, FakeClient(['{"container_type":"20\u0027 GP"}']))
    assert result.rule_hits["container_types"] == ["40HC", "20GP"]
    assert result.result.container_type == "20GP"
    assert normalize_container_type("40HC or 20GP") is None
    assert normalize_container_type("unrecognized equipment") is None


@pytest.mark.parametrize(
    "key,canonical",
    [
        ("S042", "40RH"),
        ("S043", "40RH"),
        ("S092", "40RH"),
        ("S059", "LCL"),
        ("S096", "LCL"),
        ("S099", "LCL"),
    ],
)
def test_reefer_and_lcl_dataset_rows(key: str, canonical: str) -> None:
    rows: list[dict[str, Any]] = json.loads(
        (DATA_PATH / "sample_emails.json").read_text()
    )
    sample = next(row for row in rows if row["key"] == key)
    assert canonical in container_types(sample["subject"] + " " + sample["body_text"])
    assert extract(sample, MockClient()).result.container_type == canonical
