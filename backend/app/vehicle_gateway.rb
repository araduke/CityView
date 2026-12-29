require 'json'
require 'net/http'
require 'timeout'
require 'uri'
require 'httparty'

class VehicleGateway
  class Unavailable < StandardError; end

  def initialize(base_url:, timeout: 3)
    @base_uri = URI.parse("#{base_url.sub(%r{/+\z}, '')}/v1/vehicles")
    unless %w[http https].include?(@base_uri.scheme) && @base_uri.host && @base_uri.userinfo.nil?
      raise ArgumentError, 'SIMUTRANS_GATEWAY_URL must be an HTTP(S) URL without credentials'
    end
    @timeout = timeout
  rescue URI::InvalidURIError => e
    raise ArgumentError, "invalid SIMUTRANS_GATEWAY_URL: #{e.message}"
  end

  def fetch
    response = HTTParty.get(@base_uri.to_s, timeout: @timeout)
    raise Unavailable, "Gateway returned HTTP #{response.code}" unless response.success?

    validate_snapshot(JSON.parse(response.body))
  rescue Unavailable
    raise
  rescue HTTParty::Error, SocketError, SystemCallError, Timeout::Error, JSON::ParserError => e
    raise Unavailable, "Gateway request failed: #{e.message}"
  end

  private

  def validate_snapshot(snapshot)
    raise Unavailable, 'Gateway returned an invalid snapshot' unless
      snapshot.is_a?(Hash) &&
      snapshot['sequence'].is_a?(Integer) &&
      snapshot['timestamp_ms'].is_a?(Integer) &&
      snapshot['vehicles'].is_a?(Array)

    snapshot['vehicles'].each do |vehicle|
      unless vehicle.is_a?(Hash) &&
             %w[x y z waytype speed_kmh loading_percent owner_id].all? { |key| vehicle[key].is_a?(Integer) } &&
             %w[name owner_name].all? { |key| vehicle[key].is_a?(String) } &&
             (vehicle['line_name'].nil? || vehicle['line_name'].is_a?(String)) &&
             (vehicle['line_id'].nil? || vehicle['line_id'].is_a?(Integer))
        raise Unavailable, 'Gateway returned an invalid vehicle record'
      end
    end

    snapshot
  end
end
