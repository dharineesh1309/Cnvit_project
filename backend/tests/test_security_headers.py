def test_security_headers_on_get(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.headers["strict-transport-security"] == "max-age=31536000; includeSubDomains"
    assert response.headers["x-frame-options"] == "SAMEORIGIN"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert response.headers["permissions-policy"] == "geolocation=(), microphone=(), camera=()"
    policy = response.headers["content-security-policy-report-only"]
    directives = {parts[0]: set(parts[1:]) for directive in policy.split(";") if (parts := directive.split())}
    assert directives["script-src"] == {"'self'"}
    assert directives["style-src"] == {"'self'", "https://api.fontshare.com", "https://fonts.googleapis.com"}
    assert directives["font-src"] == {"'self'", "https://cdn.fontshare.com", "https://fonts.gstatic.com"}
    assert directives["img-src"] == {"'self'", "data:"}
    assert "content-security-policy" not in response.headers


def test_security_headers_on_errors(client):
    for response in (client.get("/api/does-not-exist"), client.post("/api/sandbox", content=b"x" * 20001)):
        assert response.status_code in (404, 413)
        assert response.headers["x-content-type-options"] == "nosniff"
        assert "content-security-policy-report-only" in response.headers