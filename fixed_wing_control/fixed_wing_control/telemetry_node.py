import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy, DurabilityPolicy
from px4_msgs.msg import VehicleLocalPosition, VehicleStatus


class TelemetryNode(Node):
    def __init__(self):
        super().__init__('telemetry_node')

        # PX4 ile uyumlu QoS ayarı (BEST_EFFORT şarttır)
        qos_profile = QoSProfile(
            reliability=ReliabilityPolicy.BEST_EFFORT,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
            history=HistoryPolicy.KEEP_LAST,
            depth=1
        )

        # Senin PX4 sürümündeki (v1.18) versiyonlu topic isimleri
        self.local_pos_sub = self.create_subscription(
            VehicleLocalPosition,
            '/fmu/out/vehicle_local_position_v1',
            self.local_pos_callback,
            qos_profile
        )

        self.status_sub = self.create_subscription(
            VehicleStatus,
            '/fmu/out/vehicle_status_v5',
            self.status_callback,
            qos_profile
        )

        self.pos = [0.0, 0.0, 0.0]
        self.vel = [0.0, 0.0, 0.0]
        self.arming_state = 0
        self.nav_state = 0

        # Ekrana her saniye düzenli özet basmak için 1 Hz timer
        self.timer = self.create_timer(1.0, self.print_telemetry)
        self.get_logger().info('Telemetri Dugumu baslatildi, PX4 verileri bekleniyor...')

    def local_pos_callback(self, msg):
        # PX4 NED koordinat sistemi kullanır: Z ekseni aşağıya doğrudur (irtifa = -z)
        self.pos = [msg.x, msg.y, msg.z]
        self.vel = [msg.vx, msg.vy, msg.vz]

    def status_callback(self, msg):
        self.arming_state = msg.arming_state
        self.nav_state = msg.nav_state

    def print_telemetry(self):
        arm_str = "ARMED" if self.arming_state == 2 else "DISARMED"
        alt = -self.pos[2]  # İrtifayı pozitif metre olarak göstermek için
        self.get_logger().info(
            f'Durum: {arm_str} | Mod(nav_state): {self.nav_state} | '
            f'Konum(N,E,Alt): ({self.pos[0]:.1f}, {self.pos[1]:.1f}, {alt:.1f}m) | '
            f'Hiz(vx,vy): ({self.vel[0]:.1f}, {self.vel[1]:.1f}) m/s'
        )


def main(args=None):
    rclpy.init(args=args)
    node = TelemetryNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()

