/* Stillpanel for PocketBook: shows the page that the Stillpanel integration of Home Assistant draws, and sends touches back.
 *
 * It asks one question at a time, POST /api/stillpanel/page (PROTOCOL.md): the answer comes when the page changed.
 * There is no Home Assistant token on the reader and nothing here knows about the house.
 */
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>
#include <zlib.h>
#include "iv4.h"

#ifndef DATA_DIR
#define DATA_DIR "/mnt/ext1/applications/stillpanel"
#endif
#define CONFIG_FILE DATA_DIR "/stillpanel.cfg"
#define LOG_FILE DATA_DIR "/log.dat"        /* .log and .txt appear among the books */
#define APP_VERSION "0.2.0"

enum {
    PUMP_MS = 250,             /* how often the open request is looked at */
    SEC = 1000 / PUMP_MS,      /* the times below are counted in pumps */
    MINUTE = 60 * SEC,         /* must stay below the shortest screen lock setting, 5 min */
    CONNECT_PUMPS = 4 * SEC,
    ANSWER_PUMPS = 35 * SEC,   /* the integration answers after 25 s at the latest */
    RETRY_PUMPS = 2 * SEC, RETRY_OFFLINE_PUMPS = 10 * SEC, REPLACED_PUMPS = 5 * SEC,
    WIFI_PUMPS = 10 * SEC, WIFI_SLOW_PUMPS = 5 * MINUTE,
    FAST_CONNECTS = 3,
    SILENT_MAX = 3,            /* so many questions without any sign of life in a row: the Wi-Fi hangs */
    RESTART_PUMPS = 2 * MINUTE, RESTART_MAX_PUMPS = 32 * MINUTE,
    PATIENCE_PUMPS = 30 * SEC, /* how long the last page stays, with a note, while nothing answers */
    TOUCH_PUMPS = 60 * SEC,    /* how long the light stays brighter after a touch */
    QUESTION_PUMPS = 30 * SEC,
    CONNECT_MS = 4000, TOUCH_MS = 8000, TOUCH_LEAST_MS = 2000,
    SLOW_MS = 900,
    LOG_MAX_BYTES = 64 * 1024,
    ANSWER_MAX = 3 * 1024 * 1024,
    SIDE_MAX = 4000,
    PLACES = 400, PARTS = 16, ID = 24,
    ALIKE = 40,                /* a difference of grey that is not worth a flash: the soft edge of a corner */
    INK = 0x000000, PAPER = 0xffffff
};

typedef struct { int x, y, w, h; } rect_t;
typedef struct { char id[ID]; rect_t at; int round, press; } place_t;

static int W, H;
static int port = 8123;
static struct in_addr host;
static char panel[40], key[120], config_error[200], model[40], firmware[40];

static unsigned char *page, *screen;    /* the page as Home Assistant drew it, and what is on the screen */
static int have, have_page;             /* the number of the page; whether there is one worth showing */
static place_t places[PLACES];
static int places_n;
static rect_t changed[PARTS + 1];       /* where page and screen may differ; the last one is a pressed button */
static int changed_n, clear_it;
static enum { NOTHING, PAGE, OFFLINE, CLOSING, SETTINGS } shown;
static char connecting[] = "Connecting...";
static const char *trouble = connecting;
static int visible, online = -1, closing_left, pumps, polls_ok, polls_failed;
static time_t lost_at;                  /* since when nothing answers, 0 when all is well */
static int note_shown;

/* ---------- log ---------- */

static void log_line(const char *text)
{
    struct stat st;
    time_t now = time(NULL);
    char stamp[32] = "";
    struct tm *tm = localtime(&now);
    FILE *f = fopen(LOG_FILE, stat(LOG_FILE, &st) == 0 && st.st_size > LOG_MAX_BYTES ? "w" : "a");

    if (!f)
        return;
    if (tm)
        strftime(stamp, sizeof stamp, "%Y-%m-%d %H:%M:%S", tm);
    fprintf(f, "%s %s\n", stamp, text);
    fclose(f);
}

/* ---------- settings ---------- */

static char *trim(char *s)
{
    char *e = s + strlen(s);
    while (e > s && strchr(" \t\r\n", e[-1]))
        *--e = 0;
    return s + strspn(s, " \t");
}

/* Copies letters and digits; anything else is not a key. */
static int plain(const char *s, char *out, size_t size)
{
    size_t n = strlen(s);
    if (!n || n >= size || strspn(s, "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789") != n)
        return 0;
    strcpy(out, s);
    return 1;
}

