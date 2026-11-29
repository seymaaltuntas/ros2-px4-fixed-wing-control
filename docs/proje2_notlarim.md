# 1. Micro XRCE-DDS Agent Kurulumu:
 AMAÇ: PX4 otopilotu kendi içinde uORB adlı bir mesajlaşma sistemi kullanır; ROS 2 ise DDS protokolü ile konuşur. Bu ikisi birbirinin dilini doğrudan anlamaz.


 ## 1. ~/Micro-XRCE-DDS-Agent 'i indirme:
 git clone https://github.com/eProsima/Micro-XRCE-DDS-Agent.git

 ## 2. Agent derleme ve sisteme kurma:
 cd ~/Micro-XRCE-DDS-Agent
 mkdir build && cd build
 cmake ..
 make -j$(nproc)
 sudo make install
 sudo ldconfig /usr/local/lib/

 ## 3. köprüyü(Agent) ve sabit kanatlı simülasyonu başlatma(test):
 2 ayrı terminal kullanırız. Her çalıştırmada kullanacağız bu komutları.

 1.terminal: MicroXRCEAgent udp4 -p 8888
 2.terminale yazılacaklar: cd ~/PX4-Autopilot
 make px4_sitl gz_rc_cessna

  -> Neden udp4 -p 8888? PX4 SITL simülasyonu varsayılan olarak yerel ağda UDP protokolü üzerinden 8888 portuna yayın yapar. Agent'ı aynı portu dinleyecek şekilde açıyoruz.

  -> Neden gz_rc_cessna? Gazebo'da sabit kanatlı (fixed-wing) uçuş için en hafif, kararlı ve standart test modelidir. İleride istersek gz_advanced_plane ile de değiştirebiliriz.

 ### Mimari Akış:
 Akış: PX4 (uORB) -> Dahili uxrce_dds_client -> UDP 8888 -> MicroXRCEAgent -> ROS 2 (DDS).




# 2. ROS 2 Workspace ve px4_msgs Derlemesi:
 Neden yapıyoruz? Agent'ı kurduk ama ROS 2, PX4'ün kullandığı özel mesaj tiplerini (VehicleLocalPosition, VehicleStatus vb.) varsayılan olarak tanımaz. px4_msgs, ROS 2'ye PX4'ün mesaj yapısını öğreten sözlüktür.

 -> yeni bir 3. terminal açarız.

 ## 1. workspace oluşturup px4_msgs paketini kurma:
 mkdir -p ~/ros2_ws/src
 cd ~/ros2_ws/src
 git clone https://github.com/PX4/px4_msgs.git

 doğrulama: ls ~/ros2_ws/src/px4_msgs yazdığımızda 3. terminalimizde CMakeLists.txt, package.xml ve msg klasörlerini görmeliyiz.

 ## 2. colcon ile derleme ve sisteme tanıtma:
 İndirdiğimiz mesaj tanımlarını ROS 2'nin kullanabileceği kütüphanelere dönüştürmek için çalışma alanının ana dizinine (~/ros2_ws) dönüp derleme yapacağız:
 cd ~/ros2_ws
 colcon build

 derleme bittikten sonra bu çalışma alanını terminale kalıcı olarak tanıtma: 
 echo "source ~/ros2_ws/install/setup.bash" >> ~/.bashrc
 source ~/.bashrc

 ## 3. Telemetri verilerinin Aktığını Doğrulama:
 Şimdi PX4'ten gelen verilerin ROS 2 tarafında göründüğünü kontrol etme:
 ros2 topic list

 konum verisini canlı olarak ekrana yazdırma:
 ros2 topic echo /fmu/out/vehicle_local_position_v1  (sonra ctrl c ile kapat.)





# 3. Modüler ROS 2 Python Paketini Geliştirme:
Neden İki Ayrı Düğüm Yapıyoruz? (Mimari Mantık)

