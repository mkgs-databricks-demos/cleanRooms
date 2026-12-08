import pytest
from cleanroomsdk.manifest.sharing_id import parse_sharing_identifier, SharingIdentifierError

UUID = "0123abcd-4567-89ef-0123-456789abcdef"


@pytest.mark.parametrize("raw", [
    f"aws:eu-west-1:{UUID}:1234567890123456:jane@partner.example.com",
    f"aws:eu-west-1:{UUID} 1234567890123456 jane@partner.example.com",
    f"aws:eu-west-1:{UUID}/1234567890123456/jane@partner.example.com",
    f"  aws:eu-west-1:{UUID}:1234567890123456:jane@partner.example.com\n",
])
def test_tolerant_formats(raw):
    s = parse_sharing_identifier(raw)
    assert (s.cloud, s.region, s.workspace_id, s.email) == ("aws", "eu-west-1", 1234567890123456, "jane@partner.example.com")


@pytest.mark.parametrize("raw", ["", "jane@x.com", f"aws:eu-west-1:{UUID}:jane@x.com",
                                 f"aws:eu-west-1:{UUID}:123456789:987654321:jane@x.com"])
def test_rejects_incomplete(raw):
    with pytest.raises(SharingIdentifierError):
        parse_sharing_identifier(raw)
