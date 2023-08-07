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
    """
    A ROS2 node that monitors precipitation levels from a weather station and starts/stops recording data when
    precipitation is detected. The node also controls the operating mode of an Ouster lidar sensor based on the
    recording state.

    Parameters:
        wait_time (float): The time to wait before stopping recording after precipitation stops (default: 300.0 seconds).
        monitoring_threshold (float): The precipitation level threshold for starting/stopping recording (default: 0.0).
        topic (str): The name of the ROS2 topic to subscribe to for precipitation data (default: '/sensing/aws/ws100_measurements').
        measurement (str): The name of the precipitation measurement to use (default: 'precipitation.intensity_minute').
        start_recording_service_name (str): The name of the ROS2 service to call to start recording (default: 'start_recording').
        stop_recording_service_name (str): The name of the ROS2 service to call to stop recording (default: 'stop_recording').

    Attributes:
        precipitation_detected (bool): Whether precipitation has been detected.
        timer (Optional[Timer]): A timer for stopping recording after a delay.
        is_monitoring (bool): Whether the node is currently monitoring precipitation.
        start_recording_client (Client): A client for the start_recording ROS2 service.
        stop_recording_client (Client): A client for the stop_recording ROS2 service.
        start_stop_service (Service): A service for starting/stopping the monitoring.

    """

    def __init__(self):
        super().__init__('met_monitoring_node')

        self.precipitation_detected = False
        self.timer = None
        self.is_monitoring = False

        # Get parameters
        self.lidar_hostname = self.declare_parameter('lidar_hostname', Parameter.Type.STRING).value
        self.wait_time = self.declare_parameter('wait_time', 300.0).value  # Default wait time of 300.0 seconds (5.0 minutes)
        self.monitoring_threshold = self.declare_parameter('monitoring_threshold', 0.0).value  # Default monitoring threshold of 0.0 (i.e. mm/min).
        self.topic = self.declare_parameter('topic', '/sensing/aws/ws100_measurements').value  # Default topic name
        self.measurement = self.declare_parameter('measurement', 'precipitation.intensity_minute').value  # Default measurement name
        
        self.start_rec_name = self.declare_parameter('start_recording_service_name', Parameter.Type.STRING).value  
        self.stop_rec_name = self.declare_parameter('stop_recording_service_name', Parameter.Type.STRING).value 


        # Create a client for the start_recording service
        self.start_recording_client = self.create_client(Trigger, self.start_rec_name)
        # Create a client for the stop_recording service
        self.stop_recording_client = self.create_client(Trigger, self.stop_rec_name)

        # Create a service for starting and stopping the monitoring
        self.start_stop_service = self.create_service(
            Trigger, '/weather_monitoring/start_stop', self.start_stop_callback
        )

    def start_stop_callback(self, request, response):
        """
        A callback function for the start/stop monitoring service. Starts or stops monitoring precipitation levels
        based on the current monitoring state.

        Parameters:
            request (Trigger.Request): The request object for the service call.
            response (Trigger.Response): The response object for the service call.

        Returns:
            Trigger.Response: The response object with the success status and message set.
        """
        
        if self.is_monitoring:
            self.get_logger().info('Stopping Monitoring...')
            # Stop monitoring
            self.subscription.destroy()
            
            self.is_monitoring = False
            response.success = True
            response.message = 'Monitoring stopped.'
        else:
            # Start monitoring
            # Create a subscriber to the weather station's precipitation topic
            self.get_logger().info(f'Starting Monitoring and subscribing to {self.topic}')
            self.subscription = self.create_subscription(
                PrecipitationMsg,
                self.topic,  # Replace with the actual topic name
                self.precipitation_callback,
                10  # Set an appropriate queue size
            )
            self.is_monitoring = True
            response.success = True
            response.message = 'Monitoring started.'

        return response


    def precipitation_callback(self, msg):
        """
        A callback function for the precipitation subscription. Starts or stops recording data based on the
        precipitation level.

        Parameters:
            msg (PrecipitationMsg): The precipitation message received from the subscription.

        Returns:
            None
        """
        # Check if the precipitation measurement is valid
        
        # print(dir(msg.precipitation.intensity_minute_valid))
        if not rgetattr(msg, f"{self.measurement}_valid"):
            self.get_logger().info(f'Did not get a valid measurement for {self.measurement}')
            return
        
        # Check if the precipitation level is above the threshold
        if rgetattr(msg, self.measurement) > self.monitoring_threshold:
            self.get_logger().debug(f'{rgetattr(msg, self.measurement)} > {self.monitoring_threshold}')
            # Start recording if precipitation is detected
            if not self.precipitation_detected:
                self.get_logger().info("Precipitation detected, starting recording.")
                self.start_recording()
                self.precipitation_detected = True
            # Reset the timer if precipitation is still detected
            else:
                self.reset_timer()        
        else:
            # Stop recording with a delay if precipitation has stopped
            if self.precipitation_detected:
                # Stop the recording with a delay if there is no precipitation detected
                self.get_logger().info(f"No more precipitation detected, stoping recording in {self.wait_time}.")
                self.start_timer()
                self.precipitation_detected = False


    def start_timer(self):
        #TODO Add some logging when timers start or get reset.
        if self.timer is None:
            self.timer = self.create_timer(timedelta(seconds=self.wait_time).total_seconds(), self.stop_recording)

    def cancel_timer(self):
        if self.timer is not None:
            self.timer.cancel()
            self.timer = None
            
    def reset_timer(self):
        if self.timer is not None:
            self.timer.reset()
            
    def set_ouster_operating_mode(self, mode: str, force_reinit=False):
               
        # create empty config
        config = client.SensorConfig()
        # set the values that you need: see sensor documentation for param meanings
        if mode == "normal":
            config.operating_mode = client.OperatingMode.OPERATING_NORMAL
        elif mode == "standby":
            config.operating_mode = client.OperatingMode.OPERATING_STANDBY
        else:
            raise ValueError(f"Mode '{mode}' not supported")
        
        client.set_config(self.lidar_hostname, config, persist=False, udp_dest_auto=False, force_reinit=force_reinit)
        self.get_logger().info(f'Changed lidar operating mode to: {mode}')
        

    def start_recording(self):
        
        self.set_ouster_operating_mode("normal")
        self.get_logger().info('Changed lidar operating mode to: NORMAL')
        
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
            self.set_ouster_operating_mode("standby")
            self.get_logger().info('Changed lidar operating mode to: STANDBY')
            self.cancel_timer()
        else:
            self.get_logger().error('Stop recording service call failed.')


def main(args=None):
    rclpy.init(args=args)
    node = WeatherMonitoringNode()
    rclpy.spin(node)
    rclpy.shutdown()


if __name__ == '__main__':
    main()