static void load_config(void)
{
    char line[512];
    int n = 0, have_host = 0;
    FILE *f = fopen(CONFIG_FILE, "r");

    if (!f) {
        snprintf(config_error, sizeof config_error, "Settings file is missing:\n%s", CONFIG_FILE);
        return;
    }
    while (!config_error[0] && fgets(line, sizeof line, f)) {
        char *name = line, *value;
        const char *bad = NULL;

        if (++n == 1 && strncmp(name, "\xef\xbb\xbf", 3) == 0)
            name += 3;
        name = trim(name);
        if (!*name || *name == '#')
            continue;
        value = strchr(name, '=');
        if (!value) {
            bad = "'=' is missing";
        } else {
            *value++ = 0;
            name = trim(name);
            value = trim(value);
            if (!strcmp(name, "host")) {
                have_host = inet_pton(AF_INET, value, &host) == 1;
                if (!have_host)
                    bad = "host must be an IP address";
            } else if (!strcmp(name, "port")) {
                port = atoi(value);
                if (port < 1 || port > 65535)
                    bad = "port is not valid";
            } else if (!strcmp(name, "panel")) {
                if (!plain(value, panel, sizeof panel))
                    bad = "panel is not valid";
            } else if (!strcmp(name, "key")) {
                if (!plain(value, key, sizeof key))
                    bad = "key is not valid";
            } else {
                bad = "unknown setting";
            }
        }
        if (bad)
            snprintf(config_error, sizeof config_error, "stillpanel.cfg, line %d:\n%s", n, bad);
    }
    fclose(f);
    if (!config_error[0] && (!have_host || !panel[0] || !key[0]))
        snprintf(config_error, sizeof config_error, "stillpanel.cfg: %s is missing", !have_host ? "host" : !panel[0] ? "panel" : "key");
}

/* ---------- network ---------- */

/* One request at a time: the long wait, or the touch that replaces it. */
static struct { int fd, sent, len, size, reached; char *buf; } req;       /* reached: something came back, even a refusal */

static int ms_since(const struct timeval *t)
{
    struct timeval now;
    gettimeofday(&now, NULL);
    return (now.tv_sec - t->tv_sec) * 1000 + (now.tv_usec - t->tv_usec) / 1000;
}

static int wait_fd(int fd, short events, int ms)
{
    struct pollfd p;
    int r;
    p.fd = fd;
    p.events = events;
    p.revents = 0;
    if (ms <= 0)
        return 0;
    do r = poll(&p, 1, ms); while (r < 0 && errno == EINTR);
    return r > 0;
}

static int start_request(void)
{
    struct sockaddr_in a;

    req.sent = req.len = req.reached = 0;
    req.fd = socket(AF_INET, SOCK_STREAM, 0);
    if (req.fd < 0)
        return 0;
    memset(&a, 0, sizeof a);
    a.sin_family = AF_INET;
    a.sin_port = htons(port);
    a.sin_addr = host;
    fcntl(req.fd, F_SETFL, O_NONBLOCK);
    return connect(req.fd, (struct sockaddr *)&a, sizeof a) == 0 || errno == EINPROGRESS;
}

static void end_request(void)
{
    if (req.fd >= 0)
        close(req.fd);
    req.fd = -1;
}

static int limit(int v, int low, int high)
{
    return v < low ? low : v > high ? high : v;
}

/* Call when the socket is writable. touch: the id of a place, or NULL to wait for a change. */
static int send_request(const char *touch)
{
    char body[700], out[1100];
    int err = 0, len;
    socklen_t size = sizeof err;

    if (getsockopt(req.fd, SOL_SOCKET, SO_ERROR, &err, &size) != 0 || err) {
        req.reached = err == ECONNREFUSED || err == ECONNRESET;
        return 0;
    }
    snprintf(body, sizeof body,
             "{\"panel\":\"%s\",\"key\":\"%s\",\"format\":\"frame\",\"app\":\"" APP_VERSION "\",\"model\":\"%s\",\"firmware\":\"%s\",\"width\":%d,\"height\":%d,"
             "\"battery\":%d,\"charging\":%s,\"have\":%d%s%s%s%s}",
             panel, key, model, firmware, W, H, limit(GetBatteryPower(), 0, 100), IsCharging() ? "true" : "false", have,
             touch ? ",\"touch\":\"" : "", touch ? touch : "", touch ? "\"" : "",
             lost_at && !touch ? ",\"now\":true" : "");
    len = snprintf(out, sizeof out,
                   "POST /api/stillpanel/page HTTP/1.1\r\nHost: %s:%d\r\nUser-Agent: Stillpanel\r\nContent-Type: application/json\r\n"
                   "Content-Length: %d\r\nConnection: close\r\n\r\n%s", inet_ntoa(host), port, (int)strlen(body), body);
    req.sent = len < (int)sizeof out && send(req.fd, out, len, MSG_NOSIGNAL) == len;
    return req.sent;
}

