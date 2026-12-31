/* A stand-in for libinkview: keeps a picture of the screen, prints what is refreshed and plays the events listed in $PANEL_SCRIPT. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include "../src/iv4.h"

struct ifont_s { int size; };
static struct { char name[32]; iv_timerproc proc; } timers[8];
static iv_handler app;
static int usb, net = 1, connect_ok = 1, closing, lamp = 40, width = 758, height = 1024, calls;
static unsigned char *screen;

#define LOG(...) do { printf(__VA_ARGS__); putchar('\n'); fflush(stdout); } while (0)
static void bad(const char *what, int x, int y, int w, int h) { LOG("OUTSIDE %s %d %d %d %d", what, x, y, w, h); }

void OpenScreen() { if (getenv("PANEL_SIZE")) sscanf(getenv("PANEL_SIZE"), "%dx%d", &width, &height); screen = malloc(width * height); memset(screen, 255, width * height); }
int ScreenWidth() { return width; }
int ScreenHeight() { return height; }
char *GetDeviceModel() { return "Stub \"623\""; }
char *GetSoftwareVersion() { return "W623.4.4.614\n"; }
void ClearScreen() { memset(screen, 255, width * height); }
void FillArea(int x, int y, int w, int h, int c) { int i;
    if (x < 0 || y < 0 || w < 1 || h < 1 || x + w > width || y + h > height) { bad("FillArea", x, y, w, h); return; }
    calls++;
    for (i = y; i < y + h; i++) memset(screen + i * width + x, c & 255, w); }
void DrawPixel(int x, int y, int c) { if (x < 0 || y < 0 || x >= width || y >= height) { bad("DrawPixel", x, y, 1, 1); return; } calls++; screen[y * width + x] = c & 255; }
ifont *OpenFont(const char *n, int size, int aa) { ifont *f = calloc(1, sizeof *f); (void)aa; (void)n; f->size = size; return f; }
void CloseFont(ifont *f) { free(f); }
void SetFont(ifont *f, int c) { (void)f; (void)c; }
char *DrawTextRect(int x, int y, int w, int h, const char *s, int fl) {
    const char *p; (void)fl;
    if (x < 0 || y < 0 || x + w > width || y + h > height) bad("Text", x, y, w, h);
    printf("Text ");
    for (p = s; *p; p++) putchar(*p == '\n' ? ' ' : *p);
    LOG("%s", ""); return NULL; }
void FullUpdate() { LOG("FullUpdate (%d calls)", calls); calls = 0; }
void PartialUpdate(int x, int y, int w, int h) { LOG("PartialUpdate %d %d %d %d", x, y, w, h); calls = 0; }
void PartialUpdateBW(int x, int y, int w, int h) { LOG("PartialUpdateBW %d %d %d %d", x, y, w, h); calls = 0; }
void ClearTimer(iv_timerproc p) { int i;
    if (p == iv_keylock_timer) LOG("ClearTimer keylock");
    for (i = 0; i < 8; i++) if (timers[i].proc == p) timers[i].proc = NULL; }
void SetHardTimer(const char *n, iv_timerproc p, int ms) { int i; (void)ms;
    for (i = 0; i < 8; i++) if (timers[i].proc == p) timers[i].proc = NULL;
    for (i = 0; i < 8 && timers[i].proc; i++) ;
    snprintf(timers[i].name, sizeof timers[i].name, "%s", n); timers[i].proc = p; }
void FlushEvents() { LOG("FlushEvents"); }
void SetPanelType(int t) { LOG("SetPanelType %d", t); }
void iv_sleepmode(int on) { LOG("iv_sleepmode %d", on); }
void SetAutoPowerOff(int en) { LOG("SetAutoPowerOff %d", en); }
int GetBatteryPower() { return 87; }
int IsCharging() { return 1; }
int IsUSBconnected() { return usb; }
int QueryNetwork() { return net ? 0x0f02 : 2; }
int WiFiPower(int on) { LOG("WiFiPower %d", on); return 0; }
int NetDisconnect() { LOG("NetDisconnect"); net = 0; return 0; }
int NetConnect(const char *n) { LOG("NetConnect %s", n ? n : "(null)"); net = connect_ok; return connect_ok ? 0 : -11; }
void iv_keylock_timer() { }
int GetFrontlightState() { return lamp; }
void SetFrontlightState(int n) { lamp = n; LOG("Light %d", n); }
void CloseApp() { LOG("CloseApp"); closing = 1; }

static void save(const char *path) { FILE *f = fopen(path, "wb"); fprintf(f, "P5\n%d %d\n255\n", width, height); fwrite(screen, 1, width * height, f); fclose(f); }

void InkViewMain(iv_handler h)
{
    char line[400], path[300]; int x, y, i;
    FILE *f = fopen(getenv("PANEL_SCRIPT"), "r");
    app = h;
    h(EVT_INIT, 0, 0); h(EVT_SHOW, 0, 0);
    while (f && !closing && fgets(line, sizeof line, f)) {
        line[strcspn(line, "\n")] = 0;
        LOG("> %s", line);
        if (sscanf(line, "tap %d %d", &x, &y) == 2) { h(EVT_POINTERDOWN, x, y); h(EVT_POINTERUP, x, y); }
        else if (sscanf(line, "down %d %d", &x, &y) == 2) h(EVT_POINTERDOWN, x, y);
        else if (sscanf(line, "up %d %d", &x, &y) == 2) h(EVT_POINTERUP, x, y);
        else if (sscanf(line, "key %d", &x) == 1) h(EVT_KEYPRESS, x, 0);
        else if (sscanf(line, "net %d", &x) == 1) net = x;
        else if (sscanf(line, "usb %d", &x) == 1) usb = x;
        else if (sscanf(line, "connect %d", &x) == 1) connect_ok = x;
        else if (sscanf(line, "sleep %d", &x) == 1) usleep(x * 1000);
        else if (sscanf(line, "save %299s", path) == 1) save(path);
        else if (sscanf(line, "pump %d %d", &x, &y) == 2) {     /* x timer rounds, y ms apart */
            for (; x > 0 && !closing; x--) {
                for (i = 0; i < 8; i++) if (timers[i].proc && !strcmp(timers[i].name, "stillpanel")) {
                    iv_timerproc p = timers[i].proc; timers[i].proc = NULL; p(); break; }
                if (i == 8) { LOG("no timer"); break; }
                if (y) usleep(y * 1000); } }
        else if (!strcmp(line, "hide")) { h(EVT_HIDE, 0, 0); h(EVT_BACKGROUND, 0, 0); }
        else if (!strcmp(line, "show")) { h(EVT_FOREGROUND, 0, 0); h(EVT_SHOW, 0, 0); }
        else LOG("bad command");
    }
    if (f) fclose(f);
    h(EVT_EXIT, 0, 0);
    free(screen);
}
