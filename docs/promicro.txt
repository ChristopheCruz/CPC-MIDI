/* ============================================================================
   CPC-MIDI v1.1 - le Pro Micro entre le module MIDI (6N138) et le CPC
   https://github.com/ChristopheCruz/CPC-MIDI (licence MIT)

   Il reçoit le MIDI du clavier avec une vraie liaison série, jette l'horloge
   et le time code, et renvoie les autres messages au CPC un par un, complets
   et espacés : le CPC a toujours fini de traiter un message quand le suivant
   arrive.  MIDITEST v1.1 les lit sur BUSY sans modification.

   Carte à choisir dans l'IDE Arduino : « Arduino Leonardo »
   (Pro Micro 5 V / 16 MHz, puce ATmega32U4).

   Branchement
     module VCC   <-  VCC
     module GND   --  GND  --  masse de la prise imprimante (19 à 26)
     module RX    ->  RXI (broche 0)            module TX : rien
     TXO (broche 1)  ->  470 ohms  ->  prise imprimante 11 (BUSY)
     prise imprimante 1 (STROBE)  ->  470 ohms  ->  broche 2 : pour plus tard

   Pour vérifier (alimenter le Pro Micro avant de lancer le test du CPC)
   - Sans clavier, il joue do mi sol toutes les 4 s : le test 4 (JOUER) de
     MIDITEST doit le faire entendre.  Au premier octet reçu, il s'arrête.
   - Voyant RX : message reçu du clavier.  Voyant TX : message envoyé au CPC.
   - Moniteur série de l'IDE : les messages reçus ; « t » rejoue do mi sol,
     « c » donne les compteurs.
   ========================================================================= */

// Rythme d'envoi, réglé sur le récepteur de MIDITEST v1.1.  Après le dernier
// octet reçu, le CPC attend 0,45 ms, traite (moins de 1 ms), puis écoute sans
// interruption pendant 7 ms.  Passé ce délai il va lire son clavier et peut
// manquer un début de message : on le réveille d'abord.
const unsigned long PAUSE   = 2000;     // µs : le CPC traite, ne rien envoyer
const unsigned long FENETRE = 6000;     // µs : au-delà, réveil avant le message
const unsigned long VEILLE  = 900000;   // µs : le CPC dessine peut-être son écran
const unsigned long DESSIN  = 5000;     // µs : le temps qu'il l'abandonne

// Réveil : un statut Note Off sans données.  Il est sans effet, et la ligne
// reste à 0 pendant 80 % de l'octet.  Un seul suffit d'habitude ; une série
// interrompt l'affichage en cours.
const byte REVEIL = 0x80;
const byte SERIE  = 12;

struct Message { byte statut, d1, d2; };       // (avant la première fonction)

unsigned long recus = 0, envoyes = 0, regroupes = 0, perdus = 0;
unsigned long horloge = 0, timecode = 0;

byte donnees(byte statut) {             // nombre d'octets de données
  byte type = statut & 0xF0;
  return (type == 0xC0 || type == 0xD0) ? 1 : 2;
}

// --- file d'attente ---------------------------------------------------------
const byte TAILLE = 128;
Message file[TAILLE];
byte tete = 0, nb = 0;

// Molettes, pédales progressives, pression : elles envoient jusqu'à 1000
// messages par seconde.  Si une valeur attend encore, la nouvelle la remplace.
bool memeReglage(const Message &a, const Message &b) {
  if (a.statut != b.statut) return false;
  switch (a.statut & 0xF0) {
    case 0xE0:                          // molette de hauteur
    case 0xD0: return true;             // pression du canal
    case 0xA0: return a.d1 == b.d1;     // pression d'une note
    case 0xB0:                          // contrôleurs progressifs, sauf banque
      return a.d1 == b.d1 && a.d1 < 64  //   et réglages RPN (l'ordre compte)
             && (a.d1 & 31) != 0 && (a.d1 & 31) != 6;
  }
  return false;                         // notes, programmes : jamais regroupés
}

void ranger(byte statut, byte d1, byte d2) {
  Message m = { statut, d1, d2 };
  for (byte i = 0; i < nb; i++) {
    Message &a = file[(tete + i) % TAILLE];
    if (memeReglage(a, m)) {
      a = m;
      regroupes++;
      return;
    }
  }
  if (nb == TAILLE) {
    perdus++;
    return;
  }
  file[(tete + nb) % TAILLE] = m;
  nb++;
}

// --- voyants de la carte (allumés à l'état bas) ------------------------------
unsigned long voyantRX = 0, voyantTX = 0;

void allumerRX() { RXLED1; voyantRX = millis(); }
void allumerTX() { TXLED1; voyantTX = millis(); }

void eteindre() {
  if (millis() - voyantRX > 40) RXLED0;
  if (millis() - voyantTX > 40) TXLED0;
}