/* Reads what has arrived. 0: more to come, 1: the server closed the connection, -1: broken. */
static int read_answer(void)
{
    for (;;) {
        int n;
        if (req.size - req.len < 2048) {
            char *more = req.size < ANSWER_MAX ? realloc(req.buf, req.size + 128 * 1024) : NULL;
            if (!more)
                return -1;
            req.buf = more;
            req.size += 128 * 1024;
        }
        n = recv(req.fd, req.buf + req.len, req.size - 1 - req.len, 0);
        if (n < 0) {
            if (errno == EAGAIN || errno == EINTR)
                return 0;
            req.reached = errno == ECONNRESET;
            return -1;
        }
        req.reached = 1;
        req.buf[req.len += n] = 0;
        if (n == 0)
            return 1;
    }
}

/* ---------- light ---------- */

static int light_before, light_now, light_known, touch_left, light_plain = -1, light_touched = -1;

/* Gives the reader its own light back. */
static void leave_light(void)
{
    if (light_known)
        SetFrontlightState(light_before > 0 ? light_before : -1);
    light_known = 0;
}

/* Home Assistant says how bright the reader's own light is: now, and for a minute after a touch. -1: the reader decides. */
static void set_light(int again)
{
    int now = touch_left ? light_touched : light_plain;

    if (!SetFrontlightState || !visible)
        return;
    if (light_plain < 0) {
        leave_light();
        return;
    }
    if (light_known && now == light_now && !again)
        return;
    if (!light_known && GetFrontlightState)
        light_before = GetFrontlightState();
    light_known = 1;
    light_now = now;
    SetFrontlightState(now > 0 ? now : -1);
}

/* ---------- an answer ---------- */

static int on_screen(const rect_t *r)
{
    return r->x >= 0 && r->y >= 0 && r->w > 0 && r->h > 0 && r->x <= W - r->w && r->y <= H - r->h;
}

/* Unpacks one part into the page. */
static int unpack(const rect_t *r, char *data, int bytes)
{
    z_stream z;
    int y, ok = 1;

    memset(&z, 0, sizeof z);
    if (inflateInit(&z) != Z_OK)
        return 0;
    z.next_in = (Bytef *)data;
    z.avail_in = bytes;
    for (y = 0; y < r->h && ok; y++) {
        int code;
        z.next_out = page + (r->y + y) * W + r->x;
        z.avail_out = r->w;
        code = inflate(&z, Z_SYNC_FLUSH);
        ok = z.avail_out == 0 && (code == Z_OK || code == Z_STREAM_END);
    }
    inflateEnd(&z);
    return ok;
}

/* Takes the page out of a complete answer. Returns the HTTP status, or -1 when it cannot be read; *replaced is set when
 * another question took the place of this one. */
