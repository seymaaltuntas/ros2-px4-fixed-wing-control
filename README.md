# ROS 2 Humble & PX4 SITL Sabit Kanat Otonom Uçuş Kontrolü

Bu proje, Ubuntu 22.04 üzerinde **ROS 2 Humble**, **PX4 SITL (`gz_rc_cessna`)** ve **eProsima Micro-XRCE-DDS-Agent** kullanarak sabit kanatlı bir İHA'nın otonom pist kalkışını, `OFFBOARD` mod geçişini ve çok noktalı (waypoint) rota takibini gerçekleştiren Python paketini içerir.

## Sistem Mimarisi

~~~mermaid
flowchart LR
    subgraph Sim["Simülasyon ve Uçuş Kontrolcüsü"]
        GZ["Gazebo Sim 8<br/>(gz_rc_cessna)"] <-->|"Sensör / Aktüatör"| PX4["PX4 SITL v1.18<br/>(uORB & uxrce_dds_client)"]
    end

    PX4 <-->|"UDP:8888<br/>XRCE-DDS"| AGENT["Micro-XRCE-DDS-Agent"]

    subgraph ROS2["ROS 2 Humble (DDS Veri Yolu)"]
        AGENT -->|"vehicle_local_position_v1<br/>vehicle_status"| TEL["telemetry_node<br/>(Canlı Telemetri İzleme)"]
        AGENT -->|"vehicle_local_position_v1"| CTRL["control_node<br/>(Durum Makinesi - 10 Hz)"]
        CTRL -->|"vehicle_command_v1<br/>offboard_control_mode<br/>trajectory_setpoint"| AGENT
    end
~~~

## Gereksinimler

* **İşletim Sistemi:** Ubuntu 22.04 LTS (Jammy)
* **ROS 2:** Humble Hawksbill (`colcon` build araçları ile)
* **Simülatör:** PX4-Autopilot (`v1.18.0-beta1`) & Gazebo Sim (`gz_rc_cessna`)
* **Köprü:** eProsima `Micro-XRCE-DDS-Agent`
* **Mesaj Paketi:** `px4_msgs` (`main` dalı — PX4 uORB mesaj tanımlarıyla uyumlu)

---

## Adım Adım Kurulum

### 1. Micro-XRCE-DDS-Agent Kurulumu
~~~bash
git clone https://github.com/eProsima/Micro-XRCE-DDS-Agent.git
cd Micro-XRCE-DDS-Agent
mkdir build && cd build
cmake ..
make -j$(nproc)
sudo make install
sudo ldconfig /usr/local/lib/
~~~

### 2. ROS 2 Çalışma Alanı ve Paketlerin Derlenmesi
~~~bash
mkdir -p ~/ros2_ws/src
cd ~/ros2_ws/src
git clone https://github.com/PX4/px4_msgs.git
~~~
Bu depodaki `fixed_wing_control` klasörünü `~/ros2_ws/src/` dizinine kopyalayıp çalışma alanını derleyin:
~~~bash
cd ~/ros2_ws
source /opt/ros/humble/setup.bash
colcon build --packages-select px4_msgs fixed_wing_control
source install/setup.bash
~~~

---

## Çalıştırma Adımları

PX4 oturum çakışmalarını (`Segmentation fault`) önlemek için terminalleri aşağıdaki sırayla başlatın:

### Terminal 1 — DDS Köprüsü
~~~bash
MicroXRCEAgent udp4 -p 8888
~~~

### Terminal 2 — PX4 SITL ve Gazebo
~~~bash
cd ~/PX4-Autopilot
make px4_sitl gz_rc_cessna
~~~
`pxh>` satırı geldikten sonra yer kontrol istasyonu (GCS) bağlantı kilidini devre dışı bırakmak için:
~~~bash
param set NAV_DLL_ACT 0
param set COM_RCL_EXCEPT 4
~~~
*(Terminalde `Ready for takeoff!` mesajını doğrulayın.)*

### Terminal 3 — Telemetri Düğümü
~~~bash
source ~/ros2_ws/install/setup.bash
ros2 run fixed_wing_control telemetry_node
~~~

### Terminal 4 — Otonom Kontrol Düğümü
~~~bash
source ~/ros2_ws/install/setup.bash
ros2 run fixed_wing_control control_node
~~~

## Beklenen Uçuş Akışı
1. `control_node` sabit kanat `VEHICLE_CMD_NAV_TAKEOFF` ve `ARM` komutlarını `/fmu/in/vehicle_command_v1` üzerinden gönderir.
2. Uçak pistte hızlanıp havalanır ve 25 metre güvenli irtifaya ulaştığında `OFFBOARD` moduna geçer.
3. 10 Hz `OffboardControlMode` kalp atışı eşliğinde `TrajectorySetpoint` mesajlarıyla 40 metre irtifada 4 noktalı dikdörtgen rota döngüsünü otonom olarak takip eder.

# Simülasyon Uçuşu


https://github.com/user-attachments/assets/d502a756-32b2-4b7e-8ccd-429a0a022646


