import functools
from datetime import timedelta
from ouster import client

import rclpy
from rclpy.executors import MultiThreadedExecutor
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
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
        wait_time (int): The time to wait before stopping recording after precipitation stops (default: 300 seconds).
        monitoring_threshold (float): The precipitation level threshold for starting/stopping recording (default: 0.0).
        topic (str): The name of the ROS2 topic to subscribe to for precipitation data (default: '/sensing/aws/ws100_measurements').
        measurement (str): The name of the precipitation measurement to use (default: 'precipitation.intensity_minute').
        max_length_recording (int): The maximum length of a single recording in minutes (default: 60 minutes).
        start_recording_service_name (str): The name of the ROS2 service to call to start recording (default: 'start_recording').
        stop_recording_service_name (str): The name of the ROS2 service to call to stop recording (default: 'stop_recording').

    Attributes:
        timer_stop_recording (Optional[Timer]): A timer for stopping recording after a delay.
        limit_size_timer (Optional[Timer]): A timer for stopping recording after a set time limit.
        is_monitoring (bool): Whether the node is currently monitoring precipitation.
        recording (bool): Whether the node is currently recording data.
        start_recording_client (Client): A client for the start_recording ROS2 service.
        stop_recording_client (Client): A client for the stop_recording ROS2 service.
        start_stop_service (Service): A service for starting/stopping the monitoring.
        subscription (Subscription): A subscription to the precipitation topic.

    """

    def __init__(self):
        super().__init__('met_monitoring_node')

        self.recording = False
        self.timer_stop_recording = None
        self.limit_size_timer = None
        self.is_monitoring = False
        self.wait_cycles = 0

        # Get parameters
        self.lidar_hostname = self.declare_parameter('lidar_hostname', Parameter.Type.STRING).value
        self.wait_time = self.declare_parameter('wait_time', 300).value  # Default wait time of 300.0 seconds (5.0 minutes)
        self.monitoring_threshold = self.declare_parameter('monitoring_threshold', 0.1).value  # Default monitoring threshold of 0.0 (i.e. mm/min).
        self.topic = self.declare_parameter('topic', '/sensing/aws/ws100_measurements').value  # Default topic name
        self.measurement = self.declare_parameter('measurement', 'precipitation.intensity_hour').value  # Default measurement name
        self.max_length_recording = self.declare_parameter('max_length_recording', 60).value  # Default measurement name
        
        self.start_rec_name = self.declare_parameter('start_recording_service_name', Parameter.Type.STRING).value  
        self.stop_rec_name = self.declare_parameter('stop_recording_service_name', Parameter.Type.STRING).value 


        rec_client_cb_group = MutuallyExclusiveCallbackGroup()
        service_cb_group = MutuallyExclusiveCallbackGroup()
        self.prec_sub_cb_group = MutuallyExclusiveCallbackGroup()
        self.stop_timer_cb_group = MutuallyExclusiveCallbackGroup()
        

        # Create a client for the start_recording service
        self.start_recording_client = self.create_client(Trigger, self.start_rec_name, callback_group=rec_client_cb_group)
        # Create a client for the stop_recording service
        self.stop_recording_client = self.create_client(Trigger, self.stop_rec_name, callback_group=rec_client_cb_group)

        # Create a service for starting and stopping the monitoring
        self.start_stop_service = self.create_service(
            Trigger, '/weather_monitoring/start_stop', self.start_stop_callback, callback_group=service_cb_group
        )

    def start_stop_callback(self, request, response):
        """
        A callback function for the start/stop monitoring service. Starts or stops monitoring precipitation levels
        based on the current monitoring state.
        """
        
        if not self.is_monitoring:
            # Start monitoring
            # Create a subscriber to the weather station's precipitation topic
            self.get_logger().info(f'Starting Monitoring and subscribing to {self.topic}')
            self.subscription = self.create_subscription(
                PrecipitationMsg,
                self.topic,  # Replace with the actual topic name
                self.precipitation_callback,
                10,  # Set an appropriate queue size
                callback_group=self.prec_sub_cb_group
            )
            self.is_monitoring = True
            response.success = True
            response.message = 'Monitoring started.'
        else:
            self.get_logger().info('Stopping Monitoring...')
            # Stop monitoring
            # self.subscription.destroy()
            self.destroy_subscription(self.subscription)
            
            self.is_monitoring = False
            response.success = True
            response.message = 'Monitoring stopped.'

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
        
        if self.wait_cycles > 0:
            self.wait_cycles -= 1
            return
        
        # Check if the precipitation level is above the threshold
        if rgetattr(msg, self.measurement) > self.monitoring_threshold:
            self.get_logger().debug(f'{rgetattr(msg, self.measurement)} > {self.monitoring_threshold}')
    
            # Start recording if precipitation is detected
            if not self.recording:
                self.get_logger().info("Precipitation detected, starting recording.")
                self.start_recording()
            
            # Start a timer that stops the recording after a delay if it is not reset.
            self._startreset_delay_timer()
            



    def _startreset_delay_timer(self):
        if self.timer_stop_recording is None:
            self.timer_stop_recording = self.create_timer(
                timedelta(seconds=self.wait_time).total_seconds(),
                self.stop_recording,
                callback_group=self.stop_timer_cb_group
            )
        else:
            self.timer_stop_recording.reset()
                        

    def _cancel_delay_timer(self):
        if self.timer_stop_recording is not None:
            self.timer_stop_recording.cancel()
            self.timer_stop_recording = None
            
            
    def set_ouster_operating_mode(self, mode: str, force_reinit=False):
        """
        Sets the operating mode of the Ouster lidar.

        Args:
            mode (str): The desired operating mode. Must be one of "normal" or "standby".
            force_reinit (bool): Whether to force a reinitialization of the lidar. Defaults to False.

        Returns:
            None
        Raises:
            ValueError: If the specified mode is not supported.
        """
               
        # create empty config
        config = client.SensorConfig()
        # set the values that you need: see sensor documentation for param meanings
        if mode == "normal":
            config.operating_mode = client.OperatingMode.OPERATING_NORMAL
        elif mode == "standby":
            config.operating_mode = client.OperatingMode.OPERATING_STANDBY
        else:
            raise ValueError(f"Mode '{mode}' not supported")
        
        try:
            client.set_config(self.lidar_hostname, config, persist=False, udp_dest_auto=False, force_reinit=force_reinit)
        except RuntimeError as ex:
            self.get_logger().error(f'Failed to set lidar operating mode to: {mode.upper()}')
            self.get_logger().error(str(ex))
            return
        self.get_logger().info(f'Changed lidar operating mode to: {mode.upper()}')
        

    def start_recording(self):
        """
        Starts the recording process.

        Sets the Ouster lidar to normal operating mode and calls the start recording service to begin recording data 
        from the weather station. If the start recording service call is successful, a timer is started to stop 
        recording after some time given in max_length_recording in minutes.

        Returns:
            None
        """
        
        self.set_ouster_operating_mode("normal")
        
        if not self.start_recording_client.wait_for_service(timeout_sec=2.0):
            self.get_logger().error('Start recording service not available.')
            return

        request = Trigger.Request()
        response = self.start_recording_client.call(request)
        
        self.get_logger().debug(str(response.message))
        
        if response.success is True:
            self.get_logger().info('Recording started.')
            self.recording = True
            # Start a timer to stop recording after 60 minutes that is not reset and called in any case.
            self.limit_size_timer = self.create_timer(
                timedelta(minutes=self.max_length_recording).total_seconds(),
                self._stop_recording_overtime,
                callback_group=self.stop_timer_cb_group
            )
        else:
            self.get_logger().error('Start recording service call failed.')


    def _stop_recording_overtime(self):
        self.get_logger().info('Recording stopped after 60 minutes.')
        self.stop_recording()


    def stop_recording(self):
        """
        Stops recording data from the lidar and the weather station.

        Calls the stop_recording service to stop recording data from the weather station. If the stop recording service 
        call is successful, the Ouster lidar is set to standby operating mode, the recording timer is cancelled, and the
        `recording` flag is set to False. A delay timer is started to wait for 30 cycles/seconds before starting the 
        next recording.

        Returns:
            None
        """
        if not self.stop_recording_client.wait_for_service(timeout_sec=2.0):
            self.get_logger().error('Stop recording service not available.')
            return

        request = Trigger.Request()
        response = self.stop_recording_client.call(request)

        if response.success is True:
            self.get_logger().info('Recording stopped.')
            
            self.set_ouster_operating_mode("standby")
            self._cancel_delay_timer()
            self.limit_size_timer.cancel()
            self.limit_size_timer = None
            self.recording = False
            
            # Wait for 30 cycles/seconds to make sure the recording is stopped before starting the next one.
            self.get_logger().info('Sleeping for 30 seconds...')
            self.wait_cycles = 30
            
        else:
            self.get_logger().error('Stop recording service call failed.')


def main(args=None):
    rclpy.init(args=args)
    node = WeatherMonitoringNode()
    executor = MultiThreadedExecutor()
    executor.add_node(node)  
    
    try:
        node.get_logger().info('Beginning client, shut down with CTRL-C')
        executor.spin()
    except KeyboardInterrupt:
        node.get_logger().info('Keyboard interrupt, shutting down.\n')
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