static int take_answer(int *replaced)
{
    static place_t new_places[PLACES];
    char *p = strstr(req.buf, "\r\n\r\n"), *next, *end = req.buf + req.len, *data;
    int status, seq = 0, full = 0, version = 0, listed = 0, n = 0, count = 0, i, sizes[PARTS];
    rect_t parts[PARTS];

    *replaced = 0;
    if (!p || sscanf(req.buf, "HTTP/1.%*d %d", &status) != 1)
        return -1;
    if (status != 200)
        return status;
    data = strstr(p + 4, "\n\n");
    if (!data)
        return -1;
    data[1] = 0;
    data += 2;
    for (p += 4; *p; p = next) {
        next = strchr(p, '\n');
        if (!next)
            return -1;
        *next++ = 0;
        if (sscanf(p, "stillpanel %d", &version) == 1 || sscanf(p, "seq %d", &seq) == 1)
            continue;
        if (sscanf(p, "light %d %d", &light_plain, &light_touched) == 2)
            continue;
        if (!strcmp(p, "refresh full"))
            full = 1;
        else if (!strcmp(p, "replaced"))
            *replaced = 1;
        else if (!strncmp(p, "areas ", 6))
            listed = 1;
        else if (!strncmp(p, "area ", 5)) {
            place_t a;
            if (sscanf(p, "area %23s %d %d %d %d %d %d", a.id, &a.at.x, &a.at.y, &a.at.w, &a.at.h, &a.round, &a.press) == 7 &&
                on_screen(&a.at) && strspn(a.id, "abcdefghijklmnopqrstuvwxyz0123456789") == strlen(a.id) && n < PLACES)
                new_places[n++] = a;
        } else if (!strncmp(p, "part ", 5)) {
            rect_t *r = &parts[count];
            if (count == PARTS || sscanf(p, "part %d %d %d %d %d", &r->x, &r->y, &r->w, &r->h, &sizes[count]) != 5 ||
                sizes[count] < 0 || sizes[count] > ANSWER_MAX)
                return -1;
            if (!on_screen(r))
                return !have && !r->x && !r->y && r->w > 0 && r->h > 0 ? -2 : -1;
            count++;
        }
    }
    if (version != 1)
        return -1;
    if (*replaced)
        return 200;
    /* A first page of another size would leave a part of the screen empty. */
    if (!have && (count != 1 || parts[0].x || parts[0].y || parts[0].w != W || parts[0].h != H))
        return -2;
    for (i = 0; i < count; i++) {
        if (end - data < sizes[i] || !unpack(&parts[i], data, sizes[i])) {
            have = have_page = 0;       /* a half page: ask for all of it */
            return -1;
        }
        data += sizes[i];
        if (changed_n < PARTS)
            changed[changed_n++] = parts[i];
        else
            clear_it = 1;
    }
    if (listed) {
        memcpy(places, new_places, n * sizeof *places);
        places_n = n;
    }
    clear_it |= full;
    have = seq;
    have_page = 1;
    return 200;
}

static int wifi_connected(void)
{
    return (QueryNetwork() & NET_CONNECTED) != 0;
}

/* The same two calls KOReader uses on these readers. NetConnect may show the system's own window. */
static int wifi_connect(void)
{
    if (WiFiPower)
        WiFiPower(1);
    return NetConnect(NULL) == NET_OK && wifi_connected();
}

/* For a Wi-Fi that calls itself connected while nothing gets through. */
static int wifi_restart(void)
{
    NetDisconnect();
    if (WiFiPower)
        WiFiPower(0);
    return wifi_connect();
}

/* ---------- drawing ---------- */

/* Draws a rectangle of the screen buffer. Equal rows are drawn as one. */
static void draw_rect(const rect_t *r)
{
    int y, high, x, n;

    for (y = 0; y < r->h; y += high) {
        const unsigned char *row = screen + (r->y + y) * W + r->x;
        for (high = 1; y + high < r->h && !memcmp(row, row + high * W, r->w); high++)
            ;
        for (x = 0; x < r->w; x += n) {
            for (n = 1; x + n < r->w && row[x + n] == row[x]; n++)
                ;
            if (n == 1 && high == 1)
                DrawPixel(r->x + x, r->y + y, row[x] * 0x010101);
            else
                FillArea(r->x + x, r->y + y, n, high, row[x] * 0x010101);
        }
    }
}

static int differ(const rect_t *r, rect_t *at)
{
    int x, y, x0 = W, x1 = -1, y0 = H, y1 = -1;

    for (y = r->y; y < r->y + r->h; y++)
        for (x = r->x; x < r->x + r->w; x++) {
            int d = page[y * W + x] - screen[y * W + x];
            if (d > ALIKE || d < -ALIKE) {
                if (x < x0)
                    x0 = x;
                if (x > x1)
                    x1 = x;
                if (y < y0)
                    y0 = y;
                y1 = y;
            }
        }
    if (x1 < 0)
        return 0;
    /* a little more, for the soft edges around it */
    at->x = limit(x0 - 2, 0, W);
    at->y = limit(y0 - 2, 0, H);
    at->w = limit(x1 + 3, 0, W) - at->x;
    at->h = limit(y1 + 3, 0, H) - at->y;
    return 1;
}

static void copy_rect(const rect_t *r)
{
    int y;
    for (y = r->y; y < r->y + r->h; y++)
        memcpy(screen + y * W + r->x, page + y * W + r->x, r->w);
}

static void words(int x, int y, int w, int h, int size, int bold, int color, const char *text)
{
    ifont *font = OpenFont(bold ? "LiberationSans-Bold" : "LiberationSans", size, 1);
    if (font) {
        SetFont(font, color);
        DrawTextRect(x, y, w, h, text, ALIGN_CENTER | VALIGN_MIDDLE);
        CloseFont(font);
    }
}

