# frozen_string_literal: true

require "minitest/autorun"
require "socket"
require_relative "../lib/mcp_client"

class McpClientTest < Minitest::Test
  def test_connects_to_ipv6_loopback
    assert_ping_on("::1")
  rescue Errno::EAFNOSUPPORT, Errno::EADDRNOTAVAIL
    skip "IPv6 loopback is unavailable"
  end

  def test_connects_to_ipv4_loopback
    assert_ping_on("127.0.0.1")
  end

  def test_reports_both_connection_failures
    server = TCPServer.new("127.0.0.1", 0)
    port = server.addr[1]
    server.close

    error = assert_raises(ServiceCapture::Errors::McpError) do
      ServiceCapture::McpClient.new(port: port, timeout: 2).ping!
    end
    assert_includes error.message, "127.0.0.1:"
    assert_includes error.message, "::1:"
  end

  private

  def assert_ping_on(host)
    server = TCPServer.new(host, 0)
    thread = Thread.new do
      socket = server.accept
      request = JSON.parse(socket.gets)
      socket.puts(JSON.generate(jsonrpc: "2.0", id: request.fetch("id"), result: {}))
      socket.close
    end
    client = ServiceCapture::McpClient.new(port: server.addr[1], timeout: 2)
    assert client.ping!
    thread.value
  ensure
    server&.close
    thread&.kill
    thread&.join
  end
end
