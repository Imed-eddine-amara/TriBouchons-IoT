"""
Publie la couleur du bouchon detectee par cup_roundness_pi.py vers l'ESP32 via MQTT.

Usage:
    python3 mqtt_publisher.py
"""
import time
import paho.mqtt.client as mqtt
from cup_roundness_pi import detect, detect_and_draw, init_camera, close_camera
import cv2  # apres cup_roundness_pi (qui regle l'affichage Qt pour Wayland)

# ==================================
# 1. CONFIGURATION MQTT
# ==================================
MQTT_CLIENT_ID = "RASPBERRY_PI_PUB_01"
MQTT_BROKER = "test.mosquitto.org"
MQTT_PORT = 1883

# Doit être identique au topic écouté par l'ESP32
MQTT_TOPIC = "projet_esp32_servos/test123"

COMMANDES_VALIDES = {"RED", "BLUE", "GREEN", "ALL", "HOME"}

# Reglages camera / detection
ROI = None            # ex: (100, 0, 440, 480) pour ne regarder que la bande du tapis
# Bouchon defectueux (pas assez rond) = aucune commande envoyee pour ce bouchon

# Exposition camera :
#   True  = la camera regle elle-meme la luminosite (piece normale, sans LEDs)
#   False = exposition fixe courte (EXPOSURE_US / GAIN) : nette sur un tapis
#           qui bouge, mais il faut un eclairage LED puissant sinon image noire
AUTO_EXPOSURE = True
EXPOSURE_US = 3000
GAIN = 4.0

# Fenetre de detection (False = sans ecran, ex: lance par SSH)
SHOW_WINDOW = True
WINDOW_NAME = "Detection bouchons (q = quitter)"

# Une seule commande par bouchon
PERIODE_S = 0.1       # intervalle entre deux images analysees (~10 par seconde)
CONFIRM_FRAMES = 2    # meme couleur vue N images de suite avant d'envoyer
EMPTY_FRAMES = 3      # tapis vide N images de suite = bouchon parti

# ==================================
# 2. CONNEXION AU BROKER
# ==================================
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=MQTT_CLIENT_ID)

print(f"Connexion a {MQTT_BROKER}...")
client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
client.loop_start()
print("Connecte ! Pret a envoyer les commandes couleur.")

# Ouverture de la camera une seule fois (environ 2.5 s)
init_camera(roi=ROI, exposure_us=EXPOSURE_US, gain=GAIN, auto_exposure=AUTO_EXPOSURE)

# ==================================
# 3. BOUCLE PRINCIPALE
# ==================================
def log(msg):
    """Affiche un message horodate dans le Shell de Thonny."""
    print(f"[{time.strftime('%H:%M:%S')}] {msg}")


def envoyer(command):
    """Publie la commande. Retourne True si l'envoi a reussi."""
    if command not in COMMANDES_VALIDES:
        log(f"Couleur ignoree (non reconnue par l'ESP32) : {command}")
        return False
    result = client.publish(MQTT_TOPIC, command)
    if result.rc == mqtt.MQTT_ERR_SUCCESS:
        log(f">>> ENVOYE a l'ESP32 : {command}   (topic {MQTT_TOPIC})")
        return True
    log(f"Erreur lors de l'envoi MQTT de {command} (code {result.rc})")
    return False


# Etat "un bouchon par commande" :
#  - une couleur doit etre vue CONFIRM_FRAMES images de suite avant l'envoi
#  - ensuite plus rien n'est envoye tant que le tapis n'a pas ete vu vide
#    pendant EMPTY_FRAMES images (le bouchon est parti)
#  - un bouchon vu defectueux CONFIRM_FRAMES images de suite est ignore
#    (aucune commande) jusqu'a ce qu'il quitte l'image
derniere_envoyee = None   # couleur deja envoyee pour le bouchon actuel
candidate = None          # couleur en cours de confirmation
nb_candidate = 0
nb_vide = 0
nb_defaut = 0             # images defectueuses consecutives
defectueux = False        # bouchon actuel rejete -> on ne fait rien

derniere_commande = "-"   # affichee dans la fenetre


def traiter(res):
    """Met a jour l'etat avec le resultat d'une image et envoie si besoin."""
    global derniere_envoyee, candidate, nb_candidate, nb_vide, nb_defaut
    global defectueux, derniere_commande

    if res is None:
        # Aucun bouchon visible
        nb_vide += 1
        candidate, nb_candidate = None, 0
        nb_defaut = 0
        if nb_vide >= EMPTY_FRAMES and (derniere_envoyee is not None or defectueux):
            derniere_envoyee = None
            defectueux = False
            log("Bouchon parti, pret pour le suivant.")
        return
    nb_vide = 0

    # Bouchon defectueux : on ne fait rien
    if not res["good"]:
        nb_defaut += 1
        candidate, nb_candidate = None, 0
        if nb_defaut >= CONFIRM_FRAMES and not defectueux:
            defectueux = True
            derniere_commande = "RIEN (defectueux)"
            log(f"Bouchon DEFECTUEUX ({res['color'].upper()}) : aucune commande envoyee.")
        return
    nb_defaut = 0
    if defectueux:
        return

    couleur = res["color"].strip().upper() if res["color"] != "unknown" else None
    if couleur and couleur != derniere_envoyee:
        if couleur == candidate:
            nb_candidate += 1
        else:
            candidate, nb_candidate = couleur, 1
        if nb_candidate >= CONFIRM_FRAMES:
            if envoyer(couleur):
                derniere_commande = couleur
            derniere_envoyee = couleur
            candidate, nb_candidate = None, 0


def afficher(img):
    """Affiche l'image de detection + l'etat MQTT. Retourne False si 'q'."""
    h = img.shape[0]
    if img.mean() < 25:
        cv2.putText(img, "IMAGE TROP SOMBRE : AUTO_EXPOSURE = True ou plus de lumiere",
                    (10, h - 85), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
    if defectueux:
        etat, c = "DEFECTUEUX -> rien envoye", (0, 0, 255)
    elif derniere_envoyee:
        etat, c = f"ENVOYE : {derniere_envoyee}", (0, 255, 255)
    else:
        etat, c = "En attente d'un bouchon...", (200, 200, 200)
    cv2.putText(img, etat, (20, h - 50), cv2.FONT_HERSHEY_SIMPLEX, 0.7, c, 2)
    cv2.putText(img, f"Derniere commande : {derniere_commande}", (20, h - 20),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
    cv2.imshow(WINDOW_NAME, img)
    # waitKey sert aussi de pause entre deux images
    return (cv2.waitKey(int(PERIODE_S * 1000)) & 0xFF) != ord("q")


try:
    while True:
        if SHOW_WINDOW:
            # Detection + image annotee (cup_roundness_pi.py)
            res, img = detect_and_draw()
            traiter(res)
            if not afficher(img):
                log("Touche q : arret.")
                break
        else:
            traiter(detect())
            time.sleep(PERIODE_S)

except KeyboardInterrupt:
    print("\nArret du script.")

finally:
    close_camera()
    client.loop_stop()
    client.disconnect()
    if SHOW_WINDOW:
        cv2.destroyAllWindows()