/* A strip over the top of the page says that it may be old. It is not in the screen buffer, so the page comes back from there. */
static void draw_note(const rect_t *r)
{
    char text[100];

    snprintf(text, sizeof text, "%s. Trying again\xe2\x80\xa6", trouble);
    FillArea(r->x, r->y, r->w, r->h, INK);
    words(r->x, r->y, r->w, r->h, r->h * 3 / 5, 1, PAPER, text);
}

static void show_page(int fresh)
{
    rect_t all, r, strip;
    int i, note = lost_at != 0;

    strip.x = strip.y = 0;
    strip.w = W;
    strip.h = (W < H ? W : H) / 19;        /* 5 mm on the 623 */

    all.x = all.y = 0;
    all.w = W;
    all.h = H;
    if (fresh || clear_it || shown != PAGE) {
        copy_rect(&all);
        draw_rect(&all);
        if (note)
            draw_note(&strip);
        FullUpdate();
        note_shown = note;
    } else {
        for (i = 0; i < changed_n; i++)
            if (differ(&changed[i], &r)) {
                copy_rect(&r);
                draw_rect(&r);
                PartialUpdate(r.x, r.y, r.w, r.h);
                if (r.y < strip.h)
                    note_shown &= !note;       /* drawn over: once more */
            }
        if (note != note_shown) {
            if (note) {
                draw_note(&strip);
            } else {
                copy_rect(&strip);
                draw_rect(&strip);
            }
            PartialUpdate(strip.x, strip.y, strip.w, strip.h);
            note_shown = note;
        }
    }
    changed_n = clear_it = 0;
    shown = PAGE;
}

/* A touched button turns black at once, in its own round shape: its edge black, the rest the other way round. */
static void press(const place_t *b)
{
    int x, y, edge = limit(W / 250, 2, 6), r = limit(b->round, 0, (b->at.w < b->at.h ? b->at.w : b->at.h) / 2);
    rect_t at = b->at;

    for (y = 0; y < at.h; y++)
        for (x = 0; x < at.w; x++) {
            unsigned char *s = screen + (at.y + y) * W + at.x + x;
            int dx = x < r ? r - x : x >= at.w - r ? x - (at.w - r - 1) : 0, dy = y < r ? r - y : y >= at.h - r ? y - (at.h - r - 1) : 0;
            int far = dx && dy ? dx * dx + dy * dy : 0;
            if (far > r * r)
                continue;
            if (x < edge || y < edge || x >= at.w - edge || y >= at.h - edge || (far && far > (r - edge) * (r - edge)))
                *s = 0;
            else
                *s = 255 - *s;
        }
    draw_rect(&at);
    PartialUpdateBW(at.x, at.y, at.w, at.h);
    changed[changed_n < PARTS ? changed_n++ : PARTS] = at;
}

/* ---------- the pages the app draws itself ---------- */

static rect_t question[2];      /* Cancel and Close */

