#!/usr/bin/env python3
import rclpy
from rclpy.node import Node

from lufft_wsx_interfaces.msg import LufftWSXXX as PrecipitationMsg  # Replace with the actual message type of your weather station


class PrecipitationPublisherNode(Node):
    def __init__(self):
        super().__init__("precipitation_publisher")
        self.declare_parameter("intensitiy_to_publish", 0.0)
        self.declare_parameter("publish_frequency", 1.0)

        self.intensity_ = self.get_parameter("intensitiy_to_publish").value
        self.publish_frequency_ = self.get_parameter("publish_frequency").value

        self.precipitation_publisher_ = self.create_publisher(
            PrecipitationMsg, "/sensing/aws/ws100_measurements", 10  # number is the topic
        )  # 10 is que size, like a buffer. If massages are late up to 10 msg will be kept.
        self.timer_ = self.create_timer(
            1.0 / self.publish_frequency_, self.publish_number
        )
        self.get_logger().info("Number publisher has been started")

    def publish_number(self):
        msg = PrecipitationMsg()
        msg.precipitation.intensity_minute = self.intensity_
        msg.precipitation.intensity_minute_valid = True
        self.precipitation_publisher_.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = PrecipitationPublisherNode()
    rclpy.spin(node)
    rclpy.shutdown()


if __name__ == "__main__":
    main()
