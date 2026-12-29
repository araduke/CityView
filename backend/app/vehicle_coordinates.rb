module VehicleCoordinates
  ZOOM_FACTORS = {
    'one_eighth' => 0.125,
    'quarter' => 0.25,
    'half' => 0.5,
    'normal' => 1.0,
    'double' => 2.0
  }.freeze

  DEFAULT_DELTAS = {
    'one_eighth' => 960,
    'quarter' => 480,
    'half' => 240,
    'normal' => 120,
    'double' => 60
  }.freeze

  def self.for_capture(paksize:, zoom_level:, map_size:, capture:, tile_size:)
    adjusted_paksize = (paksize * ZOOM_FACTORS.fetch(zoom_level)).floor
    transform(
      adjusted_paksize: adjusted_paksize,
      map_size_x: map_size.fetch('x'),
      map_size_y: map_size.fetch('y'),
      margin_width: capture.fetch('margin_width'),
      margin_height: capture.fetch('margin_height'),
      tile_size: tile_size
    )
  end

  def self.for_map(map, tile_size:)
    if map[:capture_margin_width] && map[:capture_margin_height]
      return transform(
        adjusted_paksize: adjusted_paksize(map[:paksize], map[:zoom_level]),
        map_size_x: map[:map_size_x],
        map_size_y: map[:map_size_y],
        margin_width: map[:capture_margin_width],
        margin_height: map[:capture_margin_height],
        tile_size: map[:coordinate_tile_size] || tile_size,
        max_zoom: map[:coordinate_max_zoom]
      )
    end

    legacy_transform(map, tile_size)
  end

  def self.adjusted_paksize(paksize, zoom_level)
    (paksize * ZOOM_FACTORS.fetch(zoom_level)).floor
  end
  private_class_method :adjusted_paksize

  def self.legacy_transform(map, tile_size)
    paksize = map[:paksize]
    zoom_level = map[:zoom_level]
    adjusted = adjusted_paksize(paksize, zoom_level)
    delta = (DEFAULT_DELTAS.fetch(zoom_level) * 128.0 / paksize).round
    effective_width = delta * adjusted / 2
    effective_height = delta * adjusted / 4
    margin_width = [(effective_width * 5 / 100), adjusted * 2].max
    margin_height = [(effective_height * 5 / 100), adjusted].max

    transform(
      adjusted_paksize: adjusted,
      map_size_x: map[:map_size_x],
      map_size_y: map[:map_size_y],
      margin_width: margin_width,
      margin_height: margin_height,
      tile_size: tile_size
    )
  end
  private_class_method :legacy_transform

  def self.transform(adjusted_paksize:, map_size_x:, map_size_y:, margin_width:, margin_height:,
                     tile_size:, max_zoom: nil)
    raise ArgumentError, 'invalid vehicle coordinate parameters' unless
      adjusted_paksize.positive? && map_size_x.positive? && map_size_y.positive? &&
      margin_width >= 0 && margin_height >= 0 && tile_size.positive?

    full_width = (adjusted_paksize / 2) * (map_size_x + map_size_y) + margin_width * 4
    full_height = (adjusted_paksize / 4) * (map_size_x + map_size_y) + margin_height * 2
    tile_count_at_max_zoom = [full_width, full_height].max / tile_size
    max_zoom ||= Math.log2(tile_count_at_max_zoom).ceil if tile_count_at_max_zoom.positive?
    raise ArgumentError, 'invalid maximum zoom for vehicle coordinates' unless max_zoom&.nonnegative?

    {
      tile_size: tile_size,
      max_zoom: max_zoom,
      adjusted_paksize: adjusted_paksize,
      image_origin_x: adjusted_paksize * map_size_y / 2 + margin_width * 2,
      image_origin_y: 0
    }
  end
  private_class_method :transform
end
