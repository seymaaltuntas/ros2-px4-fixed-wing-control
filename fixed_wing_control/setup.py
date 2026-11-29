from setuptools import find_packages, setup

package_name = 'fixed_wing_control'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='seyma',
    maintainer_email='seymaa.altuntass@gmail.com',
    description='TODO: Package description',
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
         'telemetry_node = fixed_wing_control.telemetry_node:main',
         'control_node = fixed_wing_control.control_node:main',
        ]
,
    },
)
