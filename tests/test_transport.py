"""Unit tests for print transports. Dry-run only, plus one localhost socket."""

import shutil
import socket
import threading


def shutil_missing(name):
    return shutil.which(name) is None

import pytest

import transport
from errors import SendError


SOCKET_PRINTER = {"transport": "socket", "host": "127.0.0.1", "port": 9100,
                  "raw_format": "pdf", "pjl": False, "paper": "A4"}
CUPS_PRINTER = {"transport": "cups", "queue": "HP-LaserJet-1020",
                "capabilities": {"media": ["A4"], "duplex": False}}


class TestSocketDryRun:
    def test_pdf_passthrough(self, sample_pdf):
        result = transport.send_pdf(sample_pdf, SOCKET_PRINTER, dry_run=True)
        assert result["dry_run"] is True
        assert result["sent"] is False
        assert result["magic"] == "25504446"  # %PDF
        assert result["target"] == "127.0.0.1:9100"
        assert result["bytes"] == sample_pdf.stat().st_size

    def test_pjl_wrapper(self, sample_pdf):
        payload = transport._wrap_pjl(b"%PDF-1.4", "PDF", "A4")
        assert payload.startswith(b"\x1b%-12345X@PJL JOB")
        assert b"@PJL ENTER LANGUAGE=PDF" in payload
        assert payload.endswith(b"@PJL EOJ\r\n")

    def test_invalid_format_rejected(self, sample_pdf):
        printer = {**SOCKET_PRINTER, "raw_format": "mgc"}
        with pytest.raises(SendError):
            transport.send_pdf(sample_pdf, printer, dry_run=True)

    def test_missing_host_rejected(self, sample_pdf):
        with pytest.raises(SendError):
            transport.send_pdf(sample_pdf, {"transport": "socket"}, dry_run=True)


class TestLocalhostSocketSend:
    def test_copies_are_sent_sequentially(self, sample_pdf, monkeypatch):
        received = []
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]

        def serve():
            conn, _ = server.accept()
            with conn:
                conn.settimeout(5)
                data = b""
                while True:
                    chunk = conn.recv(65536)
                    if not chunk:
                        break
                    data += chunk
                received.append(data)

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        printer = {**SOCKET_PRINTER, "port": port}
        result = transport.send_pdf(sample_pdf, printer, copies=2)
        thread.join(timeout=10)
        server.close()
        assert result["sent"] is True
        assert result["copies"] == 2
        assert len(received) == 1
        assert received[0].startswith(b"%PDF")


class TestCupsDryRun:
    def test_command_construction(self, sample_pdf):
        result = transport.send_pdf(sample_pdf, CUPS_PRINTER, copies=3,
                                    dry_run=True)
        cmd = result["command"]
        assert cmd[0] == "lp"
        assert "-d" in cmd and "HP-LaserJet-1020" in cmd
        assert cmd[cmd.index("-n") + 1] == "3"
        assert "media=A4" in cmd

    def test_duplex_without_capability_warns(self, sample_pdf):
        result = transport.send_pdf(sample_pdf, CUPS_PRINTER, duplex=True,
                                    dry_run=True)
        assert any("双面" in warning for warning in result["warnings"])
        assert "sides=two-sided-long-edge" not in result["command"]

    def test_duplex_with_capability(self, sample_pdf):
        printer = {**CUPS_PRINTER, "capabilities": {"duplex": True}}
        result = transport.send_pdf(sample_pdf, printer, duplex=True,
                                    dry_run=True)
        assert "sides=two-sided-long-edge" in result["command"]

    def test_missing_queue_rejected(self, sample_pdf):
        with pytest.raises(SendError):
            transport.send_pdf(sample_pdf, {"transport": "cups"}, dry_run=True)


class TestDispatch:
    def test_missing_pdf(self, data_dir):
        with pytest.raises(SendError):
            transport.send_pdf("/nonexistent/out.pdf", SOCKET_PRINTER,
                               dry_run=True)

    def test_empty_pdf(self, tmp_path):
        empty = tmp_path / "empty.pdf"
        empty.write_bytes(b"")
        with pytest.raises(SendError):
            transport.send_pdf(empty, SOCKET_PRINTER, dry_run=True)

    def test_ipp_not_implemented(self, sample_pdf):
        with pytest.raises(SendError):
            transport.send_pdf(sample_pdf, {"transport": "ipp",
                                            "uri": "ipp://x/printers/y"})

    def test_unknown_transport(self, sample_pdf):
        with pytest.raises(SendError):
            transport.send_pdf(sample_pdf, {"transport": "carrier-pigeon"})


class TestRawConversion:
    @pytest.mark.skipif(shutil_missing("gs"), reason="ghostscript not installed")
    def test_pdf_to_pcl(self, sample_pdf):
        printer = {**SOCKET_PRINTER, "raw_format": "pcl"}
        result = transport.send_pdf(sample_pdf, printer, dry_run=True)
        assert result["format"] == "pcl"
        assert not result["magic"].startswith("25504446")
