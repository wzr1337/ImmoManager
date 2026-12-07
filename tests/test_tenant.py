from models.tenant import Tenant


def _tenant(first_name: str) -> Tenant:
    return Tenant(
        id=1,
        first_name=first_name,
        last_name="Beispiel",
        street="Beispielstr. 5",
        postal_code="20095",
        city="Hamburg",
    )


def test_full_name_joins_first_and_last_name():
    assert _tenant("Erika").full_name == "Erika Beispiel"


def test_full_name_without_first_name_has_no_leading_space():
    assert _tenant("").full_name == "Beispiel"