static void own_page(int kind, int fresh)
{
    static char last[400];
    char clock[16] = "", date[40] = "", now_shown[400], *nl;
    int u = (W < H ? W : H) / 38, wide = W - 2 * u;        /* 20 pixels on the 623 */
    time_t now = time(NULL);
    struct tm *tm = localtime(&now);

    if (tm) {
        strftime(clock, sizeof clock, "%H:%M", tm);
        strftime(date, sizeof date, "%A, %B %d", tm);
    }
    snprintf(now_shown, sizeof now_shown, "%d %s %s %d %d", kind, kind == OFFLINE ? clock : "", kind == OFFLINE ? trouble : "",
             kind == OFFLINE ? GetBatteryPower() : 0, kind == OFFLINE ? IsCharging() : 0);
    if (!fresh && (int)shown == kind && !strcmp(now_shown, last))
        return;
    strcpy(last, now_shown);
    fresh |= (int)shown != kind;
    ClearScreen();
    if (kind == CLOSING) {
        int top = H / 2 - 9 * u, half = (wide - 3 * u) / 2;
        words(u, top, wide, 3 * u, 2 * u + u / 3, 1, INK, "Close Stillpanel?");
        words(u, top + 4 * u, wide, 5 * u, u + u / 2, 0, 0x444444, "The reader goes back to its own menu and will fall asleep as usual.");
        question[0].x = 2 * u;
        question[1].x = W - 2 * u - half;
        question[0].y = question[1].y = top + 11 * u;
        question[0].w = question[1].w = half;
        question[0].h = question[1].h = 6 * u;
        FillArea(question[0].x, question[0].y, half, 6 * u, INK);
        FillArea(question[0].x + 3, question[0].y + 3, half - 6, 6 * u - 6, PAPER);
        FillArea(question[1].x, question[1].y, half, 6 * u, INK);
        words(question[0].x, question[0].y, half, 6 * u, u + 4 * u / 5, 1, INK, "Cancel");
        words(question[1].x, question[1].y, half, 6 * u, u + 4 * u / 5, 1, PAPER, "Close");
    } else if (kind == SETTINGS) {
        char text[sizeof config_error];
        strcpy(text, config_error);
        nl = strchr(text, '\n');
        if (nl)
            *nl++ = 0;
        words(u, H / 2 - 7 * u, wide, 4 * u, u + 3 * u / 5, 1, INK, text);
        words(u, H / 2 - 2 * u, wide, 6 * u, u + 2 * u / 5, 0, INK, nl ? nl : "Copy the file of this reader from Home Assistant again.");
    } else {
        words(0, H / 5, W, 13 * u, 11 * u, 1, INK, clock);
        words(u, H / 5 + 15 * u, wide, 3 * u, 2 * u, 0, INK, date);
        words(u, H / 5 + 21 * u, wide, 5 * u, u + 7 * u / 10, 1, INK, trouble);
        snprintf(now_shown, sizeof now_shown, "Battery %d%%%s", GetBatteryPower(), IsCharging() ? ", charging" : "");
        words(u, H / 5 + 26 * u, wide, 3 * u, u + 2 * u / 5, 0, 0x444444, now_shown);
    }
    shown = kind;
    if (fresh)
        FullUpdate();
    else
        PartialUpdate(0, 0, W, H);
}

static void refresh(int fresh)
{
    if (!visible)
        return;
    if (closing_left)
        own_page(CLOSING, fresh);
    else if (config_error[0])
        own_page(SETTINGS, fresh);
    else if (have_page)
        show_page(fresh);
    else
        own_page(OFFLINE, fresh);
}

/* ---------- behaviour ---------- */

static int silent, restarts, restart_pause, lost_pumps;

static void log_battery(const char *text)
{
    char line[200];
    snprintf(line, sizeof line, "%s, battery=%d charging=%d", text, GetBatteryPower(), IsCharging());
    log_line(line);
}

static void keep_awake(int on)
{
    SetAutoPowerOff(!on);
    iv_sleepmode(!on);
    if (on && iv_keylock_timer)
        ClearTimer(iv_keylock_timer);
}

static const char *problem(int status)
{
    static char text[40];
    switch (status) {
    case -2: return "Stillpanel has another screen size saved. Open “Readers” in Home Assistant and use the new size.";
    case 401: case 410: return "This reader was removed in Home Assistant";
    case 403: return "Home Assistant answers only in the home network";
    case 404: case 503: return "Stillpanel is not running in Home Assistant";
    }
    if (status < 0)
        return "No connection to Home Assistant";
    snprintf(text, sizeof text, "Home Assistant: error %d", status);
    return text;
}

/* The question that is always open: the answer comes when something changes. */
static int live_age, live_pause, wifi_pause, wifi_fails;

static void live_stop(int pause)
{
    end_request();
    live_age = 0;
    live_pause = pause;
}

/* A question got no page. The last one stays for a while: many gaps are short. */
static void lost(int status)
{
    const char *why = problem(status);

    silent = status == -1 && !req.reached ? silent + 1 : 0;
    if (!lost_at || why != trouble)
        log_battery(why);
    trouble = why;
    if (!lost_at) {
        lost_at = time(NULL);
        lost_pumps = 0;
    }
    if (online == 1 && have_page && (status == -1 || status == 404 || status >= 500) && lost_pumps < PATIENCE_PUMPS)
        return;
    online = have = have_page = 0;       /* old states must not look like current ones */
    light_plain = light_touched = -1;
}

static void found(void)
{
    char line[80];

    if (lost_at) {
        snprintf(line, sizeof line, "online after %ld s, Wi-Fi restarts=%d", (long)(time(NULL) - lost_at), restarts);
        log_battery(line);
    } else if (online != 1) {
        log_battery("online");
    }
    online = 1;
    lost_at = 0;
    silent = restarts = 0;       /* restart_pause goes on: a weak Wi-Fi must not empty the battery */
}

