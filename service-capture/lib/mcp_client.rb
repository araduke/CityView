# frozen_string_literal: true

require "base64"
require "json"
require "socket"
require "timeout"

require_relative "errors"

module ServiceCapture
  class McpClient
    DEFAULT_HOSTS = ["127.0.0.1", "::1"].freeze

    def initialize(port:, host: nil, timeout: 30)
      @hosts = host ? [host] : DEFAULT_HOSTS
      @port = port.to_i
      @timeout = timeout.to_f
      @request_id = 0
    end

    def initialize_session!
      request!("initialize", {
        protocolVersion: "2024-11-05",
        capabilities: {},
        clientInfo: {
          name: "cityview-service-capture",
          version: "1.0"
        }
      })
      true
    rescue ServiceCapture::Errors::McpError => e
      raise ServiceCapture::Errors::McpError, "failed to initialize MCP session: #{e.message}"
    end

    def ping!
      request!("ping")
      true
    end

    def run_squirrel!(code)
      result = call_tool!("run_squirrel", code: code)
      text = result.fetch("content", []).find { |item| item["type"] == "text" }&.fetch("text", nil)
      raise ServiceCapture::Errors::McpError, "run_squirrel returned no text content" if text.nil?

      payload = JSON.parse(text)
      raise ServiceCapture::Errors::McpError, "run_squirrel failed: #{payload["error"]}" if payload.key?("error")

      payload["result"]
    rescue JSON::ParserError => e
      raise ServiceCapture::Errors::McpError, "invalid run_squirrel result: #{e.message}"
    end

    def capture_screen!
      result = call_tool!("capture_screen")
      image = result.fetch("content", []).find { |item| item["type"] == "image" }
      raise ServiceCapture::Errors::McpError, "capture_screen returned no image content" unless image

      data = Base64.strict_decode64(image.fetch("data"))
      raise ServiceCapture::Errors::McpError, "capture_screen returned an empty image" if data.empty?

      data
    rescue KeyError, ArgumentError => e
      raise ServiceCapture::Errors::McpError, "invalid capture_screen image: #{e.message}"
    end

    private

    def call_tool!(name, arguments = {})
      result = request!("tools/call", name: name, arguments: arguments)
      content = result["content"]
      return result if content.is_a?(Array)

      raise ServiceCapture::Errors::McpError, "tool #{name} returned no content"
    end

    def request!(method, params = {})
      id = next_request_id
      request = {
        jsonrpc: "2.0",
        id: id,
        method: method,
        params: params
      }

      response_line = Timeout.timeout(@timeout) do
        socket = connect!
        begin
          socket.write("#{JSON.generate(request)}\n")
          socket.flush
          line = socket.gets
          line
        ensure
          socket.close
        end
      end

      raise ServiceCapture::Errors::McpError, "MCP connection closed without a response" if response_line.nil? || response_line.strip.empty?

      response = JSON.parse(response_line)
      raise ServiceCapture::Errors::McpError, "MCP response id mismatch" unless response["id"] == id
      if response["error"]
        raise ServiceCapture::Errors::McpError,
          "MCP #{method} failed: #{response.dig("error", "message") || response["error"].inspect}"
      end

      result = response["result"]
      raise ServiceCapture::Errors::McpError, "MCP #{method} response has no result" if result.nil?

      result
    rescue Timeout::Error
      raise ServiceCapture::Errors::McpError, "MCP #{method} timed out after #{@timeout} seconds"
    rescue SystemCallError, SocketError, IOError => e
      raise ServiceCapture::Errors::McpError, "MCP #{method} connection failed: #{e.message}"
    rescue JSON::ParserError => e
      raise ServiceCapture::Errors::McpError, "invalid MCP #{method} response: #{e.message}"
    end

    def next_request_id
      @request_id += 1
    end

    def connect!
      errors = []
      @hosts.each do |host|
        begin
          return TCPSocket.new(host, @port)
        rescue SystemCallError, SocketError => e
          errors << "#{host}: #{e.message}"
        end
      end
      raise ServiceCapture::Errors::McpError, "MCP connection failed: #{errors.join("; ")}"
    end
  end
end
