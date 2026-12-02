"""Gespeicherter Preisverlauf als Vergleichshinweis am Angebot; nur lokale SQLite."""
import pytest

from supermarkt import config, history, service


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "HISTORY_DB", tmp_path / "history.db")


def snapshot(price_rewe=2.49, price_lidl=2.29):
    return {"offers": [
        {"offer_id": "a", "retailer": "REWE", "brand": "", "name": "Cola 1,5 l", "price": price_rewe, "match_key": "cola"},
        {"offer_id": "b", "retailer": "Lidl", "brand": "", "name": "Cola 1,5 l", "price": price_lidl, "match_key": "cola"},
    ]}


def offer(retailer, price, key="cola", name="Cola 1,5 l"):
    return service.Offer(
        offer_id=key, retailer=retailer, category="", name=name, brand="", description="",
        price=price, base_price=None, base_unit="", pack_signature="", validity_label="",
        match_key=key, source_url="",
    )


def test_reference_reports_lowest_and_days():
    history.record("01067", snapshot())
    references = history.price_references("01067", [("REWE", "cola"), ("Lidl", "cola")])
    assert references[("REWE", "cola")]["lowest_cents"] == 249
    assert references[("Lidl", "cola")]["lowest_cents"] == 229
    assert references[("REWE", "cola")]["days_seen"] == 1
    assert history.price_references("01067", []) == {}


def test_reference_survives_lower_price_on_a_later_day(monkeypatch):
    days = iter(["2026-01-01", "2026-01-02"])
    monkeypatch.setattr(history, "_today", lambda: next(days))
    history.record("01067", snapshot())
    history.record("01067", snapshot(price_rewe=1.99))
    references = history.price_references("01067", [("REWE", "cola")])
    assert references[("REWE", "cola")]["lowest_cents"] == 199
    assert references[("REWE", "cola")]["days_seen"] == 2


def test_service_attaches_lowest_note():
    history.record("01067", snapshot(price_rewe=1.99, price_lidl=1.89))
    offers = [offer("REWE", 1.99), offer("Lidl", 2.29)]
    rendered = service.SupermarketEngine._with_price_history(
        "01067", offers, [service.offer_for_response(item, include_image_urls=False) for item in offers],
    )
    assert rendered[0]["price_history_is_lowest"] is True
    assert "tiefster" in rendered[0]["price_history_note"]
    assert rendered[0]["price_history_days_seen"] == 1
    assert rendered[1]["price_history_is_lowest"] is False
    assert "1,89" in rendered[1]["price_history_note"]


def test_service_stays_silent_without_history():
    offers = [offer("REWE", 2.49)]
    rendered = service.SupermarketEngine._with_price_history(
        "01067", offers, [service.offer_for_response(item, include_image_urls=False) for item in offers],
    )
    assert "price_history_note" not in rendered[0]


def test_service_survives_history_errors(monkeypatch):
    def broken(*_args, **_kwargs):
        raise RuntimeError("Datenbank kaputt")
    monkeypatch.setattr(history, "price_references", broken)
    offers = [offer("REWE", 2.49)]
    rendered = service.SupermarketEngine._with_price_history(
        "01067", offers, [service.offer_for_response(item, include_image_urls=False) for item in offers],
    )
    assert "price_history_note" not in rendered[0]


def test_lookup_key_matches_record():
    assert history.lookup_key("Almdudler", "Almdudler Cola") == "Almdudler Cola"
    assert history.lookup_key("Coca-Cola", "Cola 1,5 l") == "Coca-Cola Cola 1,5 l"
    assert history.lookup_key("", "Cola", match_key="cola-15") == "cola-15"
    assert history.lookup_key("", "Cola", offer_id="x1") == "x1"