static void live_failed(int status)
{
    polls_failed++;
    lost(status);
    live_stop(online == 1 ? RETRY_PUMPS : RETRY_OFFLINE_PUMPS);
}

static void live_pump(void)
{
    int r, replaced;

    if (req.fd < 0) {
        if (live_pause > 0)
            live_pause--;
        else if (!start_request())
            live_failed(-1);
        return;
    }
    live_age++;
    if (!wait_fd(req.fd, req.sent ? POLLIN : POLLOUT, 1)) {
        if (live_age > (req.sent ? ANSWER_PUMPS : CONNECT_PUMPS))
            live_failed(-1);
        return;
    }
    if (!req.sent) {
        if (!send_request(NULL))
            live_failed(-1);
        return;
    }
    r = read_answer();
    if (r == 0)
        return;
    r = r < 0 ? -1 : take_answer(&replaced);
    if (r != 200) {
        live_failed(r);
        return;
    }
    polls_ok++;
    found();
    live_stop(replaced ? REPLACED_PUMPS : 0);
}

/* Sends a touch and shows the answer. */
static void touched(const place_t *at)
{
    char line[120], id[ID];
    struct timeval begin, asked;
    int done = -1, status, replaced = 0, tries, sent = 0;

    strcpy(id, at->id);
    if (at->press)
        press(at);
    gettimeofday(&begin, NULL);
    /* A touch that never left is tried once more. One that left is not: it may have switched something. */
    for (tries = 0; tries < 2 && !sent; tries++) {
        live_stop(0);       /* its answer could be older than ours */
        sent = start_request() && wait_fd(req.fd, POLLOUT, limit(TOUCH_MS - ms_since(&begin), 1, CONNECT_MS)) && send_request(id);
        if (req.reached)
            break;
    }
    if (sent) {
        int most = limit(TOUCH_MS - ms_since(&begin), TOUCH_LEAST_MS, TOUCH_MS);
        gettimeofday(&asked, NULL);
        while (wait_fd(req.fd, POLLIN, limit(most - ms_since(&asked), 0, most)) && (done = read_answer()) == 0)
            ;
    }
    status = done == 1 ? take_answer(&replaced) : -1;
    end_request();
    snprintf(line, sizeof line, "touch: %s, %d ms", status == 200 ? "ok" : problem(status), ms_since(&begin));
    log_line(line);
    if (status == 200)
        found();
    else
        lost(status);
    set_light(0);
    refresh(0);
    if (ms_since(&begin) > SLOW_MS)
        FlushEvents();      /* touches made while waiting must not fire now; quick PIN digits may */
}

/* Tells the log about the cable: what the reader did last when it was plugged in. */
static void note_cable(void)
{
    static int before = -1;
    char line[60];
    int now = (IsUSBconnected() != 0) * 2 + (IsCharging() != 0);

    if (now != before) {
        snprintf(line, sizeof line, "cable: usb=%d charging=%d", now / 2, now % 2);
        log_line(line);
    }
    before = now;
}

static void pump(void)
{
    char line[120];
    int fresh = 0;

    if (!visible)
        return;
    note_cable();
    if (!config_error[0]) {
        if (wifi_pause > 0)
            wifi_pause--;
        if (!wifi_connected() && !wifi_pause) {
            int ok = wifi_connect();
            log_line(ok ? "wifi connected" : "wifi connect failed");
            wifi_fails = ok ? 0 : wifi_fails + 1;
            silent = 0;
            wifi_pause = wifi_fails < FAST_CONNECTS ? WIFI_PUMPS : WIFI_SLOW_PUMPS;
            live_stop(0);
            fresh = 1;     /* the system may have drawn over the page */
            if (!visible)
                return;
        }
        live_pump();
        lost_pumps += lost_at != 0;
        if (restart_pause > 0)
            restart_pause--;
        if (silent >= SILENT_MAX && !restart_pause && wifi_connected()) {
            refresh(0);
            log_battery("Wi-Fi hangs, restarting it");
            log_line(wifi_restart() ? "wifi connected" : "wifi connect failed");
            restart_pause = limit(RESTART_PUMPS << limit(restarts++, 0, 8), 0, RESTART_MAX_PUMPS);      /* Home Assistant itself may be off */
            silent = 0;
            live_stop(0);
            fresh = 1;
            if (!visible)
                return;
        }
    }
    if (closing_left)
        closing_left--;
    if (touch_left)
        touch_left--;
    if (++pumps % MINUTE == 0)
        keep_awake(1);
    set_light(pumps % (60 * MINUTE) == 0);      /* now and then again: the system may have changed it */
    if (pumps % (60 * MINUTE) == 0) {
        snprintf(line, sizeof line, "hour: ok=%d failed=%d battery=%d charging=%d", polls_ok, polls_failed, GetBatteryPower(), IsCharging());
        log_line(line);
        polls_ok = polls_failed = 0;
        fresh |= !have_page;     /* clears ghosting; for a page Home Assistant says when */
    }
    refresh(fresh);
    SetHardTimer("stillpanel", pump, PUMP_MS);
}

