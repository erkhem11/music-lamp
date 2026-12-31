// Arduino Mega 2560: receives light levels from music_light.py
// Each message is 4 bytes: 255, red, green, blue (colors are 0 to 254)

const int RED_PIN = 10;      // bass
const int GREEN_PIN = 11;   // mids
const int BLUE_PIN = 9;    // highs
const int BOARD_LED = 13;   // built-in LED follows the bass, for testing

// false: pin HIGH = light on (NPN transistor or N-channel MOSFET)
// true:  pin LOW = light on
const bool INVERT = false;

byte colors[3];
int position = -1;          // -1 = waiting for the 255 start byte
unsigned long lastMessage = 0;

void show(byte r, byte g, byte b) {
  analogWrite(RED_PIN, INVERT ? 255 - r : r);
  analogWrite(GREEN_PIN, INVERT ? 255 - g : g);
  analogWrite(BLUE_PIN, INVERT ? 255 - b : b);
  analogWrite(BOARD_LED, r);
}

void setup() {
  pinMode(RED_PIN, OUTPUT);
  pinMode(GREEN_PIN, OUTPUT);
  pinMode(BLUE_PIN, OUTPUT);
  pinMode(BOARD_LED, OUTPUT);
  show(0, 0, 0);
  Serial.begin(115200);
}

void loop() {
  while (Serial.available() > 0) {
    byte value = Serial.read();
    if (value == 255) {
      position = 0;
    } else if (position >= 0) {
      colors[position] = value;
      position++;
      if (position == 3) {
        show(colors[0], colors[1], colors[2]);
        lastMessage = millis();
        position = -1;
      }
    }
  }

  // Turn off if the laptop stops sending
  if (millis() - lastMessage > 1000) {
    show(0, 0, 0);
  }
}