Tek bir devasa Python dosyası yerine sorumlulukları ikiye bölmek (Single Responsibility) endüstri standardıdır:

    Telemetri Düğümü (Gözlemci): Sadece PX4'ten gelen verileri dinler, yorumlar ve ekrana/loga basar. Kontrol kodu çökse bile uçağın nerede olduğunu görmeye devam edebiliriz.

    Kontrol Düğümü (Karar Verici): Sadece durum makinesini (State Machine) yönetir ve PX4'e komut yollar.

    Kritik Detay (QoS): PX4 verileri BEST_EFFORT (en hızlı teslimat, kayıp paket beklenmez) politikasıyla yayınlar. ROS 2'de varsayılan ayar RELIABLE olduğu için, dinleyici (Subscriber) tarafında özel bir QoS Profili tanımlamazsak hiçbir veri alamayız. Kodumuzda bunu baştan doğru kuracağız.

 1.ADIM: 3. terminalde çalışma alanının src klasörüne girip fixed_wing_control adında paketi oluştururuz:
 --dependencies rclpy px4_msgs

  -> Ne yaptık? --build-type ament_python ile Python şablonunu, --dependencies rclpy px4_msgs ile de ROS 2 Python kütüphanesine ve PX4 mesajlarına bağımlı olduğunu baştan tanımladık.

 2. ADIM: Telemetri Düğümünü Yaz (telemetry_node.py):
 nano ~/ros2_ws/src/fixed_wing_control/fixed_wing_control/telemetry_node.py

 ### içine yazılacak kod:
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

### kod bitti.


 3.ADIM: 3. Adım: Kontrol Düğümünü Yazma (control_node.py):
 Şimdi kalp atışı (heartbeat), durum makinesi (State Machine), Arm/Offboard geçişi ve hedef nokta (TrajectorySetpoint) gönderen kontrol düğümünü oluşturalım:

 nano ~/ros2_ws/src/fixed_wing_control/fixed_wing_control/control_node.py

### içine yazılacak:
 import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy, DurabilityPolicy
from px4_msgs.msg import OffboardControlMode, TrajectorySetpoint, VehicleCommand


class ControlNode(Node):
    def __init__(self):
        super().__init__('control_node')

        qos_profile = QoSProfile(
            reliability=ReliabilityPolicy.BEST_EFFORT,
            durability=DurabilityPolicy.TRANSIENT_LOCAL,
            history=HistoryPolicy.KEEP_LAST,
            depth=1
        )

        # Yayıncılar (Publishers)
        self.offboard_control_mode_pub = self.create_publisher(
            OffboardControlMode, '/fmu/in/offboard_control_mode', qos_profile)
        self.trajectory_setpoint_pub = self.create_publisher(
            TrajectorySetpoint, '/fmu/in/trajectory_setpoint', qos_profile)
        self.vehicle_command_pub = self.create_publisher(
            VehicleCommand, '/fmu/in/vehicle_command', qos_profile)

        # Durum Makinesi (State Machine) değişkenleri
        self.state = 'INIT'
        self.setpoint_counter = 0

        # 10 Hz (0.1 saniyede bir) döngü -> PX4'ün en az 2 Hz şartını rahatlıkla karşılar
        self.timer = self.create_timer(0.1, self.timer_callback)
        self.get_logger().info('Kontrol Dugumu baslatildi (10 Hz).')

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
        self.offboard_control_mode_pub.publish(msg)

    def publish_trajectory_setpoint(self, x: float, y: float, z: float):
        msg = TrajectorySetpoint()
        # NED koordinatları: x=Kuzey, y=Doğu, z=Aşağı (örn: -50.0 = 50 metre irtifa)
        msg.position = [x, y, z]
        msg.yaw = 0.0
        msg.timestamp = self.get_timestamp_us()
        self.trajectory_setpoint_pub.publish(msg)

    def publish_vehicle_command(self, command, **params):
        msg = VehicleCommand()
        msg.command = command
        msg.param1 = params.get("param1", 0.0)
        msg.param2 = params.get("param2", 0.0)
        msg.target_system = 1
        msg.target_component = 1
        msg.source_system = 1
        msg.source_component = 1
        msg.from_external = True
        msg.timestamp = self.get_timestamp_us()
        self.vehicle_command_pub.publish(msg)

    def arm(self):
        self.publish_vehicle_command(
            VehicleCommand.VEHICLE_CMD_COMPONENT_ARM_DISARM, param1=1.0)
        self.get_logger().info('ARM komutu gonderildi.')

    def engage_offboard_mode(self):
        self.publish_vehicle_command(
            VehicleCommand.VEHICLE_CMD_DO_SET_MODE, param1=1.0, param2=6.0)
        self.get_logger().info('OFFBOARD moduna gecis komutu gonderildi.')

    def timer_callback(self):
        # 1. Her döngüde kalp atışı ve hedef nokta yayını (Zorunlu)
        self.publish_offboard_heartbeat()
        self.publish_trajectory_setpoint(100.0, 0.0, -50.0)

        # 2. Basit Durum Makinesi
        if self.state == 'INIT':
            # Offboard'a geçmeden önce PX4'ün 10-20 adet kalp atışı alması gerekir
            self.setpoint_counter += 1
            if self.setpoint_counter >= 20:  # 2 saniye boyunca kalp atışı gönderdik
                self.state = 'OFFBOARD_AND_ARM'

        elif self.state == 'OFFBOARD_AND_ARM':
            self.engage_offboard_mode()
            self.arm()
            self.state = 'MISSION'
            self.get_logger().info('Durum: MISSION - Hedef nokta (100, 0, 50m irtifa) yayinlaniyor.')

        elif self.state == 'MISSION':
            # Hedef nokta yukarıda her 0.1 saniyede bir yayınlanmaya devam ediyor
            pass


