require_relative '../app/vehicle_gateway'

def assert_equal(expected, actual)
  raise "expected #{expected.inspect}, got #{actual.inspect}" unless expected == actual
end

def assert_raises(error_class)
  yield
  raise "expected #{error_class} to be raised"
rescue error_class
  true
end

gateway = VehicleGateway.new(base_url: 'http://gateway:18080')
snapshot = {
  'sequence' => 10,
  'timestamp_ms' => 1_735_380_000_000,
  'vehicles' => [{
    'name' => '列車',
    'x' => 10,
    'y' => 20,
    'z' => 0,
    'waytype' => 2,
    'speed_kmh' => 40,
    'loading_percent' => 120,
    'owner_id' => 3,
    'owner_name' => '会社',
    'line_id' => 4,
    'line_name' => '本線'
  }]
}
assert_equal(snapshot, gateway.send(:validate_snapshot, snapshot))
assert_raises(VehicleGateway::Unavailable) do
  gateway.send(:validate_snapshot, snapshot.merge('vehicles' => [{ 'x' => 10 }]))
end
puts 'vehicle gateway tests passed'
