import functools
from datetime import timedelta
from ouster import client

import rclpy
from rclpy.node import Node
from rclpy.parameter import Parameter
from std_srvs.srv import Trigger  # Replace with the appropriate service message type
from lufft_wsx_interfaces.msg import LufftWSXXX as PrecipitationMsg  # Replace with the actual message type of your weather station



def rgetattr(obj, attr, *args):
    def _getattr(obj, attr):
        return getattr(obj, attr, *args)

    return functools.reduce(_getattr, [obj] + attr.split("."))


class WeatherMonitoringNode(Node):

    def __init__(self):
        super().__init__('met_monitoring_node')

        self.precipitation_detected = False
        self.timer = None
        self.is_monitoring = False

        # Get parameters
        self.wait_time = self.declare_parameter('wait_time', 300.0).value  # Default wait time of 300.0 seconds (5.0 minutes)
        self.monitoring_threshold = self.declare_parameter('monitoring_threshold', 0.0).value  # Default monitoring threshold of 0.0 (i.e. mm/min).
        self.topic = self.declare_parameter('topic', '/sensing/aws/ws100_measurements').value  # Default topic name
        self.measurement = self.declare_parameter('measurement', 'precipitation.intensity_minute').value  # Default measurement name
        
        self.start_rec_name = self.declare_parameter('start_recording_service_name').value  # Default measurement name
        self.stop_rec_name = self.declare_parameter('stop_recording_service_name').value  # Default measurement name


        # Create a subscriber to the weather station's precipitation topic
        self.subscription = self.create_subscription(
            PrecipitationMsg,
            self.topic,  # Replace with the actual topic name
            self.precipitation_callback,
            10  # Set an appropriate queue size
        )

        # Create a client for the start_recording service
        self.start_recording_client = self.create_client(Trigger, self.start_rec_name)
        # Create a client for the stop_recording service
        self.stop_recording_client = self.create_client(Trigger, self.stop_rec_name)

        # Create a service for starting and stopping the monitoring
        self.start_stop_service = self.create_service(
            Trigger, '/weather_monitoring/start_stop', self.start_stop_callback
        )

    def start_stop_callback(self, request, response):
        if self.is_monitoring:
            # Stop the monitoring
            self.stop_monitoring()
            response.success = True
            response.message = 'Monitoring stopped.'
        else:
            # Start the monitoring
            self.start_monitoring()
            response.success = True
            response.message = 'Monitoring started.'

        return response

    def start_monitoring(self):
        if self.is_monitoring:
            return

        self.is_monitoring = True

        self.get_logger().info('Starting monitoring...')
        self.set_ouster_operating_mode(mode="normal")
        self.rec = self.create_timer(10.0, self.start_recording, oneshot=True) # oneshot does not exist
        

    def stop_monitoring(self):
        if not self.is_monitoring:
            return

        self.is_monitoring = False

        self.get_logger().info('Stopping monitoring...')
        self.stop_recording()

    def precipitation_callback(self, msg):
        # print(dir(msg.precipitation.intensity_minute_valid))
        if not rgetattr(msg, f"{self.measurement}_valid"):
            return
        if rgetattr(msg, self.measurement) > self.monitoring_threshold:
            if not self.precipitation_detected:
                # Start the timer if precipitation is detected for the first time
                self.start_timer()
                self.precipitation_detected = True
            else:
                self.reset_timer()
                
        # else:
        #     if self.precipitation_detected:
        #         # Stop the timer if there is no precipitation detected
        #         self.stop_timer()
        #         self.precipitation_detected = False

    def start_timer(self):
        #TODO Add some logging when timers start or get reset.
        if self.timer is None:
            self.timer = self.create_timer(timedelta(seconds=self.wait_time).total_seconds(), self.stop_recording)

    def stop_timer(self):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None
            
    def reset_timer(self):
        if self.timer is not None:
            self.timer.reset()
            
    def set_ouster_operating_mode(self, mode: str, force_reinit=False):
        #ToDo: When stop recording is called also call set config with some time delay and the changed entry for "operating_mode".
       
        # create empty config
        config = client.SensorConfig()
        # set the values that you need: see sensor documentation for param meanings
        if mode == "normal":
            config.operating_mode = client.OperatingMode.OPERATING_NORMAL
        elif mode == "standby":
            config.operating_mode = client.OperatingMode.OPERATING_STANDBY
        else:
            raise ValueError(f"Mode '{mode}' not supported")
        
        client.set_config(self.hostname, config, persist=False, udp_dest_auto=False, force_reinit=force_reinit)
        self.get_logger().info(f'Changed lidar operating mode to: {mode}')
        

    def start_recording(self):
        if not self.start_recording_client.wait_for_service(timeout_sec=2.0):
            self.get_logger().error('Start recording service not available.')
            return

        request = Trigger.Request()
        future = self.start_recording_client.call_async(request)
        rclpy.spin_until_future_complete(self, future)

        if future.result() is not None:
            self.get_logger().info('Recording started.')
        else:
            self.get_logger().error('Start recording service call failed.')

    def stop_recording(self):
        if not self.stop_recording_client.wait_for_service(timeout_sec=2.0):
            self.get_logger().error('Stop recording service not available.')
            return

        request = Trigger.Request()
        future = self.stop_recording_client.call_async(request)
        rclpy.spin_until_future_complete(self, future)

        if future.result() is not None:
            self.get_logger().info('Recording stopped.')
            self.precipitation_detected = False
        else:
            self.get_logger().error('Stop recording service call failed.')


def main(args=None):
    rclpy.init(args=args)
    node = WeatherMonitoringNode()
    rclpy.spin(node)
    rclpy.shutdown()


if __name__ == '__main__':
    main()
