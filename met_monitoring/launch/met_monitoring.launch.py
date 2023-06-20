import os
from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch_ros.actions import Node

import launch.substitutions
from launch.substitutions import LaunchConfiguration

from ament_index_python import get_package_share_directory
import launch.substitutions
import launch_ros.actions

# assumes the param file has the given file_name and is under 
# "param" folder inside the given package_name
def get_param_file(package_name, file_name):
    """Helper function to get param file"""
    file_path = os.path.join(
        get_package_share_directory(package_name),
        'config',
        file_name)
    return launch.substitutions.LaunchConfiguration(
        'config', default=[file_path])



def generate_launch_description():


    met_monitoring_param_file = get_param_file('met_monitoring', 'met_monitoring.param.yaml')
    met_monitoring_param = DeclareLaunchArgument('met_monitoring_param', default_value=met_monitoring_param_file, description='parameter file for ARG configuration')

    ld = LaunchDescription()
    met_monitoring_node = Node(
        package='met_monitoring',
        executable='met_monitoring',
        name='met_monitoring',
        output={
            'stdout': 'screen',
            'stderr': 'screen',
        },
        parameters=[
            LaunchConfiguration('met_monitoring_param'),
        ],
        namespace='sensing',
    )

    ld.add_action(met_monitoring_param)
    ld.add_action(met_monitoring_node)
    return ld



