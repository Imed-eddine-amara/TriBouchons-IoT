"""
Code ESP32 (MicroPython) : recoit les commandes de mqtt_publisher.py (Raspberry Pi)
et actionne le servo de la couleur correspondante.

Commandes recues (topic MQTT_TOPIC) :
    RED / BLUE / GREEN : pousse le bouchon avec le servo de cette couleur,
                         puis le servo revient seul au repos (sans bloquer)
    ALL                : tous les servos en position repos
    HOME               : tous les servos au milieu (90 deg)
Les bouchons defectueux ne recoivent aucune commande -> aucun servo ne bouge.
"""
import network
import time
import machine
import ubinascii
from machine import Pin, PWM
from umqtt.simple import MQTTClient

# ==================================
# 1. CONFIGURATION WIFI
# ==================================
SSID = "HG"
PASSWORD = "12345678"
WIFI_TIMEOUT_S = 20

# ==================================
# 2. CONFIGURATION MQTT
# ==================================
# Doit etre identique a mqtt_publisher.py (Raspberry Pi)
MQTT_BROKER = "test.mosquitto.org"
MQTT_PORT = 1883
MQTT_TOPIC = b"projet_esp32_servos/test123"

# ID unique (base sur l'adresse de la puce) : sur un broker public, deux
# clients avec le meme ID se deconnectent l'un l'autre.
MQTT_CLIENT_ID = b"ESP32_SERVOS_" + ubinascii.hexlify(machine.unique_id())

KEEPALIVE_S = 60
PING_INTERVAL_S = 30      # < keepalive, sinon le broker coupe la connexion

# ==================================
# 3. CONFIGURATION SERVOMOTEURS
# ==================================
# Largeur d'impulsion (microsecondes). Si ton servo bute / vibre en fin de
# course, reduis la plage (ex: 1000 -> 2000).
IMPULSION_MIN_US = 500    # angle 0
IMPULSION_MAX_US = 2500   # angle 180
PERIODE_US = 20000        # 50 Hz

DUREE_POUSSE_MS = 2000    # temps passe en position "pousse"


def us_vers_duty(us):
    return int(us * 65535 / PERIODE_US)


class Poussoir:
    """Un servo avec sa propre position de repos et de poussee."""

    def __init__(self, pin, repos, pousse):
        self.pwm = PWM(Pin(pin), freq=50)
        self.repos = repos
        self.pousse = pousse
        self.retour_a = None      # instant (ticks_ms) du retour au repos
        self.aller_repos()

    def set_angle(self, angle):
        angle = max(0, min(180, angle))
        us = IMPULSION_MIN_US + (angle / 180) * (IMPULSION_MAX_US - IMPULSION_MIN_US)
        self.pwm.duty_u16(us_vers_duty(us))

    def pousser(self):
        self.set_angle(self.pousse)
        self.retour_a = time.ticks_add(time.ticks_ms(), DUREE_POUSSE_MS)

    def aller_repos(self):
        self.set_angle(self.repos)
        self.retour_a = None

    def update(self):
        # Appele dans la boucle principale : ramene au repos sans bloquer
        if self.retour_a is not None and time.ticks_diff(time.ticks_ms(), self.retour_a) >= 0:
            self.aller_repos()


# pin GPIO, angle de repos, angle de poussee
SERVOS = {
    "RED":   Poussoir(22, repos=0,   pousse=110),
    "BLUE":  Poussoir(16, repos=180, pousse=25),
    "GREEN": Poussoir(32, repos=0,   pousse=135),
}

# ==================================
# 4. CONNEXION WIFI
# ==================================
wifi = network.WLAN(network.STA_IF)


def connecter_wifi():
    print("Connecting to WiFi...")
    wifi.active(True)
    if not wifi.isconnected():
        wifi.connect(SSID, PASSWORD)
        debut = time.time()
        while not wifi.isconnected():
            if time.time() - debut > WIFI_TIMEOUT_S:
                raise OSError("WiFi timeout")
            print(".", end="")
            time.sleep(0.5)

    print("\nWiFi Connected!")

    # Configuration DNS manuelle
    ip, mask, gateway, dns = wifi.ifconfig()
    wifi.ifconfig((ip, mask, gateway, "8.8.8.8"))
    print(wifi.ifconfig())


# ==================================
# 5. RECEPTION DES COMMANDES MQTT
# ==================================
def mqtt_callback(topic, msg):
    command = msg.decode().strip().upper()
    print("Commande recue :", command)

    if command in SERVOS:
        SERVOS[command].pousser()

    elif command == "ALL":
        for s in SERVOS.values():
            s.aller_repos()

    elif command == "HOME":
        for s in SERVOS.values():
            s.set_angle(90)
            s.retour_a = None

    else:
        print("Commande inconnue")


# ==================================
# 6. CONNEXION MQTT
# ==================================
client = None


def connecter_mqtt():
    global client
    print("Connecting to MQTT server...")
    client = MQTTClient(
        MQTT_CLIENT_ID,
        MQTT_BROKER,
        port=MQTT_PORT,
        keepalive=KEEPALIVE_S
    )
    client.set_callback(mqtt_callback)
    client.connect()
    client.subscribe(MQTT_TOPIC)
    print("MQTT Connected!")
    print("Subscribed to:", MQTT_TOPIC)
    print("Waiting for commands...")


def connexion_complete():
    """Reessaie jusqu'a reussir, SANS redemarrer la carte (les servos
    gardent leur position et continuent de revenir au repos)."""
    while True:
        try:
            if not wifi.isconnected():
                connecter_wifi()
            connecter_mqtt()
            return
        except Exception as e:
            print("Connexion echouee :", e)
            # on continue a faire vivre les servos pendant l'attente
            fin = time.ticks_add(time.ticks_ms(), 3000)
            while time.ticks_diff(time.ticks_ms(), fin) < 0:
                for s in SERVOS.values():
                    s.update()
                time.sleep(0.05)


# ==================================
# 7. BOUCLE PRINCIPALE
# ==================================
connexion_complete()
dernier_ping = time.time()

while True:
    try:
        # Lit les commandes arrivees (appelle mqtt_callback)
        client.check_msg()

        # Ramene les servos au repos quand leur temps de poussee est ecoule
        for s in SERVOS.values():
            s.update()

        # Ping regulier pour garder la connexion ouverte
        if time.time() - dernier_ping >= PING_INTERVAL_S:
            client.ping()
            dernier_ping = time.time()

        time.sleep(0.01)   # 10 ms : reaction rapide aux commandes

    except Exception as e:
        print("MQTT Error:", e)
        try:
            client.disconnect()
        except:
            pass
        connexion_complete()
        dernier_ping = time.time()