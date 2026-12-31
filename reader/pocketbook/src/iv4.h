/* The part of the InkView API (PocketBook firmware 4.4 and later) that Stillpanel uses.
 * test/check_api.c compiles this together with the SDK header, so a wrong prototype fails the build. */
#ifndef IV4_H
#define IV4_H
#ifndef INKVIEW_H_CHECK
typedef struct ifont_s ifont;
typedef int (*iv_handler)(int type, int par1, int par2);
typedef void (*iv_timerproc)();

#define EVT_INIT 21
#define EVT_EXIT 22
#define EVT_SHOW 23
#define EVT_HIDE 24
#define EVT_KEYPRESS 25
#define EVT_POINTERUP 29
#define EVT_POINTERDOWN 30
#define EVT_FOREGROUND 151
#define EVT_BACKGROUND 152
#define KEY_MENU 0x17
#define KEY_PREV 0x18
#define KEY_NEXT 0x19
#define KEY_BACK 0x1b
#define ALIGN_CENTER 2
#define VALIGN_MIDDLE 32
#define NET_CONNECTED 0x0f00
#define NET_OK 0
#endif

void OpenScreen();
void InkViewMain(iv_handler h);
void CloseApp();
int ScreenWidth();
int ScreenHeight();
char *GetDeviceModel();
char *GetSoftwareVersion();
void ClearScreen();
void FillArea(int x, int y, int w, int h, int color);
void DrawPixel(int x, int y, int color);
ifont *OpenFont(const char *name, int size, int aa);
void CloseFont(ifont *font);
void SetFont(ifont *font, int color);
char *DrawTextRect(int x, int y, int w, int h, const char *s, int flags);
void FullUpdate();
void PartialUpdate(int x, int y, int w, int h);
void PartialUpdateBW(int x, int y, int w, int h);
void SetHardTimer(const char *name, iv_timerproc tproc, int ms);
void ClearTimer(iv_timerproc tproc);
void FlushEvents();
void SetPanelType(int type);
void iv_sleepmode(int on);
void SetAutoPowerOff(int en);
int GetBatteryPower();
int IsCharging();
int IsUSBconnected();
int QueryNetwork();
int NetConnect(const char *name);
int NetDisconnect();

/* Exported by the 4.4 library but missing from the header. Weak: the program starts without them too,
 * then "Lock device after" has to be switched off in the reader's settings. */
int WiFiPower(int on) __attribute__((weak));
int GetFrontlightState() __attribute__((weak));
void SetFrontlightState(int level) __attribute__((weak));    /* 0 to 100, -1 is off; the reader's settings stay as they are */
void iv_keylock_timer() __attribute__((weak));
#endif
