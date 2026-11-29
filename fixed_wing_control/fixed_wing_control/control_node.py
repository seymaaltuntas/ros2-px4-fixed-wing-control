import math
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy, DurabilityPolicy
from px4_msgs.msg import (
    OffboardControlMode,
    TrajectorySetpoint,
    VehicleCommand,
    VehicleLocalPosition,
)


class FixedWingControlNode(Node):
    def __init__(self):
        super().__init__('control_node')

        qos_profile = QoSProfile(
            reliability=ReliabilityPolicy.BEST_EFFORT,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
            history=HistoryPolicy.KEEP_LAST,
            depth=1
        )

        # Yayıncılar (Publishers)
        self.offboard_pub = self.create_publisher(
            OffboardControlMode, '/fmu/in/offboard_control_mode', qos_profile)
        self.setpoint_pub = self.create_publisher(
            TrajectorySetpoint, '/fmu/in/trajectory_setpoint', qos_profile)
        self.command_pub = self.create_publisher(
            VehicleCommand, '/fmu/in/vehicle_command_v1', qos_profile)

        # Konum Dinleyicisi (Kalkış irtifası ve rota takibi için)
        self.pos_sub = self.create_subscription(
            VehicleLocalPosition,
            '/fmu/out/vehicle_local_position_v1',
            self.pos_callback,
            qos_profile
        )

        self.current_pos = [0.0, 0.0, 0.0]
        self.pos_received = False

        # NED formatında sabit kanat rotası (200m x 200m kare, 40m irtifa)
        self.waypoints = [
            [200.0, 0.0, -40.0],
            [200.0, 200.0, -40.0],
            [0.0, 200.0, -40.0],
            [0.0, 0.0, -40.0],
        ]
        self.wp_index = 0
        self.acceptance_radius = 40.0  # Sabit kanat dönüş yarıçapı payı (metre)
        self.takeoff_alt_threshold = 25.0  # Offboard'a geçiş irtifası (metre)

        self.state = 'INIT'
        self.counter = 0

        # 10 Hz kontrol döngüsü
        self.timer = self.create_timer(0.1, self.timer_callback)
        self.get_logger().info('Sabit Kanat Kontrol Dugumu baslatildi.')

    def pos_callback(self, msg):
        self.current_pos = [msg.x, msg.y, msg.z]
        self.pos_received = True

    def get_timestamp_us(self):
        return int(self.get_clock().now().nanoseconds / 1000)

    def publish_offboard_heartbeat(self):
        msg = OffboardControlMode()
        msg.position = True
        msg.velocity = False
        msg.acceleration = False
        msg.attitude = False
        msg.body_rate = False
        msg.timestamp = self.get_timestamp_us()
        self.offboard_pub.publish(msg)

    def publish_trajectory_setpoint(self, x: float, y: float, z: float):
        msg = TrajectorySetpoint()
        msg.position = [x, y, z]
        msg.velocity = [float('nan'), float('nan'), float('nan')]
        msg.yaw = float('nan')  # Sabit kanat burnunu rotaya otomatik hizalar
        msg.timestamp = self.get_timestamp_us()
        self.setpoint_pub.publish(msg)

    def publish_vehicle_command(self, command, **params):
        msg = VehicleCommand()
        msg.command = command
        msg.param1 = params.get('param1', 0.0)
        msg.param2 = params.get('param2', 0.0)
        msg.param5 = params.get('param5', float('nan'))
        msg.param6 = params.get('param6', float('nan'))
        msg.param7 = params.get('param7', float('nan'))
        msg.target_system = 1
        msg.target_component = 1
        msg.source_system = 1
        msg.source_component = 1
        msg.from_external = True
        msg.timestamp = self.get_timestamp_us()
        self.command_pub.publish(msg)

    def arm(self):
        self.publish_vehicle_command(
            VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM, param1=1.0)
        self.get_logger().info('ARM komutu gonderildi.')

    def takeoff(self):
        # param1=15.0: minimum tırmanış açısı (derece)
        # param5,6,7=NaN: PX4 mevcut konumdan varsayılan kalkış irtifasını kullanır
        self.publish_vehicle_command(
            VehicleCommand.VEHICLE_CMD_NAV_TAKEOFF, param1=15.0)
        self.get_logger().info('Sabit kanat TAKEOFF komutu gonderildi.')

    def engage_offboard_mode(self):
        self.publish_vehicle_command(
            VehicleCommand.VEHICLE_CMD_DO_SET_MODE, param1=1.0, param2=6.0)
        self.get_logger().info('OFFBOARD moduna gecildi -> Rota takibi basliyor.')

    def distance_to_wp(self, wp):
        dx = wp[0] - self.current_pos[0]
        dy = wp[1] - self.current_pos[1]
        return math.hypot(dx, dy)

    def timer_callback(self):
        # Her döngüde kalp atışı ve aktif hedef noktayı yayınla
        target = self.waypoints[self.wp_index]
        self.publish_offboard_heartbeat()
        self.publish_trajectory_setpoint(target[0], target[1], target[2])

        if not self.pos_received:
            return

        current_alt = -self.current_pos[2]

        if self.state == 'INIT':
            self.counter += 1
            if self.counter >= 20:  # 2 saniye hazırlık
                self.takeoff()
                self.arm()
                self.state = 'CLIMBING'

        elif self.state == 'CLIMBING':
            if current_alt >= self.takeoff_alt_threshold:
                self.get_logger().info(
                    f'Guvenli irtifaya ulasildi ({current_alt:.1f}m). Offboard aktif ediliyor...'
                )
                self.engage_offboard_mode()
                self.state = 'MISSION'

        elif self.state == 'MISSION':
            dist = self.distance_to_wp(target)
            if dist < self.acceptance_radius:
                self.get_logger().info(
                    f'Hedef {self.wp_index + 1} tamamlandi! Sonraki hedefe geciliyor.'
                )
                self.wp_index = (self.wp_index + 1) % len(self.waypoints)


def main(args=None):
    rclpy.init(args=args)
    node = FixedWingControlNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()