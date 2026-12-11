"""Confirmed sharing-identifier format from the S2 spike (2026-12-09). Synthetic values, real shape."""
import pytest
from cleanroomsdk.manifest.sharing_id import parse_sharing_identifier

REAL_SHAPE = "aws:us-east-1:0a1b2c3d-4e5f-6071-8293-a4b5c6d7e8f9:1234567890123456:analyst@example.com"


def test_exact_format():
    sid = parse_sharing_identifier(REAL_SHAPE)
    assert sid.global_metastore_id == "aws:us-east-1:0a1b2c3d-4e5f-6071-8293-a4b5c6d7e8f9"
    assert (sid.cloud, sid.region, sid.workspace_id, sid.email) == ("aws", "us-east-1", 1234567890123456, "analyst@example.com")


def test_exact_format_with_whitespace():
    assert parse_sharing_identifier("  " + REAL_SHAPE + "\n").workspace_id == 1234567890123456


@pytest.mark.parametrize("bad", ["aws:us-east-1:not-a-uuid:123:a@b.co", "", "analyst@example.com"])
def test_rejects_malformed(bad):
    with pytest.raises(ValueError):
        parse_sharing_identifier(bad)
