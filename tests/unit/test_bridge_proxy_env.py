from bridge_manager import bridge_proxy_env


def test_empty_means_no_proxy():
    assert bridge_proxy_env("") == {}
    assert bridge_proxy_env("   ") == {}


def test_proxy_set_with_localhost_bypass():
    env = bridge_proxy_env(" http://127.0.0.1:10809 ")
    assert env["HTTPS_PROXY"] == env["https_proxy"] == "http://127.0.0.1:10809"
    assert "127.0.0.1" in env["NO_PROXY"] and "localhost" in env["no_proxy"]
