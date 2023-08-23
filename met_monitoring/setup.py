from setuptools import setup
import os
from glob import glob

package_name = 'met_monitoring'

setup(
    name=package_name,
    version='0.0.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob('launch/*')),
        (os.path.join('share', package_name, 'config'), glob('config/*'))
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Christoph Gaisberger',
    maintainer_email='christoph.gaisberger@uni-graz.at',
    description='ROS2 package to monitor a topic of a weather station and start/stop recording when precipitation is detected.',
    license='Apache License 2.0',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'met_monitoring = met_monitoring.met_monitoring_node:main',
            'precipitation_publisher = met_monitoring.precipitation_publisher:main'
        ],
    },
)
