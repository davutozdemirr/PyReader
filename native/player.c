/* PyReader Windows player. The Tk thread only publishes window geometry.
 * No Python callbacks, unbounded queues or per-frame heap allocations. */
#define WIN32_LEAN_AND_MEAN
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#include <windows.h>
#include <stdint.h>
#include <string.h>

#define API __declspec(dllexport)
#define BUFFER_SIZE (512u * 1024u)
#define FRAME_COUNT 1530
#define RING 8192
#define RATE 60

typedef struct {
    uint64_t offset;
    uint32_t length, crc;
} Frame;

typedef struct {
    HWND window;
    int width, height;
} Target;

typedef struct {
    int64_t tick;
    uint32_t frame, mask;
} Sample;

typedef struct {
    SRWLOCK lock;
    HANDLE stop, changed;
    Target slots[4];
    int64_t frequency, epoch, wave;
    uint32_t count;
    Sample samples[RING];
    uint32_t table[256];
    BYTE input[BUFFER_SIZE], pixels[BUFFER_SIZE];
} Player;

static int64_t ticks(void) {
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    return t.QuadPart;
}

/* The archive contains independent, raw LZ4 blocks. Validate both ends of
 * every copy and only draw fully decoded, size-matched frames. */
static int extend(const BYTE **cursor, const BYTE *limit, unsigned *length) {
    if (*length < 15) return 1;
    unsigned extra;
    do {
        if (*cursor == limit) return 0;
        extra = *(*cursor)++;
        *length += extra;
        if (*length > BUFFER_SIZE) return 0;
    } while (extra == 255);
    return 1;
}

API int decode(const BYTE *src, unsigned n, BYTE *out, unsigned capacity) {
    if (!n || !capacity || n > BUFFER_SIZE || capacity > BUFFER_SIZE) return 0;
    const BYTE *end = src + n;
    unsigned pos = 0;
    while (src < end) {
        BYTE tag = *src++;
        unsigned literal = tag >> 4;
        if (!extend(&src, end, &literal) || literal > (unsigned)(end-src)
            || literal > capacity-pos) return 0;
        memcpy(out+pos, src, literal);
        src += literal;
        pos += literal;
        if (src == end) return pos == capacity;
        if (end-src < 2) return 0;
        unsigned distance = src[0] + 256u*src[1];
        src += 2;
        if (!distance || distance > pos) return 0;
        unsigned match = tag & 15;
        if (!extend(&src, end, &match)) return 0;
        match += 4;
        if (match > capacity-pos) return 0;
        BYTE *dst = out + pos;
        if (distance >= match) memcpy(dst, dst-distance, match);
        else if (distance == 1) memset(dst, dst[-1], match);
        else {
            /* An overlapping match repeats its initial pattern. */
            unsigned ready = distance;
            memcpy(dst, dst-distance, ready);
            while (ready < match) {
                unsigned take = min(ready, match-ready);
                memcpy(dst+ready, dst, take);
                ready += take;
            }
        }
        pos += match;
    }
    return 0;
}

API Player *open_player(void) {
    Player *p = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof(*p));
    if (!p) return NULL;
    InitializeSRWLock(&p->lock);
    p->stop = CreateEventW(NULL, TRUE, FALSE, NULL);
    p->changed = CreateEventW(NULL, FALSE, FALSE, NULL);
    if (!p->stop || !p->changed) {
        if (p->stop) CloseHandle(p->stop);
        if (p->changed) CloseHandle(p->changed);
        HeapFree(GetProcessHeap(), 0, p);
        return NULL;
    }
    LARGE_INTEGER freq;
    QueryPerformanceFrequency(&freq);
    p->frequency = freq.QuadPart;
    p->epoch = ticks();
    for (unsigned i=0; i<256; ++i) {
        uint32_t v=i;
        for (int k=0; k<8; k++) v=(v>>1)^((v&1)?0xedb88320u:0);
        p->table[i]=v;
    }
    return p;
}

API void set_targets(Player *p, const Target *slots, int greet) {
    AcquireSRWLockExclusive(&p->lock);
    memcpy(p->slots, slots, sizeof(p->slots));
    if (greet) p->wave = ticks();
    ReleaseSRWLockExclusive(&p->lock);
    SetEvent(p->changed);
}

API void request_stop(Player *p) { SetEvent(p->stop); }

API void free_player(Player *p) {
    CloseHandle(p->changed);
    CloseHandle(p->stop);
    HeapFree(GetProcessHeap(), 0, p);
}

/* Used by the benchmark. Only successful presentations enter this ring. */
API unsigned samples(Player *p, Sample *result, int64_t *frequency) {
    AcquireSRWLockShared(&p->lock);
    unsigned n = min(p->count, RING);
    for (unsigned i=0; i<n; ++i) result[i] = p->samples[(p->count-n+i)%RING];
    *frequency = p->frequency;
    ReleaseSRWLockShared(&p->lock);
    return n;
}

