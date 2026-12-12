import time
import machine
from machine import Pin, PWM
from time import sleep
in1 = Pin(22, Pin.OUT)
in2 = Pin(23, Pin.OUT)
ena = PWM(Pin(25), freq=1000)
def moteur_avant(vitesse_pct):
    """Fait tourner le moteur en avant (vitesse de 0 à 100%)."""
    in1.value(1)
    in2.value(0)
    definir_vitesse(vitesse_pct)
def moteur_arriere(vitesse_pct):
    """Fait tourner le moteur en arriere (vitesse de 0 à 100%)."""
    in1.value(0)
    in2.value(1)
    definir_vitesse(vitesse_pct)
def moteur_stop():
    """Arrete le moteur."""
    in1.value(0)
    in2.value(0)
    definir_vitesse(0)
def definir_vitesse(pct):
    """Convertit un pourcentage (0-100) en valeur PWM 16 bits (0-65535)."""
    pct = max(0, min(100, pct))  # Limite entre 0 et 100
    duty = int((pct / 100) * 65535)
    ena.duty_u16(duty)
while True:
    print("Avance à 50%")
    moteur_avant(100)
