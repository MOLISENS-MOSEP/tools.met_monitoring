# Meteorological Monitoring

Precipitation-triggered data recording automation for the MOLISENS meteorological platform. Monitors weather station measurements and automatically starts/stops data recording and manages LiDAR power state based on precipitation events.

## Package

| Package | Description |
|---------|-------------|
| `met_monitoring` | Python ROS 2 node for weather-driven recording control |

## How It Works

1. Subscribes to a weather station topic (default: Lufft WS100 precipitation measurements)
2. When precipitation exceeds the configured threshold, starts data recording and sets the Ouster LiDAR to normal operating mode
3. After precipitation stops, waits a configurable period before stopping recording and setting the LiDAR to standby mode
4. Enforces a maximum recording duration to prevent runaway recordings

## Installation

```bash
colcon build --packages-select met_monitoring
```

## Usage

```bash
ros2 launch met_monitoring met_monitoring.launch.py
```

Typically launched as part of the met sensor kit via `ros2 launch met_sensor_kit_launch met.launch.xml`.

## Configuration

See `met_monitoring/config/met_monitoring.param.yaml`:

| Parameter | Default | Description |
|-----------|---------|-------------|
| `topic` | `/sensing/aws/ws100_measurements` | Weather station topic to monitor |
| `measurement` | `precipitation.intensity_minute` | Field to evaluate |
| `monitoring_threshold` | `0.1` | Precipitation threshold (mm/min) to trigger recording |
| `wait_time` | `300.0` | Seconds to wait after last precipitation before stopping |
| `max_length_recording` | `60` | Maximum recording duration (minutes) |
| `lidar_hostname` | `192.168.1.60` | Ouster LiDAR IP for power management |
| `start_recording_service_name` | `/data_recording/start_recording` | Service to call for starting recording |
| `stop_recording_service_name` | `/data_recording/stop_recording` | Service to call for stopping recording |

## Services

| Service | Type | Description |
|---------|------|-------------|
| `/weather_monitoring/start_stop` | `std_srvs/Trigger` | Enable or disable monitoring |

## Nodes

| Node | Description |
|------|-------------|
| `met_monitoring` | Main monitoring node |
| `precipitation_publisher` | Test node that publishes synthetic precipitation data for development |

## Dependencies

- `data_recording` — called via service to start/stop bag recording
- `lufft_wsx_interfaces` — message types for weather station data
- Ouster Python SDK — for LiDAR operating mode control

## License

Apache 2.0
