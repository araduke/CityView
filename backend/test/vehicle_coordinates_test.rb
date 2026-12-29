require_relative '../app/vehicle_coordinates'

def assert_equal(expected, actual)
  raise "expected #{expected.inspect}, got #{actual.inspect}" unless expected == actual
end

coordinates = VehicleCoordinates.for_capture(
  paksize: 128,
  zoom_level: 'normal',
  map_size: { 'x' => 100, 'y' => 50 },
  capture: { 'margin_width' => 384, 'margin_height' => 192 },
  tile_size: 512
)
assert_equal(128, coordinates[:adjusted_paksize])
assert_equal(512, coordinates[:tile_size])
assert_equal(5, coordinates[:max_zoom])
assert_equal(3968, coordinates[:image_origin_x])
assert_equal(0, coordinates[:image_origin_y])

legacy_coordinates = VehicleCoordinates.for_map(
  {
    paksize: 128,
    zoom_level: 'normal',
    map_size_x: 100,
    map_size_y: 50,
    capture_margin_width: nil,
    capture_margin_height: nil
  },
  tile_size: 512
)
assert_equal(5, legacy_coordinates[:max_zoom])
assert_equal(3968, legacy_coordinates[:image_origin_x])
puts 'vehicle coordinate tests passed'
