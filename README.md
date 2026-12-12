# Tri automatique de bouchons par vision artificielle

*Automatic bottle-cap sorting by computer vision — IoT certification project*

**TP « Préparation à une certification IoT » — FISE 3, ISIMG Gabès — Année 2026–2027**  
Enseignante : Amel Lattrach

Une chaîne IoT complète qui trie des bouchons selon leur couleur (rouge, vert, bleu) et écarte les bouchons défectueux, de la détection physique jusqu'à l'action d'un servomoteur, via MQTT.

[![Rapport PDF](https://img.shields.io/badge/📄-Rapport_Tri_Bouchons_IoT.pdf-blue)](Rapport_Tri_Bouchons_IoT.pdf)
[![Présentation PPTX](https://img.shields.io/badge/🎤-Presentation_Tri_Bouchons_IoT.pptx-blue)](Presentation_Tri_Bouchons_IoT.pptx)
[![Démo (vidéo)](https://img.shields.io/badge/▶️-demo_tri_bouchons.mp4-red)](videos/montage/demo_tri_bouchons.mp4)

---

## 🎥 Démonstration

[![Voir la démonstration du tri (cliquez pour lancer la vidéo)](rapport/assets/screen.jpg)](videos/montage/demo_tri_bouchons.mp4)

*Vidéo de 58 s : caméra Pi et écran de supervision OpenCV synchronisés — un bouchon rouge est détecté, analysé et poussé dans son bac par le servomoteur.*

## 📸 Réalisation du prototype

Photos du système réel et de la détection en direct :

| Convoyeur + électronique | Écran de supervision | Détection bouchon rouge |
|---|---|---|
| ![photo1](rapport/assets/photo1.jpg) | ![screen](rapport/assets/screen.jpg) | ![cv_red_21](rapport/assets/cv_red_21.png) |

*Gauche : le convoyeur avec l'Arduino, le pont en H et les servomoteurs. Centre : fenêtre OpenCV affichant la forme et la couleur en temps réel. Détection : le bouchon est classé « GOOD » avec une circularité de 0,995 → commande RED envoyée en MQTT.*

D'autres captures d'essais sont disponibles dans le dossier [`rapport/assets/`](rapport/assets/).

---

## 👥 Membres du projet / Group members

Ce projet est un **travail de groupe**. Réalisé par :

| Nom | Rôle |
|-----|------|
| Imed Eddin Amara | Membre du groupe |
| Salem Ben Salem | Membre du groupe |
| Mohamed Amin Mhamdi | Membre du groupe |
| Mohamed Ghazi Assili | Membre du groupe |
| Mohamed Guider | Membre du groupe |
| **[Prénom Nom de ton ami]** | **[son rôle, ex. binôme / intégration ESP32]** — *[à compléter]* |
| Amel Lattrach | Enseignante encadrante |

> 👉 **Pour mentionner ton ami :** ajoute son prénom/nom dans le tableau ci-dessus (et son pseudo GitHub, ex: `@pseudo`), puis valide ce fichier (`git commit -am ... && git push`). Tu peux aussi l'inviter comme collaborateur sur le dépôt GitHub (voir « Publier sur GitHub » plus bas).
>
> **Dans le rapport PDF :** si tu veux aussi le faire figurer dans le rapport, ajoute son nom à la liste « Réalisé par » en page 1 de `Rapport_Tri_Bouchons_IoT.pdf` avant de le régénérer (ou ajoute une courte page/section « Remerciements »).

---

## 🎯 Présentation

Le système automatise un tri encore fait à la main (recyclage, contrôle qualité) :
1. **Détecter** — un capteur infrarouge repère le bouchon et le tapis s'arrête sous la caméra (Arduino)
2. **Analyser** — la caméra Pi + OpenCV vérifient la forme (rond ?) puis la couleur (Raspberry Pi, edge computing)
3. **Communiquer** — le Pi publie la décision en MQTT vers le broker public `test.mosquitto.org:1883`
4. **Agir** — l'ESP32 abonné actionne le servomoteur de la bonne couleur, qui pousse le bouchon dans son bac

Les bouchons défectueux (forme non circulaire) et les couleurs inconnues (ex. doré) ne reçoivent aucune commande et poursuivent leur chemin.

## ⚙️ Architecture

Voir `ARCHITECTURE.md` pour le détail (modèle 3 couches du cours, flux de données, répartition Arduino / Pi / ESP32).

**Flux :** Capteur IR → Arduino (stop tapis 1 s) → Caméra Pi → OpenCV (forme + couleur) → MQTT `RED`/`GREEN`/`BLUE` → ESP32 → servo correspondant.

## 🛠️ Matériel

| Composant | Rôle |
|-----------|------|
| Arduino Uno + pont en H L298N | Convoyeur (2 moteurs DC, PWM 150/255) + capteur IR (broche D3, 50 ms) |
| Raspberry Pi + caméra IMX219 | Vision OpenCV ≈ 10 images/s, 640×480, publication MQTT |
| ESP32 | WiFi, abonnement MQTT, 3 servomoteurs PWM 50 Hz |
| 3 servomoteurs | Rouge GPIO22 (0°→110°), Bleu GPIO16 (180°→25°), Vert GPIO32 (0°→135°) |
| Convoyeur | Tapis, 2 moteurs DC, structure carton, batteries, 3 bacs de tri |

## 💻 Logiciels

| Carte | Langage / IDE | Bibliothèques |
|-------|--------------|---------------|
| Arduino Uno | C/C++, Arduino IDE | `digitalRead`, `analogWrite`, `Serial` |
| Raspberry Pi | Python 3, Thonny | OpenCV, NumPy, Picamera2, paho-mqtt |
| ESP32 | MicroPython, Thonny | `umqtt.simple`, `network`, `machine.PWM` |
| Réseau | MQTT/TCP 1883 | Broker public `test.mosquitto.org`, topic `projet_esp32_servos/test123` |

## 🚀 Démarrage rapide

### 1. Arduino (convoyeur)
Ouvrez `arduino/Arduino.ino` dans l'IDE Arduino et téléversez sur l'Arduino Uno. Le tapis démarre seul ; le capteur IR sur D3 déclenche l'arrêt sous la caméra.

### 2. Raspberry Pi (vision + MQTT)
```bash
cd raspberry-pi
pip3 install opencv-python numpy picamera2 paho-mqtt
python3 cup_roundness_pi.py --image <une-photo>   # test sur une image
python3 mqtt_publisher.py                         # détection live + envoi MQTT
```
`mqtt_publisher.py` publie sur le broker `test.mosquitto.org` (aucun compte requis). Ajustez `MQTT_TOPIC` si vous changez celui de l'ESP32.

### 3. ESP32 (servos)
Flashez `esp32/esp_code_mqtt.py` sur l'ESP32 en MicroPython. Configurez `SSID`/`PASSWORD` (WiFi) et vérifiez que `MQTT_TOPIC` correspond à celui du Raspberry Pi, puis exécutez le script.

## 📊 Résultats (démonstration)

- 3 couleurs triées dans le bon bac : rouge, vert, bleu
- Circularité des bouchons ronds : 0,98 – 0,996 (seuil : 0,80)
- ≈ 10 images analysées par seconde ; 1 commande MQTT par bouchon
- Bouchon déformé → « DEFECT », aucune commande envoyée ; bouchon doré → `unknown`, ignoré

Voir la démo complète : `videos/montage/demo_tri_bouchons.mp4` (58 s, caméra + écran de supervision synchronisés).

## ⚠️ Limites et perspectives

**Limites :** broker public sans TLS ni authentification, QoS 0 sans accusé de réception, sensibilité à l'éclairage, arrêt du tapis par temporisation fixe, aucune donnée stockée.

**Perspectives :** broker Mosquitto local sécurisé (TLS), QoS 1 + retour d'état de l'ESP32, éclairage LED contrôlé, détection de défauts par CNN, tableau de bord Node-RED / InfluxDB / Grafana.

## 📄 Documents du dépôt

- `Rapport_Tri_Bouchons_IoT.pdf` — rapport écrit (12 pages)
- `Presentation_Tri_Bouchons_IoT.pptx` — support de soutenance (15 diapositives)
- `rapport/assets/` — images de supervision et captures d'essai du rapport

## 📂 Structure du dépôt

```
Tri_Bouchons_IoT/
├── README.md                      # ce fichier
├── LICENSE                        # MIT
├── ARCHITECTURE.md                # détail de l'architecture IoT
├── Rapport_Tri_Bouchons_IoT.pdf   # rapport
├── Presentation_Tri_Bouchons_IoT.pptx  # présentation
├── arduino/Arduino.ino            # convoyeur (C++)
├── raspberry-pi/                  # vision + publication MQTT (Python)
├── esp32/                         # abonnement MQTT + servos (MicroPython)
├── videos/                        # démonstration + rushs d'essai
└── rapport/assets/                # images du rapport
```

*(Le snapshot `projet.zip` et les gros rushs vidéos bruts ne sont pas suivis par git — voir `.gitignore`.)*

---

## 🔗 Publier sur GitHub (ce dépôt)

1. Créez un dépôt **privé ou public** sur GitHub (ne cochez pas « Initialize with a README »).
2. Dans ce dossier, ouvrez un terminal et exécutez :

```bash
git init
git add .
git commit -m "Projet IoT : tri de bouchons par vision artificielle"
git branch -M main
git remote add origin https://github.com/VOTRE-PSEUDO/Tri_Bouchons_IoT.git
git push -u origin main
```

3. **Pour mentionner ton ami :**
   - Ajoute son nom au tableau ci-dessus dans ce `README.md`, puis repousse (`git commit -am ... && git push`).
   - Invite-le comme collaborateur : sur GitHub, dépôt → **Settings → Collaborators → Add people** → son pseudo GitHub. Il pourra pousser des modifications.
   - Si vous êtes plusieurs à gérer le dépôt, créez plutôt une **GitHub Organization** et transférez-y le dépôt (Settings → General → Danger zone → Transfer).

4. (Optionnel) Pour suivre les gros rushs vidéos plus tard : `git lfs install && git lfs track "*.mp4"` avant de les ajouter.

---

*Conçu dans le cadre du TP de certification IoT, ISIMG Gabès — 2026–2027.*