// --- moniteur série (USB) ---------------------------------------------------
// Rien n'est écrit si le moniteur est fermé ou ne suit pas : jamais d'attente.
void montrer(byte statut, byte d1, byte d2) {
  static const char NOTES[] = "C C#D D#E F F#G G#A A#B ";
  if (!Serial.dtr() || Serial.availableForWrite() < 50) return;
  char ligne[48];
  byte type = statut & 0xF0, canal = (statut & 0x0F) + 1;
  if (type == 0x80 || type == 0x90) {
    const char *n = NOTES + 2 * (d1 % 12);
    snprintf_P(ligne, sizeof ligne, PSTR("%02X %02X %02X  %s %c%c%d vel %d canal %d"),
               statut, d1, d2, (type == 0x90 && d2) ? "NOTE ON " : "NOTE OFF",
               n[0], n[1], d1 / 12 - 1, d2, canal);
  } else {
    snprintf_P(ligne, sizeof ligne, PSTR("%02X %02X %02X  canal %d"), statut, d1, d2, canal);
  }
  Serial.println(ligne);
}

void compteurs() {
  Serial.print(F("recus "));
  Serial.print(recus);
  Serial.print(F(", envoyes "));
  Serial.print(envoyes);
  Serial.print(F(", regroupes "));
  Serial.print(regroupes);
  Serial.print(F(", perdus "));
  Serial.print(perdus);
  Serial.print(F(", jetes : horloge "));
  Serial.print(horloge);
  Serial.print(F(", time code "));
  Serial.println(timecode);
}

// --- réception : du module MIDI ---------------------------------------------
bool clavier = false;                   // un octet est déjà arrivé

void recevoir(byte statut, byte d1, byte d2) {
  recus++;
  allumerRX();
  ranger(statut, d1, d2);
  montrer(statut, d1, d2);
}

void lireOctet(byte o) {
  static byte statut = 0, d1 = 0, aSauter = 0;
  static bool attendD2 = false, sysex = false;

  clavier = true;
  if (o >= 0xF8) {                      // temps réel : peut tomber n'importe où,
    if (o == 0xF8) horloge++;           //   même au milieu d'un message
    return;
  }
  if (o >= 0x80) {                      // statut : un nouveau message commence
    attendD2 = false;
    aSauter = 0;
    sysex = (o == 0xF0);
    if (o < 0xF0) statut = o;
    if (o == 0xF1) timecode++;
    if (o == 0xF1 || o == 0xF3) aSauter = 1;
    if (o == 0xF2) aSauter = 2;
    return;
  }
  if (sysex) return;                    // donnée d'un SysEx : jetée
  if (aSauter) {                        // donnée d'un message système : jetée
    aSauter--;
    return;
  }
  if (!statut) return;                  // branché au milieu d'un message
  if (donnees(statut) == 1) {
    recevoir(statut, o, 0);
  } else if (!attendD2) {
    d1 = o;
    attendD2 = true;
  } else {
    attendD2 = false;                   // le statut reste valable pour la suite
    recevoir(statut, d1, o);            //   (statut implicite)
  }
}

// --- envoi : vers BUSY ------------------------------------------------------
unsigned long finEnvoi = 0;             // µs : fin du dernier octet
unsigned long pause = PAUSE;            // µs : à respecter ensuite

void ecrire(const byte *octets, byte n, unsigned long ensuite) {
  Serial1.write(octets, n);
  Serial1.flush();                      // attend la fin du dernier bit
  finEnvoi = micros();
  pause = ensuite;
}

void envoyer() {
  if (!nb) return;
  unsigned long silence = micros() - finEnvoi;
  if (silence < pause) return;
  if (silence > FENETRE) {              // réveil ; le message suivra la pause
    byte serie[SERIE];
    memset(serie, REVEIL, SERIE);
    if (silence > VEILLE) ecrire(serie, SERIE, DESSIN);
    else ecrire(serie, 1, PAUSE);
    return;
  }
  Message m = file[tete];
  tete = (tete + 1) % TAILLE;
  nb--;
  byte octets[3] = { m.statut, m.d1, m.d2 };    // toujours avec son statut
  ecrire(octets, 1 + donnees(m.statut), PAUSE);
  envoyes++;
  allumerTX();
}

// --- essai sans clavier : do mi sol -----------------------------------------
const byte ESSAI[] = { 60, 64, 67 };
byte etape = 0;                         // paire : note, impaire : relâchement,
unsigned long prochaine = 1000;         //   6 : fini ; prochaine étape en ms
bool demande = false;                   // « t » : même si le clavier est là

void jouerEssai() {
  if ((long)(millis() - prochaine) < 0) return;
  if (clavier && !demande && !(etape & 1)) etape = 6;
  if (etape == 6) {
    demande = false;
    if (clavier) return;
    etape = 0;
  }
  ranger(etape & 1 ? 0x80 : 0x90, ESSAI[etape / 2], 100);
  etape++;
  prochaine = millis() + (etape == 6 ? 2750 : 250);
}

void commandes() {                      // tapées dans le moniteur série
  if (!Serial.available()) return;
  char c = Serial.read();
  if (c == 'c') compteurs();
  if (c == 't') {
    demande = true;
    etape = 0;
    prochaine = millis();
  }
}

// ----------------------------------------------------------------------------
void setup() {
  Serial.begin(115200);
  pinMode(2, INPUT_PULLUP);             // STROBE du CPC, pour plus tard
  Serial1.begin(31250);
  pinMode(0, INPUT_PULLUP);             // si le module n'a pas de résistance de
}                                       //   rappel sur RX

void loop() {
  while (Serial1.available()) lireOctet(Serial1.read());
  jouerEssai();
  envoyer();
  eteindre();
  commandes();
}
