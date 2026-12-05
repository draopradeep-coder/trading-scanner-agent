import json
import pytest

from nse_mcp_client import parse_tool_result, SERVERS


class Block:
    def __init__(self, text):
        self.text = text


class Result:
    def __init__(self, text, is_error=False):
        self.content = [Block(text)]
        self.is_error = is_error


def test_parse_json_result():
    data, raw = parse_tool_result(Result('{"advances": 120, "declines": 80}'), "get_market_breadth")
    assert data["advances"] == 120
    assert json.loads(raw)["declines"] == 80


def test_parse_bare_numeric_result():
    data, _ = parse_tool_result(Result("123.45"), "moving_average")
    assert data == 123.45


def test_parse_soft_error_even_when_protocol_says_success():
    with pytest.raises(RuntimeError, match="unknown symbol"):
        parse_tool_result(Result('{"error":"unknown symbol","hint":"check spelling"}'), "get_stock_history")


def test_parse_protocol_error():
    with pytest.raises(RuntimeError, match="MCP error"):
        parse_tool_result(Result("server unavailable", is_error=True), "get_stock_history")


def test_only_official_nse_endpoints_are_configured():
    assert SERVERS["bhavcopy"]["url"] == "https://mcp.nseindia.in/bhavcopy/cm/mcp"
    assert SERVERS["cmmkt"]["url"] == "https://mcp.nseindia.in/cmmkt/mcp"

def test_sdk_streamable_http_client_imports():
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    assert ClientSession is not None
    assert callable(streamable_http_client)
