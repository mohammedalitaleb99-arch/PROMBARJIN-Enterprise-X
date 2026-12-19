from app.online import _allowed


def test_source_allowlist_requires_https_and_exact_domain_boundary():
    assert _allowed("https://www.sec.gov/Archives/edgar/data")
    assert _allowed("https://research.iea.org/report")
    assert not _allowed("http://www.sec.gov/")
    assert not _allowed("https://sec.gov.evil.example/")
    assert not _allowed("https://evilsec.gov/")
    assert not _allowed("https://www.sec.gov:8443/")
    assert not _allowed("https://user:password@www.sec.gov/")
    assert not _allowed("file:///etc/passwd")


def test_source_allowlist_rejects_malformed_ports():
    assert not _allowed("https://www.sec.gov:invalid/")
