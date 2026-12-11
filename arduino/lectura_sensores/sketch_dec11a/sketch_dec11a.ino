// Conexiones:
// A0 -> Cursor de potenciometro 10k (extremos a 5V y GND)
// A1 -> Salida Vout de LM35 (Vs a 5V, GND a GND)

const unsigned long PERIODO_MS = 100; // Muestreo a 10 Hz
unsigned long t_anterior = 0;

void setup() {
  Serial.begin(9600); // Trama 8N1 por defecto
  Serial.println("# t_ms,A0,A1");
}

void loop() {
  unsigned long t_actual = millis();
  if (t_actual - t_anterior >= PERIODO_MS) {
    t_anterior = t_actual;
    int lectura_a0 = analogRead(A0);
    int lectura_a1 = analogRead(A1);

    Serial.print(t_actual);
    Serial.print(",");
    Serial.print(lectura_a0);
    Serial.print(",");
    Serial.println(lectura_a1);
  }
}
