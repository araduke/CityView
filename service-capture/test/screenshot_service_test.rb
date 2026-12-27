# frozen_string_literal: true

require "minitest/autorun"
require_relative "../lib/screenshot_service"

class ScreenshotServiceTest < Minitest::Test
  class FakeMcpClient
    attr_reader :code

    def run_squirrel!(code)
      @code = code
      "ok"
    end
  end

  class FakeX11Controller
    attr_reader :operations

    def initialize
      @operations = []
    end

    def zoom_in
      @operations << :in
    end

    def zoom_out
      @operations << :out
    end
  end

  class FakeGameManager
    attr_reader :mcp_client, :x11_controller, :current_zoom_level

    def initialize
      @mcp_client = FakeMcpClient.new
      @x11_controller = FakeX11Controller.new
      @current_zoom_level = "normal"
    end

    def set_zoom_level(level)
      @current_zoom_level = level
    end
  end

  def setup
    @manager = FakeGameManager.new
    @service = ServiceCapture::ScreenshotService.new(
      storage_client: nil, worker_pool: nil, capture_lock: nil,
      scrot_settle: 0, scrot_timeout: 0, crop_timeout: 0, upload_timeout: 0,
      game_manager: @manager
    )
  end

  def test_mcp_uses_simutrans_zoom_factors
    {
      "one_eighth" => 9,
      "quarter" => 8,
      "half" => 6,
      "normal" => 3,
      "double" => 0,
    }.each do |level, factor|
      config = Struct.new(:zoom_level, :x, :y).new(level, 100, 200)

      @service.send(:perform_mcp_game_operations, config)

      assert_includes @manager.mcp_client.code, "gui.set_zoom(#{factor});"
      assert_includes @manager.mcp_client.code, "gui.jump(coord(100, 200))"
      assert_equal level, @manager.current_zoom_level
    end
  end

  def test_x11_keeps_relative_zoom_steps
    @service.send(:zoom!, "one_eighth", 0)
    assert_equal [:out] * 6, @manager.x11_controller.operations

    @service.send(:zoom!, "double", 0)
    assert_equal [:out] * 6 + [:in] * 9, @manager.x11_controller.operations
    assert_equal "double", @manager.current_zoom_level
  end
end
