from machine import Pin
import time
from time import sleep
# Configuration uniquement des 2 broches de direction
in1 = Pin(18, Pin.OUT)
in2 = Pin(19, Pin.OUT)
in1.value(0)
in2.value(0)
print("Moteur activé (sans broche ENA dans le code)")
# Faire tourner le moteur en continu
while True :
    
    in1.value(1)
    in2.value(0)
    sleep(2)

