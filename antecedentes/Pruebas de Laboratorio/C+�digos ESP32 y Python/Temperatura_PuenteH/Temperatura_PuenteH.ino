#include <Wire.h>
#include <math.h>

/*
 * Control inicial de temperatura para el conjunto placa + Peltier.
 *
 * Hardware identificado en VASTAGO 2.1.sch:
 *   ADS1115 A2: divisor 3V3 - NTC 100k - R3 100k - GND
 *   I2C: SCL=25, SDA=33, ADS1115=0x48
 *
 * Para esta ESP32 DevKit/WROOM se utiliza el canal B del puente H:
 *   ENB=GPIO32, IN4=GPIO26, IN3=GPIO27
 * En este programa IN3/IN4 forman las dos entradas de dirección y ENB es
 * el PWM de habilitación. Se evitan GPIO1/GPIO3 (UART) y GPIO2 (arranque).
 * Si el sentido térmico queda invertido, intercambiar IN3 e IN4.
 */

// ---------- Pines y medición ----------
constexpr uint8_t PIN_SDA = 33;
constexpr uint8_t PIN_SCL = 25;
constexpr uint8_t ADS1115_ADDRESS = 0x48;
constexpr uint8_t ADS1115_TEMPERATURE_CHANNEL = 2; // A2
constexpr uint8_t ADS1115_PRESSURE_CHANNEL = 3;    // A3

constexpr uint8_t PIN_HBRIDGE_IN3 = 27;
constexpr uint8_t PIN_HBRIDGE_IN4 = 26;
constexpr uint8_t PIN_HBRIDGE_PWM = 32;       // ENB

// ---------- Parámetros del termistor ----------
constexpr float NTC_R_NOMINAL = 100000.0f;    // R a 25 °C
constexpr float NTC_BETA = 3950.0f;            // Ajustar al modelo real
constexpr float NTC_T_NOMINAL_K = 298.15f;
constexpr float DIVIDER_RESISTOR = 100000.0f;  // R3
constexpr float ADC_FULL_SCALE_V = 4.096f;    // ADS1115 PGA ±4.096 V

// ---------- Control ----------
float setpointC = 25.0f;
constexpr float MAX_SAFE_TEMPERATURE_C = 80.0f;
constexpr float MIN_SAFE_TEMPERATURE_C = -20.0f;
constexpr uint32_t CONTROL_PERIOD_MS = 1000;
constexpr uint32_t SENSOR_TIMEOUT_MS = 3000;

// Valores iniciales conservadores. Ajustar experimentalmente.
float kp = 50.0f;
float ki = 1.0f;
float kd = 0.0f;
constexpr float MAX_INTEGRAL = 35.0f;
constexpr uint8_t PWM_MAX = 220;               // limita el esfuerzo inicial

float integral = 0.0f;
float previousError = 0.0f;
uint32_t lastControlMs = 0;
uint32_t lastValidSensorMs = 0;
uint32_t sampleStartMs = 0;

void adsWriteRegister(uint8_t reg, uint16_t value) {
  Wire.beginTransmission(ADS1115_ADDRESS);
  Wire.write(reg);
  Wire.write(value >> 8);
  Wire.write(value & 0xFF);
  Wire.endTransmission();
}

bool adsReadRegister(uint8_t reg, int16_t &value) {
  Wire.beginTransmission(ADS1115_ADDRESS);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0 || Wire.requestFrom(ADS1115_ADDRESS, (uint8_t)2) != 2) {
    return false;
  }
  value = (int16_t)((Wire.read() << 8) | Wire.read());
  return true;
}

bool readADS1115Raw(uint8_t channel, int16_t &raw) {
  if (channel > 3) return false;

  // Single-shot, entrada AINx-GND, PGA ±4.096 V, 128 SPS.
  uint16_t mux = (uint16_t)(4 + channel) << 12;
  constexpr uint16_t configBase = 0xC000 | 0x0200 | 0x0100 | 0x0080 | 0x0003;
  adsWriteRegister(0x01, configBase | mux);
  delay(10);
  return adsReadRegister(0x00, raw);
}

bool readTemperatureC(float &temperatureC) {
  int16_t raw = 0;
  if (!readADS1115Raw(ADS1115_TEMPERATURE_CHANNEL, raw)) return false;

  float voltage = (float)raw * ADC_FULL_SCALE_V / 32768.0f;
  if (voltage <= 0.01f || voltage >= 3.29f) return false;

  // El esquema conecta NTC hacia 3V3 y R3 hacia GND.
  // NTC arriba y R3 abajo: Vout = 3V3 * R3 / (RNTC + R3).
  float ntcResistance = DIVIDER_RESISTOR * (3.3f - voltage) / voltage;
  float temperatureK = 1.0f / (1.0f / NTC_T_NOMINAL_K + log(ntcResistance / NTC_R_NOMINAL) / NTC_BETA);
  temperatureC = temperatureK - 273.15f;
  return isfinite(temperatureC) && temperatureC > MIN_SAFE_TEMPERATURE_C && temperatureC < MAX_SAFE_TEMPERATURE_C;
}

void setPeltier(int16_t command) {
  command = constrain(command, -(int16_t)PWM_MAX, (int16_t)PWM_MAX);
  if (command == 0) {
    digitalWrite(PIN_HBRIDGE_IN3, LOW);
    digitalWrite(PIN_HBRIDGE_IN4, LOW);
    analogWrite(PIN_HBRIDGE_PWM, 0);
    return;
  }

  // Si la acción térmica queda invertida, intercambiar IN3 e IN4.
  digitalWrite(PIN_HBRIDGE_IN3, command > 0 ? HIGH : LOW); // calentar
  digitalWrite(PIN_HBRIDGE_IN4, command > 0 ? LOW : HIGH); // enfriar
  analogWrite(PIN_HBRIDGE_PWM, abs(command));
}

