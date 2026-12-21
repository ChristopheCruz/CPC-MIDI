// Le croquis du Pro Micro (promicro/promicro.ino, tel quel) sur PC, avec une
// horloge simulée.  Utilisé par tools/test_promicro.py.
//
//   entrée : R <us> <octet>   octet du clavier (instant du bit de start)
//            U <us> <car>     caractère tapé dans le moniteur série
//            F <us>           fin
//   sortie : <us> <octet>     octet envoyé vers BUSY (instant du bit de start)
//   erreur : ce que montre le moniteur série (option -m : moniteur ouvert)

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <utility>

typedef uint8_t byte;
#define F(x) x
#define PSTR(x) x
#define snprintf_P snprintf
#define INPUT_PULLUP 2
#define RXLED0 (void)0
#define RXLED1 (void)0
#define TXLED0 (void)0
#define TXLED1 (void)0

static double T = 0;                        // µs
static bool moniteurOuvert = false;
static const double BIT = 32, OCTET = 320;

static unsigned long micros() { T += 2; return (unsigned long)(T / 4) * 4; }
static unsigned long millis() { T += 1; return (unsigned long)(T / 1000); }
static void pinMode(int, int) {}

struct LiaisonMidi {                        // Serial1 : module et BUSY
  std::deque<std::pair<double, byte>> arrivees;
  std::deque<byte> tampon;
  double libre = 0;
  void begin(long) {}
  int available() {
    while (!arrivees.empty() && arrivees.front().first + 9.5 * BIT <= T) {
      if (tampon.size() < 63) tampon.push_back(arrivees.front().second);
      else fprintf(stderr, "DEBORDEMENT\n");
      arrivees.pop_front();
    }
    return tampon.size();
  }
  int read() { byte o = tampon.front(); tampon.pop_front(); return o; }
  void write(const byte *o, size_t n) {
    for (size_t i = 0; i < n; i++) {        // départ au top d'horloge suivant
      double t = T >= libre ? T + 2 + BIT * (rand() / (RAND_MAX + 1.0)) : libre;
      printf("%.1f %d\n", t, o[i]);
      libre = t + OCTET;
    }
  }
  void flush() { if (T < libre) T = libre; }
} Serial1;

struct Usb {                                // Serial : moniteur série
  std::deque<std::pair<double, char>> touches;
  void begin(long) {}
  bool dtr() { return moniteurOuvert; }
  int availableForWrite() { return 64; }
  int available() { return !touches.empty() && touches.front().first <= T; }
  int read() { char c = touches.front().second; touches.pop_front(); return c; }
  void print(const char *s) { T += 60; fputs(s, stderr); }
  void print(unsigned long v) { T += 60; fprintf(stderr, "%lu", v); }
  void println(const char *s) { print(s); print("\n"); }
  void println(unsigned long v) { print(v); print("\n"); }
} Serial;

#include "../promicro/promicro.ino"

int main(int argc, char **argv) {
  moniteurOuvert = argc > 1 && !strcmp(argv[1], "-m");
  char k, a[16];
  double t, fin = 0;
  while (scanf(" %c %lf", &k, &t) == 2) {
    if (k == 'F') { fin = t; break; }
    if (scanf("%15s", a) != 1) return 1;
    if (k == 'R') Serial1.arrivees.push_back({t, (byte)atoi(a)});
    if (k == 'U') Serial.touches.push_back({t, a[0]});
  }
  setup();
  while (T < fin) {
    T += 12;                                // durée d'un tour de boucle à vide
    loop();
  }
  return 0;
}