def main(args=None):
    rclpy.init(args=args)
    node = ControlNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()

### kod bitti.

4.ADIM: 4. Adım: setup.py Dosyasına Düğümleri Kaydetme:
 ROS 2'nin bu iki Python dosyasını ros2 run ile çalıştırabilmesi için setup.py içine tanıtmamız gerekiyor:

 nano ~/ros2_ws/src/fixed_wing_control/setup.py

 Dosyanın en altındaki entry_points kısmını şu şekilde güncellenir:
 entry_points={
        'console_scripts': [
            'telemetry_node = fixed_wing_control.telemetry_node:main',
            'control_node = fixed_wing_control.control_node:main',
        ],
    },

5.ADIM: Paketi Derleme ve Çalıştırma:
 Sadece yeni oluşturduğumuz paketi derleyelim:
 cd ~/ros2_ws
 colcon build --packages-select fixed_wing_control
 source install/setup.bash
 
 Şimdi Telemetri Düğümünü test edelim (Agent ve PX4 arka planda çalışırken):
 ros2 run fixed_wing_control telemetry_node

 Şimdi yeni bir 4. terminali açıp kontrol düğümünü çalıştırıyoruz:
 source ~/ros2_ws/install/setup.bash
 ros2 run fixed_wing_control control_node

 ## Bu Adımda Yaptıklarımız:
  1. Çalışma Alanı ve px4_msgs Yapısı

    Workspace: ~/ros2_ws oluşturuldu ve ~/ros2_ws/install/setup.bash satırı ~/.bashrc dosyasına kalıcı olarak eklendi.

    Sürüm Eşleşmesi: PX4 sürümü v1.18.0-beta1 olduğu için px4_msgs paketi main dalından indirilip colcon build ile derlendi.

    Versiyonlu Topic İsimleri: Bu PX4 sürümünde çıktılar versiyon numarası taşır (/fmu/out/vehicle_local_position_v1, /fmu/out/vehicle_status_v5).

2. Modüler Paket Mimarisi (fixed_wing_control)

    Şablon: ament_python ile rclpy ve px4_msgs bağımlılıkları tanımlanarak oluşturuldu.

    Telemetri Düğümü (telemetry_node.py): Sadece dinleyici (Subscriber). Konum, hız, Arm durumu ve uçuş modunu (nav_state) okuyup 1 Hz hızında terminale özetler.

    Kontrol Düğümü (control_node.py): Yayıncı (Publisher) + Durum Makinesi (State Machine). 10 Hz (0.1 sn) döngüyle çalışır:

        INIT: Offboard'a geçmeden önce 2 saniye boyunca (20 adet) kalp atışı ve hedef noktası yollar.

        OFFBOARD_AND_ARM: /fmu/in/vehicle_command üzerinden önce Offboard moduna geçiş, ardından Arm komutunu gönderir.

        MISSION: /fmu/in/offboard_control_mode (kalp atışı) ve /fmu/in/trajectory_setpoint (hedef konum) yayınını kesintisiz sürdürür.

    Kayıt (setup.py): İki düğümün ros2 run ile çalışabilmesi için entry_points -> console_scripts altına eklendi.