void stopPeltier() {
  integral = 0.0f;
  previousError = 0.0f;
  setPeltier(0);
}

void readSerialCommands() {
  if (!Serial.available()) return;
  String command = Serial.readStringUntil('\n');
  command.trim();
  command.toUpperCase();

  float requested = NAN;
  bool isTemperatureCommand = false;

  // Se acepta tanto "30.0" como "SET 30.0".
  if (command.startsWith("SET ")) {
    requested = command.substring(4).toFloat();
    isTemperatureCommand = true;
  } else if (command.length() > 0 && (isDigit(command[0]) || command[0] == '-' || command[0] == '.')) {
    requested = command.toFloat();
    isTemperatureCommand = true;
  }

  if (isTemperatureCommand) {
    if (requested >= MIN_SAFE_TEMPERATURE_C && requested <= MAX_SAFE_TEMPERATURE_C) {
      setpointC = requested;
      integral = 0.0f;
      previousError = 0.0f;
      Serial.printf("Nueva temperatura objetivo: %.2f C\n", setpointC);
    } else {
      Serial.printf("Temperatura invalida. Rango permitido: %.1f a %.1f C\n",
                    MIN_SAFE_TEMPERATURE_C, MAX_SAFE_TEMPERATURE_C);
    }
  } else if (command == "STOP") {
    setpointC = NAN;
    stopPeltier();
    Serial.println("Peltier detenido");
  } else if (command == "START") {
    if (!isfinite(setpointC)) setpointC = 25.0f;
    sampleStartMs = millis();
    integral = 0.0f;
    previousError = 0.0f;
    Serial.printf("Muestreo iniciado. Objetivo: %.2f C\n", setpointC);
  } else if (command == "RESET" || command == "MUESTREO") {
    sampleStartMs = millis();
    integral = 0.0f;
    previousError = 0.0f;
    Serial.println("Conteo de muestreo reiniciado");
  } else {
    Serial.println("Comando no reconocido. Escriba una temperatura, SET 30, START, RESET o STOP");
  }
}

void setup() {
  Serial.begin(115200);
  Wire.begin(PIN_SDA, PIN_SCL);

  pinMode(PIN_HBRIDGE_IN3, OUTPUT);
  pinMode(PIN_HBRIDGE_IN4, OUTPUT);
  pinMode(PIN_HBRIDGE_PWM, OUTPUT);
  Serial.setTimeout(100);
  stopPeltier();

  Serial.println("Control de temperatura iniciado");
  Serial.println("Escriba la temperatura objetivo en C y presione Enter (ej.: 30.5)");
  Serial.println("Comandos: SET 30.0 | START | RESET | STOP");
  Serial.println("Formato: s;segundos_enteros;pr;presion_raw;tp;temp_placa;sp;temp_objetivo;pwm;salida");
  sampleStartMs = millis();
  lastValidSensorMs = sampleStartMs;
}

void loop() {
  readSerialCommands();
  uint32_t now = millis();
  if (now - lastControlMs < CONTROL_PERIOD_MS) return;
  float temperatureC = NAN;
  int16_t pressureRaw = 0;
  bool pressureOk = readADS1115Raw(ADS1115_PRESSURE_CHANNEL, pressureRaw);
  lastControlMs = now;
  uint32_t elapsedSeconds = (now - sampleStartMs) / 1000UL;

  if (!readTemperatureC(temperatureC)) {
    if (pressureOk) {
      Serial.printf("s;%lu;pr;%d;tp;ERR;sp;%.2f;pwm;0\n",
                    elapsedSeconds, pressureRaw, setpointC);
    } else {
      Serial.printf("s;%lu;pr;ERR;tp;ERR;sp;%.2f;pwm;0\n",
                    elapsedSeconds, setpointC);
    }
    if (now - lastValidSensorMs > SENSOR_TIMEOUT_MS) {
      stopPeltier();
      Serial.println("FALLO: lectura del termistor; Peltier detenido");
    }
    return;
  }
  lastValidSensorMs = now;

  if (!isfinite(setpointC)) {
    stopPeltier();
    if (pressureOk) {
      Serial.printf("s;%lu;pr;%d;tp;%.2f;sp;STOP;pwm;0\n",
                    elapsedSeconds, pressureRaw, temperatureC);
    } else {
      Serial.printf("s;%lu;pr;ERR;tp;%.2f;sp;STOP;pwm;0\n",
                    elapsedSeconds, temperatureC);
    }
    return;
  }

  float dt = CONTROL_PERIOD_MS / 1000.0f;
  float error = setpointC - temperatureC;
  float derivative = (error - previousError) / dt;
  float unsaturated = kp * error + ki * integral + kd * derivative;
  if (fabsf(unsaturated) < PWM_MAX) {
    integral = constrain(integral + error * dt, -MAX_INTEGRAL, MAX_INTEGRAL);
  }
  float command = kp * error + ki * integral + kd * derivative;
  if (temperatureC >= MAX_SAFE_TEMPERATURE_C || temperatureC <= MIN_SAFE_TEMPERATURE_C) {
    command = 0;
  }
  setPeltier((int16_t)constrain(command, -(float)PWM_MAX, (float)PWM_MAX));
  previousError = error;

  if (pressureOk) {
    Serial.printf("s;%lu;pr;%d;tp;%.2f;sp;%.2f;pwm;%.1f\n",
                  elapsedSeconds, pressureRaw, temperatureC, setpointC, command);
  } else {
    Serial.printf("s;%lu;pr;ERR;tp;%.2f;sp;%.2f;pwm;%.1f\n",
                  elapsedSeconds, temperatureC, setpointC, command);
  }
}
