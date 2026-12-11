"""Public check of a part's NFC tag : the back-office shows when it was last verified."""

import pytest

from haeron_guitar_api.models import Part, PartNFCIdentity
from haeron_guitar_api.part.part_service import PartService
from haeron_guitar_api.tag.sdm import calculate_sdmmac

from .product_configurator.test_configurator import starlight  # noqa: F401  (fixture)
from .test_production import workshop  # noqa: F401  (fixture)

UID = "04a1b2c3d4e5f6"


def read(counter):
    """What the tag puts in its URL for this read (test key : 16 zero bytes)."""
    ctr = counter.to_bytes(3, "big")
    cmac = calculate_sdmmac(bytes(16), bytes.fromhex(UID) + ctr[::-1])
    return ctr.hex(), cmac.hex()


@pytest.mark.django_db
def test_a_good_read_is_dated_and_a_replay_or_a_bad_cmac_is_refused(workshop):  # noqa: F811
    part = Part.objects.create(serial_number="P-NFC", part_model=workshop["part_model"], batch=workshop["batch"])
    identity = PartNFCIdentity.objects.create(part=part, batch=workshop["batch"], nfc_uid=UID, status="active", key_version=1)

    ctr, cmac = read(5)
    assert PartService.verify_part_authenticity("P-NFC", UID, ctr, cmac, test_run=True)
    identity.refresh_from_db()
    first = identity.last_verified_at
    assert first is not None and identity.last_seen_counter == 5

    # the same URL again (replay) and a forged CMAC : refused, the date does not move
    assert not PartService.verify_part_authenticity("P-NFC", UID, ctr, cmac, test_run=True)
    assert not PartService.verify_part_authenticity("P-NFC", UID, read(6)[0], "00" * 8, test_run=True)
    identity.refresh_from_db()
    assert identity.last_verified_at == first and identity.last_seen_counter == 5
