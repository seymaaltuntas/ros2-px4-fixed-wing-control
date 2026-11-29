# Teknik Rapor: Sabit Kanat Otonom Uçuş Mimarisi ve MAVSDK vs. ROS 2 + uXRCE-DDS Karşılaştırması

## 1. Proje Özeti ve Uygulanan Mimari

Bu çalışmada, sabit kanatlı bir insansız hava aracının (`gz_rc_cessna`) PX4 SITL ortamında ROS 2 Humble üzerinden otonom olarak kontrol edilmesi sağlanmıştır. Çok rotorlu (multicopter) araçlardan farklı olarak sabit kanatlı platformlar sıfır hızda havalanamadığından, kontrol düğümü (`control_node`) hibrit bir durum makinesi olarak tasarlanmıştır:

1. **Kalkış Aşaması:** `/fmu/in/vehicle_command_v1` üzerinden `VEHICLE_CMD_NAV_TAKEOFF` ve `ARM` komutları ile PX4'ün dahili sabit kanat kalkış kontrolcüsü devreye alınmıştır.
2. **Güvenli İrtifa ve Geçiş:** `/fmu/out/vehicle_local_position_v1` verisinden irtifa sürekli izlenmiş, 25 m eşiği aşıldığında (testte 25.1 m) 10 Hz `OffboardControlMode` akışı ile `OFFBOARD` moduna geçilmiştir.
3. **Rota Takibi:** `/fmu/in/trajectory_setpoint` üzerinden 40 m irtifada 4 noktalı dikdörtgen rota tanımlanmış ve hedefe yaklaşma yarıçapına göre ardışık waypoint geçişleri doğrulanmıştır.

### Geliştirme Sürecinde Çözülen Entegrasyon Sorunları
* **Topic Versiyonlama Uyumu:** PX4 `v1.18.0-beta1` sürümünde uORB mesajlarının `_v1` uzantısıyla yayınlandığı (`vehicle_local_position_v1`, `vehicle_command_v1`) tespit edilerek yayıncı ve aboneler güncellenmiştir.
* **Preflight Kısıtları:** QGroundControl bağlantısı olmadan otonom arming yapılabilmesi için `NAV_DLL_ACT=0` ve `COM_RCL_EXCEPT=4` parametreleri tanımlanmıştır.
* **Oturum Yönetimi:** `MicroXRCEAgent` süreçlerinin PX4'ten önce temiz başlatılmasıyla DDS istemci oturum çakışmaları giderilmiştir.

---

## 2. MAVSDK ile ROS 2 + uXRCE-DDS Karşılaştırması

| Kriter | MAVSDK | ROS 2 + uXRCE-DDS |
| :--- | :--- | :--- |
| **Mimari Model** | Tekil API (istemci-sunucu / kütüphane odaklı) | Dağıtık düğüm (node) mimarisi (Pub/Sub, Service, Action) |
| **İletişim Protokolü** | Doğrudan MAVLink (UDP/TCP/Serial) | XRCE-DDS üzerinden gerçek zamanlı DDS veri yolu |
| **PX4 Veri Erişimi** | MAVLink mesajlarına dönüştürülmüş sınırlı telemetri ve komut seti | PX4 dahili **uORB** konularına doğrudan düşük seviyeli erişim |
| **Gecikme ve Gerçek Zamanlılık** | Orta (MAVLink paketleme ve seri/UDP köprüleme maliyeti) | Çok düşük (uORB-DDS doğrudan eşleşmesi ve yapılandırılabilir QoS) |
| **Çoklu Sensör / Algoritma Ölçeklenebilirliği** | Sınırlı; görüntü işleme, SLAM veya sensör füzyonu için harici IPC gerekir | Yüksek; kamera, LiDAR, YOLO, SLAM ve planlama düğümleri aynı veri yolunda paralel çalışır |
| **Geliştirme ve Kurulum Maliyeti** | Düşük; `pip install mavsdk` ile hızlı prototipleme | Yüksek; `px4_msgs` sürüm eşleşmesi, DDS köprüsü ve QoS yapılandırması gerekir |
| **Hata İzolasyonu** | Tek süreç içinde çökme tüm görevi etkileyebilir | Düğümler bağımsız süreçlerdir; bir düğüm yeniden başlatılabilir |

---

## 3. Mimari Değerlendirme

### MAVSDK: Ne Zaman Tercih Edilmelidir?
MAVSDK, MAVLink protokolünü soyutlayan üst düzey bir API sunar. Tek bir Python veya C++ betiği ile görev yükleme, kalkış, iniş ve temel Offboard hız/konum komutları göndermek için pratiktir. Ancak sistem büyüdüğünde —örneğin eş zamanlı olarak bir derin öğrenme modelinin hedef tespiti yapması, başka bir sürecin engel sakınma rotası hesaplaması gerektiğinde— süreçler arası veri paylaşımı (IPC) manuel olarak kurulmak zorundadır.

### ROS 2 + uXRCE-DDS: Neden Ölçeklenebilir Otonomi Standardıdır?
PX4'ün dahili mesajlaşma altyapısı olan uORB, `uxrce_dds_client` modülü sayesinde doğrudan ROS 2 DDS veri yoluna açılır:
1. **Gerçek Zamanlı Veri Yolu ve QoS:** `BEST_EFFORT` ve `TRANSIENT_LOCAL` profilleri sayesinde yüksek frekanslı sensör/kontrol akışlarında paket birikmesi olmadan deterministik iletişim kurulur.
2. **Modüler ve Dağıtık Yapı:** `telemetry_node` ve `control_node` birbirinden bağımsız çalışır; mevcut kodu bozmadan bilgisayarlı görü veya görev planlayıcı düğümleri eklenebilir.
3. **Ekosistem Entegrasyonu:** `rviz2`, `rosbag2`, Nav2 ve Gazebo sensör köprüleri doğrudan aynı mesajlaşma altyapısını kullanır.

---

## 4. Test Sonuçları

Gazebo Sim üzerinde `gz_rc_cessna` modeli ile gerçekleştirilen uçuş testinde:
* Otonom `TAKEOFF` ve `ARM` komutları sonrası araç pistten sorunsuz havalanmıştır.
* 25.1 m irtifada `OFFBOARD` moduna geçiş doğrulanmıştır.
* 40 m irtifada tanımlı 4 noktalı dikdörtgen rotada art arda çoklu tam tur (Hedef 1 -> 2 -> 3 -> 4 döngüsü) kararlı biçimde tamamlanmış ve ekran kaydı ile belgelenmiştir.
