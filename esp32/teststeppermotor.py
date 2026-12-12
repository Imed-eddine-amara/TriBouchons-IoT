
from machine import Pin
from time import sleep_ms

# GPIO ESP32
IN1 = Pin(18, Pin.OUT)
IN2 = Pin(19, Pin.OUT)
IN3 = Pin(22, Pin.OUT)
IN4 = Pin(23, Pin.OUT)

# Sequence Full Step
sequence = [
    (1, 0, 1, 0),
    (0, 1, 1, 0),
    (0, 1, 0, 1),
    (1, 0, 0, 1)
]

def apply_step(step):
    IN1.value(step[0])
    IN2.value(step[1])
    IN3.value(step[2])
    IN4.value(step[3])

def stop_motor():
    IN1.value(0)
    IN2.value(0)
    IN3.value(0)
    IN4.value(0)

def rotate(steps, delay=10, direction=1):
    for i in range(steps):
        index = i % 4

        if direction == -1:
            index = 3 - index

        apply_step(sequence[index])
        sleep_ms(delay)

    stop_motor()

try:
    while True:
        print("Sens horaire")
        rotate(100, 100, 1)

        sleep_ms(1000)

        print("Sens antihoraire")
        rotate(100, 10, -1)

        sleep_ms(1000)

except KeyboardInterrupt:
    stop_motor()
    print("Test termine")