3. Kodda Dikkat Edilen Kritik Mühendislik Detayları

    QoS Uyumu: PX4 verileri BEST_EFFORT ve TRANSIENT_LOCAL politikasıyla yayınlar. ROS 2 varsayılanı RELIABLE olduğu için düğümlerde özel QoSProfile tanımlanmazsa veri akışı sağlanmaz.

    NED Koordinat Sistemi: PX4 Kuzey-Doğu-Aşağı (North-East-Down) eksenini kullanır. Bu yüzden 50 m irtifa komutu z = -50.0 olarak gönderilir; telemetride okunurken -z ile pozitif metreye çevrilir.

    Heartbeat (Kalp Atışı) Şartı: PX4, Offboard moduna geçmeden önce ve uçuş boyunca saniyede en az 2 Hz hızında OffboardControlMode mesajı bekler; biz güvenlik payıyla 10 Hz kullanıyoruz.

4. Günlük Kullanım ve Hızlı Derleme Komutları

    Kodda değişiklik yaptıktan sonra sadece bu paketi derlemek:cd ~/ros2_ws && colcon build --packages-select fixed_wing_control && source install/setup.bash

    Düğümleri ayrı terminallerde çalıştırmak:

        ros2 run fixed_wing_control telemetry_node

        ros2 run fixed_wing_control control_node



# 4.Sabit Kanatlı (Fixed-Wing) Otonom Uçuş Testi:
 Sabit kanatlı bir uçağı multikopter gibi doğrudan OFFBOARD modunda yerden kaldıramamayız; kanatlarda taşıma kuvveti (lift) oluşması için pistte hızlanıp belirli bir tırmanış açısıyla havalanması gerekir. Bu yüzden bu görevde hibrit bir durum makinesi kuracağız:

 Neden Bu Yöntemi Seçiyoruz? (Aerodinamik Mantık)

    Kalkış (VEHICLE_CMD_NAV_TAKEOFF): Uçağı pistten kaldırma işini PX4'ün kendi sabit kanat kalkış kontrolcüsüne bırakıyoruz. Uçak pistte hızlanır, burnunu kaldırır ve güvenli irtifaya (25 metre) tırmanır.

    Offboard'a Geçiş ve Rota Takibi: Uçak 25 metreyi geçtiği anda bizim control_node düğümümüz kontrolü (OFFBOARD) devralır ve uçağı 40 metre irtifada (z = -40.0) 200×200 metrelik bir dikdörtgen rotada uçurur.

    Neden 200 Metre Aralık ve 40 Metre Yarıçap? Sabit kanatlı uçaklar yerinde dönemez, geniş bir dönüş yarıçapına (turning radius) ihtiyaç duyar. Hedefleri birbirine yakın (örneğin 20 m) verirsen uçak hedefin etrafında sonsuza kadar daire çizer.

    Neden yaw = NaN? Sabit kanatta uçağın burnu her zaman uçuş yönüne bakmalıdır. yaw değerini NaN bırakarak yönelim hesabını PX4'ün sabit kanat kontrolcüsüne bırakıyoruz.

 1. Adım: control_node.py Dosyasını Sabit Kanat Uçuşuna Göre Güncelleme:
  dosyayı açma:
  nano ~/ros2_ws/src/fixed_wing_control/fixed_wing_control/control_node.py

  Eski kodu silip bir önceki mesajdaki yeni sabit kanat kodunu yapıştır, kaydet ve çık (Ctrl + O -> Enter -> Ctrl + X).

 paketi derle:
 cd ~/ros2_ws
 colcon build --packages-select fixed_wing_control
 source install/setup.bash

 2.Adım: 2. terminaldeki uyarıyı kapatıyoruz.

 param set NAV_DLL_ACT 0
 param set COM_RCL_EXCEPT 4






















































































 
