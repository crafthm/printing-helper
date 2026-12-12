"""Unit tests for the printer registry, resolution and preferences."""

import pytest

import registry
from errors import PrinterError, UsageError


@pytest.fixture
def printers(data_dir):
    data = registry.load_printers()
    registry.add_printer(data, aliases=["办公室"], transport="socket",
                         host="192.168.1.42", port=9100)
    registry.add_printer(data, aliases=["楼下"], transport="cups",
                         queue="HP-LaserJet-1020")
    return registry.load_printers()


class TestHelpers:
    def test_slugify(self):
        assert registry.slugify("HP LaserJet 1020") == "hp-laserjet-1020"
        assert registry.slugify("///") == "printer"

    def test_make_slot(self):
        assert registry.make_slot("socket", "192.168.1.42", 9100, None, []) \
            == "net-192-168-1-42"
        assert registry.make_slot("socket", "10.0.0.1", 9200, None, []) \
            == "net-10-0-0-1-9200"
        assert registry.make_slot("cups", None, None, "My Queue", []) \
            == "cups-my-queue"


class TestAddPrinter:
    def test_first_printer_becomes_default(self, printers):
        assert printers["default"] == "net-192-168-1-42"
        assert set(printers["printers"]) == {"net-192-168-1-42",
                                             "cups-hp-laserjet-1020"}

    def test_defaults_and_alias_merge(self, printers):
        printer = printers["printers"]["net-192-168-1-42"]
        assert printer["paper"] == "A4"
        assert printer["raw_format"] == "pdf"
        assert "办公室" in printer["aliases"]
        assert "192.168.1.42" in printer["aliases"]  # host auto-aliased

    def test_persistence_roundtrip(self, printers):
        reloaded = registry.load_printers()
        assert reloaded["printers"]["net-192-168-1-42"]["transport"] == "socket"


class TestResolve:
    def test_exact_slot(self, printers):
        result = registry.resolve(printers, "net-192-168-1-42")
        assert result["chosen"] == "net-192-168-1-42"

    def test_alias(self, printers):
        assert registry.resolve(printers, "办公室")["chosen"] == "net-192-168-1-42"

    def test_queue_name(self, printers):
        result = registry.resolve(printers, "HP-LaserJet-1020")
        assert result["chosen"] == "cups-hp-laserjet-1020"

    def test_default_word(self, printers):
        assert registry.resolve(printers, "默认")["chosen"] == "net-192-168-1-42"

    def test_last_word_falls_back_to_default(self, printers):
        result = registry.resolve(printers, "上次")
        assert result["chosen"] == "net-192-168-1-42"
        assert "回退" in result["reason"]

    def test_last_word_uses_most_recent(self, printers):
        registry.touch(printers, "cups-hp-laserjet-1020")
        result = registry.resolve(printers, "上次")
        assert result["chosen"] == "cups-hp-laserjet-1020"

    def test_no_match_for_unrelated_query(self, printers):
        result = registry.resolve(printers, "激光")  # no field contains it
        assert result["chosen"] is None
        assert result["matches"] == []

    def test_partial_match_single_candidate(self, printers):
        result = registry.resolve(printers, "楼下")
        assert result["chosen"] == "cups-hp-laserjet-1020"

    def test_not_found(self, printers):
        result = registry.resolve(printers, "火星打印机")
        assert result["chosen"] is None
        assert result["matches"] == []

    def test_get_printer_raises_when_unknown(self, printers):
        with pytest.raises(PrinterError):
            registry.get_printer(printers, "不存在的打印机")

    def test_get_printer_ambiguous_lists_candidates(self, printers):
        registry.add_printer(printers, aliases=["办公室"], transport="socket",
                             host="192.168.9.9", slot="net-192-168-9-9")
        with pytest.raises(PrinterError) as excinfo:
            registry.get_printer(printers, "办公室")
        assert len(excinfo.value.payload["matches"]) == 2


class TestDefaultAndRemove:
    def test_set_default(self, printers):
        slot, _ = registry.set_default(printers, "cups-hp-laserjet-1020")
        assert slot == "cups-hp-laserjet-1020"
        assert registry.load_printers()["default"] == slot

    def test_remove_reassigns_default(self, printers):
        removed = registry.remove_printer(printers, "办公室")
        assert removed == "net-192-168-1-42"
        assert registry.load_printers()["default"] == "cups-hp-laserjet-1020"
        assert "net-192-168-1-42" not in registry.load_printers()["printers"]


class TestPreferences:
    def test_defaults(self, data_dir):
        prefs = registry.load_prefs()
        assert prefs["paper"] == "A4"
        assert prefs["margin"] == "normal"
        assert prefs["copies"] == 1
        assert prefs["confirm_before_print"] is True

    def test_set_bool_variants(self, data_dir):
        assert registry.set_pref("duplex", "true") is True
        assert registry.set_pref("duplex", "否") is False
        assert registry.load_prefs()["duplex"] is False

    def test_set_int(self, data_dir):
        assert registry.set_pref("copies", "3") == 3
        assert registry.load_prefs()["copies"] == 3

    def test_set_string(self, data_dir):
        assert registry.set_pref("margin", "narrow") == "narrow"

    def test_unknown_key(self, data_dir):
        with pytest.raises(UsageError):
            registry.set_pref("color", "red")

    def test_bad_bool(self, data_dir):
        with pytest.raises(UsageError):
            registry.set_pref("duplex", "maybe")


class TestStreamsAndUri:
    def test_record_stream_result_success_sets_preferred(self, printers):
        slot = "net-192-168-1-42"
        registry.record_stream_result(printers, slot, "zjs", ok=True)
        printer = registry.load_printers()["printers"][slot]
        assert printer["preferred_stream"] == "zjs"
        assert printer["streams"]["zjs"]["status"] == "verified"

    def test_record_stream_result_failure_keeps_preferred(self, printers):
        slot = "net-192-168-1-42"
        registry.record_stream_result(printers, slot, "pcl", ok=False,
                                      error="blank page")
        printer = registry.load_printers()["printers"][slot]
        assert printer["preferred_stream"] == "pdf"
        assert printer["streams"]["pcl"]["status"] == "failed"

    def test_parse_socket_uri(self):
        parsed = registry.parse_uri("socket://192.168.1.42:9100")
        assert parsed["transport"] == "socket"
        assert parsed["host"] == "192.168.1.42"
        assert parsed["port"] == 9100

    def test_parse_socket_uri_default_port(self):
        assert registry.parse_uri("socket://10.0.0.5")["port"] == 9100

    def test_parse_ipp_queue_uri(self):
        parsed = registry.parse_uri("ipp://10.0.0.5/printers/Office")
        assert parsed["transport"] == "cups-remote"
        assert parsed["queue"] == "Office"
        assert parsed["port"] == 631

    def test_parse_invalid_uri(self):
        with pytest.raises(UsageError):
            registry.parse_uri("not a uri")