static int read_frame(Player *p, HANDLE file, const Frame *fr, unsigned bytes) {
    if (!fr->length || fr->length > BUFFER_SIZE) return 0;
    LARGE_INTEGER at;
    at.QuadPart = fr->offset;
    DWORD n;
    if (!SetFilePointerEx(file, at, NULL, FILE_BEGIN)
        || !ReadFile(file, p->input, fr->length, &n, NULL) || n != fr->length) return 0;
    uint32_t crc = 0xffffffffu;
    for (unsigned i=0; i<n; ++i) crc = p->table[(crc^p->input[i])&255]^(crc>>8);
    return (crc^0xffffffffu) == fr->crc && decode(p->input,n,p->pixels,bytes);
}

static int paint(Player *p, const Target *slot, int w, int h) {
    HWND wnd=slot->window;
    DWORD pid=0;
    if (!GetWindowThreadProcessId(wnd, &pid) || pid != GetCurrentProcessId()) return 0;
    HDC dc=GetDC(wnd);
    if (!dc) return 0;
    BITMAPINFO bi={0};
    bi.bmiHeader.biSize=sizeof(BITMAPINFOHEADER);
    bi.bmiHeader.biWidth=w;
    bi.bmiHeader.biHeight=-h;
    bi.bmiHeader.biPlanes=1;
    bi.bmiHeader.biBitCount=32;
    if (w!=slot->width || h!=slot->height) {
        SetStretchBltMode(dc,HALFTONE);
        SetBrushOrgEx(dc,0,0,NULL);
    }
    int result = StretchDIBits(dc,0,0,slot->width,slot->height,0,0,w,h,
                               p->pixels,&bi,DIB_RGB_COLORS,SRCCOPY);
    ReleaseDC(wnd,dc);
    return result>0;
}

API int play(Player *p, const wchar_t *path, const Frame *frames) {
    HANDLE file=CreateFileW(path,GENERIC_READ,FILE_SHARE_READ,NULL,OPEN_EXISTING,
                            FILE_ATTRIBUTE_NORMAL,NULL);
    if (file==INVALID_HANDLE_VALUE) return 1;
    HANDLE timer=CreateWaitableTimerExW(NULL,NULL,2,TIMER_ALL_ACCESS);
    if (!timer) timer=CreateWaitableTimerW(NULL,FALSE,NULL);
    if (!timer) { CloseHandle(file); return 2; }

    /* Only the short, sleeping presentation thread gets a small priority boost. */
    SetThreadPriority(GetCurrentThread(),THREAD_PRIORITY_ABOVE_NORMAL);
    HANDLE events[]={p->stop,p->changed,timer};
    int64_t hz=p->frequency, epoch=p->epoch, next=0;
    int result=0, misses=0;
    while (WaitForSingleObject(p->stop,0)!=WAIT_OBJECT_0) {
        Target targets[4];
        AcquireSRWLockShared(&p->lock);
        memcpy(targets,p->slots,sizeof(targets));
        int64_t wave=p->wave;
        ReleaseSRWLockShared(&p->lock);
        if (!targets[0].window && !targets[1].window && !targets[2].window && !targets[3].window) {
            WaitForMultipleObjects(2,events,FALSE,INFINITE);
            next=0;
            continue;
        }
        int64_t now=ticks();
        int64_t deadline=epoch+(next*hz)/RATE;
        if (now<deadline) {
            LARGE_INTEGER due;
            due.QuadPart=-max(1LL,(deadline-now)*10000000LL/hz);
            if (!SetWaitableTimer(timer,&due,0,NULL,NULL,FALSE)) { result=3;break; }
            DWORD status=WaitForMultipleObjects(3,events,FALSE,INFINITE);
            if (status==WAIT_FAILED) {result=4; break;}
            if (status!=WAIT_OBJECT_0+2) continue;
            now=ticks();
        }
        int64_t current=max(next,(now-epoch)*RATE/hz);
        next=current+1;
        unsigned number=(unsigned)(current%360);
        unsigned face=number;
        if (wave) {
            int64_t age=current-(wave-epoch)*RATE/hz;
            if (age>=0) face=age<90 ? 1440+(unsigned)age : (unsigned)((age-90)%360);
        }
        unsigned mask=0;
        for (unsigned i=0; i<4; ++i) {
            if (!targets[i].window) continue;
            int w=i?110:360,h=i?110:272;
            unsigned index=i?360*i+number:face;
            if (index>=FRAME_COUNT || !read_frame(p,file,&frames[index],w*h*4)) {
                result=5;
                goto done;
            }
            if (paint(p,&targets[i],w,h)) mask|=1u<<i;
        }
        if (mask) {
            Sample sample={ticks(),face,mask};
            AcquireSRWLockExclusive(&p->lock);
            p->samples[p->count++%RING]=sample;
            ReleaseSRWLockExclusive(&p->lock);
            misses=0;
        } else if (++misses>15) { result=6;break; }
    }
done:
    CloseHandle(timer);
    CloseHandle(file);
    return result;
}
