/* Configuration des pins moteurs (Pont en H L298N / L293D) */
#define ENA 5   // Broche PWM (~) moteur A
#define IN1 8
#define IN2 9

#define IN3 10
#define IN4 11
#define ENB 6   // Broche PWM (~) moteur B

/* Vitesse unique pour les deux moteurs (entre 0 et 255) */
int vitesseMoteurs = 150; // 255 = vitesse maximale (100%)

/* Configuration du capteur infrarouge */
#define IR_OUT_PIN 3

void setup() {
  Serial.begin(9600);

  // Initialisation du capteur IR
  pinMode(IR_OUT_PIN, INPUT);

  // Initialisation des pins moteurs
  pinMode(ENA, OUTPUT);
  pinMode(IN1, OUTPUT);
  pinMode(IN2, OUTPUT);
  
  pinMode(IN3, OUTPUT);
  pinMode(IN4, OUTPUT);
  pinMode(ENB, OUTPUT);

  // Démarrage initial des moteurs
  demarrerMoteurs();
}

void loop() {
  int etat = digitalRead(IR_OUT_PIN);

  if (etat == 1) {
    Serial.println("PIECE DETECTEE !");
    delay(325);
    arreterMoteurs();
    delay(1000);
  } 
  else {
    Serial.println("Aucune piece");
    demarrerMoteurs();
  }

  delay(50);
}

/* --- Fonctions utilitaires --- */

void demarrerMoteurs() {
  // Même vitesse envoyée aux deux moteurs
  analogWrite(ENA, vitesseMoteurs);
  analogWrite(ENB, vitesseMoteurs);

  // Sens de rotation
  digitalWrite(IN1, HIGH);
  digitalWrite(IN2, LOW);
  digitalWrite(IN3, HIGH);
  digitalWrite(IN4, LOW);
}

void arreterMoteurs() {
  analogWrite(ENA, 0);
  analogWrite(ENB, 0);
  
  digitalWrite(IN1, LOW);
  digitalWrite(IN2, LOW);
  digitalWrite(IN3, LOW);
  digitalWrite(IN4, LOW);
}