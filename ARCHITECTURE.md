# Architecture IoT — Tri automatique de bouchons par vision artificielle

Un projet IoT complet qui associe mécanique, vision artificielle et communication réseau pour trier des bouchons par couleur.

## Modèle (3 couches)

| Couche | Rôle dans le projet |
|--------|---------------------|
| **Perception** | Capteur infrarouge (Arduino), caméra Pi IMX219, 2 moteurs DC du tapis, 3 servomoteurs ; cartes Arduino Uno, Raspberry Pi, ESP32 |
| **Réseau / transport** | WiFi (Raspberry Pi + ESP32), protocole MQTT publish/subscribe via le broker public `test.mosquitto.org:1883` |
| **Application** | Logique de tri (forme + couleur → commande), fenêtre de supervision OpenCV, journal horodaté |

Étendu vers 5 couches : **Transport** = WiFi + MQTT ; **Traitement** = Raspberry Pi en edge computing (l'image ne quitte jamais le Pi ; seul un mot de 3 à 5 octets circule sur le réseau) ; **Business** = tri pour le recyclage et le contrôle qualité.

## Flux de données

1. Capteur IR détecte le bouchon → Arduino arrête le tapis 1 s (après 325 ms)
2. Caméra Pi capture l'image
3. OpenCV segmente (Lab + Otsu), mesure la forme (circularité ≥ 0,80, rapport d'axes ≥ 0,80, écart radial ≤ 10 %)
4. Si forme valide : vote de la couleur (HSV : rouge 0–10 / 165–179, vert 40–85, bleu 95–130 ; ≥ 50 % des pixels)
5. Raspberry Pi publie `RED` / `GREEN` / `BLUE` sur `projet_esp32_servos/test123` (QoS 0, une seule commande par bouchon)
6. ESP32 abonné actionne le servomoteur correspondant (PWM 50 Hz, 500–2500 µs), puis revient au repos après 2 s

## Répartition des rôles

- **Arduino Uno (C++)** : convoyeur et capteur IR — autonome, aucun réseau (temps réel isolé)
- **Raspberry Pi (Python 3)** : vision OpenCV + publication MQTT (~10 images/s)
- **ESP32 (MicroPython)** : objet connecté actionneur — WiFi + abonnement MQTT + 3 servos

## Fichiers

- `arduino/Arduino.ino` — convoyeur
- `raspberry-pi/cup_roundness_pi.py` — vision (segmentation, forme, couleur)
- `raspberry-pi/mqtt_publisher.py` — publication MQTT
- `esp32/esp_code_mqtt.py` — abonnement MQTT + servos
- `esp32/{motors_test,simple,teststeppermotor}.py` — bancs d'essai moteurs
