# frozen_string_literal: true

require "minitest/autorun"
require_relative "../lib/game_process_manager"

class GameProcessManagerTest < Minitest::Test
  class FakeMcpClient
    attr_reader :paused

    def initialize(paused: false, pause_works: true)
      @paused = paused
      @pause_works = pause_works
    end

    def run_squirrel!(code)
      @paused = true if code.include?("debug.pause()") && !@paused && @pause_works
      @paused ? "paused" : "running"
    end
  end

  def setup
    @manager = ServiceCapture::GameProcessManager.new(
      display: ":99", ttl_seconds: 60, boot_timeout_seconds: 10,
      boot_poll_interval_seconds: 1, boot_check_x: 0, boot_check_y: 0,
      capture_backend: "mcp", mcp_port: 13354, mcp_timeout: 1
    )
  end

  def test_mcp_starts_unpaused_but_x11_starts_paused
    config = Struct.new(:executable_path, :pakset_name, :save_data_name,
                        :capture_width, :capture_height).new("sim", "pak", "save", 800, 600)
    calls = []
    spawn = ->(*args, **_options) { calls << args; 123 }

    Process.stub(:spawn, spawn) do
      Process.stub(:detach, nil) do
        @manager.send(:spawn_game, config, enable_mcp: true)
        @manager.send(:spawn_game, config, enable_mcp: false)
      end
    end

    refute_includes calls[0], "-pause"
    assert_includes calls[0], "-mcp-port"
    assert_includes calls[1], "-pause"
    refute_includes calls[1], "-mcp-port"
  end

  def test_mcp_runs_for_half_a_second_before_pausing
    client = FakeMcpClient.new
    @manager.instance_variable_set(:@mcp_client, client)
    waits = []

    @manager.stub(:sleep, ->(seconds) { waits << [seconds, client.paused] }) do
      @manager.send(:stabilize_mcp_display!)
    end

    assert_equal [[0.5, false]], waits
    assert client.paused
  end

  def test_mcp_rejects_an_already_paused_game
    @manager.instance_variable_set(:@mcp_client, FakeMcpClient.new(paused: true))

    assert_raises(ServiceCapture::Errors::McpError) do
      @manager.send(:stabilize_mcp_display!)
    end
  end

  def test_mcp_rejects_a_failed_pause
    @manager.instance_variable_set(:@mcp_client, FakeMcpClient.new(pause_works: false))

    @manager.stub(:sleep, nil) do
      assert_raises(ServiceCapture::Errors::McpError) do
        @manager.send(:stabilize_mcp_display!)
      end
    end
  end
end