static int within(const rect_t *r, int x, int y)
{
    return x >= r->x && x < r->x + r->w && y >= r->y && y < r->y + r->h;
}

/* The place under the finger: the last one lies on top. */
static place_t *place(int x, int y)
{
    int i;
    if (shown != PAGE)
        return NULL;
    for (i = places_n - 1; i >= 0; i--)
        if (within(&places[i].at, x, y))
            return &places[i];
    return NULL;
}

static void activate(void)
{
    if (visible)
        return;
    visible = 1;
    if (access(CONFIG_FILE, R_OK) == 0) {      /* a new package brings a new key */
        config_error[0] = 0;
        load_config();
    }
    keep_awake(1);
    SetHardTimer("stillpanel", pump, PUMP_MS);
}

static void hide(void)
{
    if (!visible)
        return;
    closing_left = touch_left = 0;
    ClearTimer(pump);
    live_stop(0);
    leave_light();
    visible = 0;
    shown = NOTHING;
    have = have_page = changed_n = 0;        /* the page would be old when the app is back */
    trouble = connecting;
    online = -1;
    lost_at = silent = restarts = note_shown = 0;
    keep_awake(0);
}

/* Copies what the reader says about itself, without anything that could break the question. */
static void copy_name(char *to, size_t size, const char *from)
{
    size_t n = 0;

    for (; from && *from && n < size - 1; from++)
        if ((*from >= 'a' && *from <= 'z') || (*from >= 'A' && *from <= 'Z') || (*from >= '0' && *from <= '9') || strchr(" -.()", *from))
            to[n++] = *from;
    to[n] = 0;
}

static void start(void)
{
    SetPanelType(0);
    W = limit(ScreenWidth(), 1, SIDE_MAX);
    H = limit(ScreenHeight(), 1, SIDE_MAX);
    page = malloc(W * H);
    screen = malloc(W * H);
    if (!page || !screen) {
        log_line("no memory");
        exit(1);
    }
    memset(page, 255, W * H);
    memset(screen, 255, W * H);
    copy_name(model, sizeof model, GetDeviceModel());
    copy_name(firmware, sizeof firmware, GetSoftwareVersion());
    req.fd = -1;
    load_config();
    log_battery(config_error[0] ? "start " APP_VERSION ": the settings are wrong" : "start " APP_VERSION);
}

static int handler(int type, int a, int b)
{
    static char down[ID];
    place_t *at;

    switch (type) {
    case EVT_INIT:
        start();
        break;
    case EVT_FOREGROUND:
        activate();
        break;
    case EVT_SHOW:
        activate();
        refresh(1);
        break;
    case EVT_HIDE:
    case EVT_BACKGROUND:
        down[0] = 0;
        hide();
        break;
    case EVT_POINTERDOWN:
        touch_left = TOUCH_PUMPS;
        set_light(0);
        at = place(a, b);
        strcpy(down, at ? at->id : "");
        return 1;
    case EVT_POINTERUP:
        if (shown == CLOSING) {
            if (within(&question[1], a, b)) {
                CloseApp();
                return 1;
            }
            closing_left = 0;
            refresh(0);
        } else if (shown == SETTINGS) {
            closing_left = QUESTION_PUMPS;
            refresh(0);
        } else {
            at = place(a, b);
            if (at && down[0] && !strcmp(down, at->id))
                touched(at);
        }
        down[0] = 0;
        return 1;
    case EVT_KEYPRESS:
        if (a == KEY_MENU || a == KEY_BACK) {
            closing_left = closing_left ? 0 : QUESTION_PUMPS;
            refresh(0);
            return 1;
        }
        if (a == KEY_PREV || a == KEY_NEXT) {
            closing_left = 0;
            refresh(1);
            return 1;
        }
        break;
    case EVT_EXIT:
        hide();
        log_line("exit");
        break;
    }
    return 0;
}

int main(void)
{
    signal(SIGPIPE, SIG_IGN);
    OpenScreen();
    InkViewMain(handler);
    return 0;
}
