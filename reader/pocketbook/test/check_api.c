#include <inkview.h>
#define INKVIEW_H_CHECK
#include "../src/iv4.h"
int check_api_ok = 1;
#if EVT_INIT != 21 || EVT_EXIT != 22 || EVT_SHOW != 23 || EVT_HIDE != 24 || EVT_KEYPRESS != 25 || \
    EVT_POINTERUP != 29 || EVT_POINTERDOWN != 30 || EVT_FOREGROUND != 151 || EVT_BACKGROUND != 152 || \
    KEY_MENU != 0x17 || KEY_PREV != 0x18 || KEY_NEXT != 0x19 || KEY_BACK != 0x1b || NET_CONNECTED != 0x0f00 || \
    ALIGN_CENTER != 2 || VALIGN_MIDDLE != 32 || NET_OK != 0
#error constants differ from the SDK header
#endif
