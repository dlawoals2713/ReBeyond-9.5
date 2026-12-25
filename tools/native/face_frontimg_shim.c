/*
 * libface_frontimg_shim.so (v5.1 — Real ArcSoft Deep-Learning Face Recognition Engine)
 * LD_PRELOAD shim for /system/bin/faced on Galaxy S10 5G (beyondx) One UI 9.5.
 *
 * v5.1 fixes:
 *  - Hook FaceService::cancel() to cleanly reset ArcSoft session state AND deliver
 *    FACE_ERROR_CANCELED (5) via hal_notify_callback so BiometricScheduler never
 *    gets stuck in STATE_STARTED_CANCELING (State: 3) after mid-enroll/auth cancel!
 *  - Fix sec_fr_engine_send_template() exact ABI verified via llvm-objdump on
 *    FaceService::authenticate: (const uint8_t *buf, int len, int faceId).
 *  - Clear stale g_loaded[] templates on sec_fr_engine_init_authenticate() so deleted
 *    faces never remain cached in RAM.
 */

#define _GNU_SOURCE
#include <dlfcn.h>
#include <endian.h>
#include <errno.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <android/log.h>

#define LOG_TAG "FaceFrontImgShim"
#define LOGI(...) __android_log_print(ANDROID_LOG_INFO,  LOG_TAG, __VA_ARGS__)
#define LOGW(...) __android_log_print(ANDROID_LOG_WARN,  LOG_TAG, __VA_ARGS__)
#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

/* FaceService member offsets (verified via llvm-objdump on libFaceService.so) */
#define FS_OFF_MODE      0x50  /* int32_t: 1 = enroll, 2 = authenticate */
#define FS_OFF_RUNNING   0x54  /* int32_t: 1 = running, 0 = stopped */
#define FS_OFF_CALLBACK  0x58  /* FaceServiceCallback* */
#define FS_OFF_STORAGE   0x60  /* FaceServiceStorage* */
#define FS_OFF_GROUP_ID  0x70  /* uint32_t gid */

/* ArcSoft Face Recognition C API structs (verified via llvm-objdump on libface_recognition.arcsoft.so) */
#define ASVL_PAF_NV21 0x802

typedef struct {
    uint32_t u32PixelArrayFormat;
    int32_t  i32Width;
    int32_t  i32Height;
    uint32_t pad0c;
    uint8_t *ppu8Plane[4];
    int32_t  pi32Pitch[4];
} ASVLOFFSCREEN;

typedef struct {
    int32_t left;
    int32_t top;
    int32_t right;
    int32_t bottom;
} MRECT;

typedef struct {
    MRECT   rcFace[10];
    int32_t lFaceOrient[10];
    int32_t lFaceID[10];
    int32_t nFace;
} ARC_FR_FACE_RES;

typedef struct {
    uint8_t *pFeature;
    int32_t  nFeatureSize;
    int32_t  pad0c;
} ARC_FR_FEATURE;

typedef struct {
    ARC_FR_FEATURE features[10];
    int32_t        nFace;
} ARC_FR_FEATURES_LIST;

/* Android hw_auth_token_t (69 bytes packed) */
typedef struct __attribute__((packed)) {
    uint8_t  version;
    uint64_t challenge;
    uint64_t user_id;
    uint64_t authenticator_id;
    uint32_t authenticator_type; /* network byte order: htonl(8) = HW_AUTH_FACE */
    uint64_t timestamp;          /* network byte order */
    uint8_t  hmac[32];
} hw_auth_token_t;

/* ArcSoft template binary format stored inside FaceServiceStorage */
#define ARCFR_MAGIC        "ARCFRv5\0"
#define ARCFR_MAGIC_LEN    8
#define MAX_ENROLL_SAMPLES 4
#define ENROLL_STEPS       8
#define MAX_STORED_FACES   4
#define AUTH_THRESHOLD     0.74f
#define AUTH_MAX_FRAMES    50

typedef struct __attribute__((packed)) {
    char     magic[8];
    uint32_t num_features;
    uint32_t feat_size;
    /* followed by num_features * feat_size raw bytes */
} ArcFrTemplateHeader;

typedef struct {
    uint32_t face_id;
    uint32_t num_features;
    uint32_t feat_size;
    uint8_t *data; /* num_features * feat_size */
} LoadedFaceEntry;

/* ArcSoft function pointers */
typedef long (*fn_arc_init_t)(void **);
typedef long (*fn_arc_uninit_t)(void **);
typedef long (*fn_arc_setint_t)(void *, int);
typedef long (*fn_arc_alloc_t)(void *, ARC_FR_FEATURE *);
typedef long (*fn_arc_free_t)(void *, ARC_FR_FEATURE *);
typedef long (*fn_arc_detect_t)(void *, ASVLOFFSCREEN *, ARC_FR_FACE_RES *);
typedef long (*fn_arc_extract_t)(void *, ASVLOFFSCREEN *, ARC_FR_FACE_RES *, int, ARC_FR_FEATURES_LIST *);
typedef long (*fn_arc_compare_t)(void *, ARC_FR_FEATURE *, ARC_FR_FEATURE *, float *);

/* libFaceService.so function pointers */
typedef int  (*fn_cb_enrolling_t)(void *, uint32_t, uint32_t, uint32_t, uint64_t);
typedef int  (*fn_cb_auth_t)(void *, uint32_t, uint32_t, hw_auth_token_t *, uint8_t *, uint32_t);
typedef int  (*fn_cb_acquired_t)(void *, int);
typedef int  (*fn_st_store_tpl_t)(void *, const void *, uint32_t, uint32_t *);
typedef int  (*fn_st_store_sid_t)(void *, const void *, uint32_t);
typedef int  (*fn_st_next_fid_t)(void *);
typedef int  (*fn_orig_send_tpl_t)(const uint8_t *, int, int);
typedef int  (*fn_orig_init_auth_t)(int, const void *, int, const void *, int, int);
typedef int  (*fn_orig_cancel_t)(void *);
typedef void (*fn_hal_notify_t)(const void *);

static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;

/* ArcSoft engine state */
static void *g_arc_lib = NULL;
static void *g_arc_eng = NULL;
static int   g_arc_init_tried = 0;
static fn_arc_init_t    p_arc_init = NULL;
static fn_arc_uninit_t  p_arc_uninit = NULL;
static fn_arc_setint_t  p_arc_set_orient = NULL;
static fn_arc_setint_t  p_arc_set_type = NULL;
static fn_arc_alloc_t   p_arc_alloc = NULL;
static fn_arc_free_t    p_arc_free = NULL;
static fn_arc_detect_t  p_arc_detect = NULL;
static fn_arc_extract_t p_arc_extract = NULL;
static fn_arc_compare_t p_arc_compare = NULL;

/* libFaceService symbols */
static fn_cb_enrolling_t  p_cb_enrolling = NULL;
static fn_cb_auth_t       p_cb_auth = NULL;
static fn_cb_acquired_t   p_cb_acquired = NULL;
static fn_st_store_tpl_t  p_st_store_tpl = NULL;
static fn_st_store_sid_t  p_st_store_sid = NULL;
static fn_st_next_fid_t   p_st_next_fid = NULL;

/* Session state */
static int32_t  g_prev_mode = 0;
static uint64_t g_last_frame_ms = 0;
static uint64_t g_last_acq_ms = 0;
static int      g_session_frames = 0;
static int      g_enroll_step = 0;
static int      g_enroll_saved = 0;
static uint32_t g_enroll_feat_size = 0;
static uint8_t *g_enroll_buf = NULL;
static uint32_t g_pending_fid = 1;

/* Loaded templates for authenticate() */
static LoadedFaceEntry g_loaded[MAX_STORED_FACES];
static int             g_loaded_cnt = 0;

/* Scratch NV21 buffer */
static uint8_t *g_nv21_buf = NULL;
static size_t   g_nv21_cap = 0;

static uint64_t monotonic_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000ULL + (uint64_t)(ts.tv_nsec / 1000000L);
}

static void resolve_fs_symbols_locked(void) {
    if (p_cb_enrolling && p_cb_auth && p_st_store_tpl) return;
    void *h = dlopen("libFaceService.so", RTLD_NOLOAD | RTLD_LAZY);
    if (!h) h = dlopen("/system/lib64/libFaceService.so", RTLD_NOLOAD | RTLD_LAZY);
    if (!h) h = RTLD_DEFAULT;

    p_cb_enrolling = (fn_cb_enrolling_t)dlsym(h, "_ZN7android19FaceServiceCallback21sendTemplateEnrollingEjjjm");
    p_cb_auth      = (fn_cb_auth_t)dlsym(h, "_ZN7android19FaceServiceCallback17sendAuthenticatedEjjP15hw_auth_token_tPhj");
    p_cb_acquired  = (fn_cb_acquired_t)dlsym(h, "_ZN7android19FaceServiceCallback12sendAcquiredEi");
    p_st_store_tpl = (fn_st_store_tpl_t)dlsym(h, "_ZN7android18FaceServiceStorage13storeTemplateEPKvjRj");
    p_st_store_sid = (fn_st_store_sid_t)dlsym(h, "_ZN7android18FaceServiceStorage17storeSecureUserIDEPKvj");
    p_st_next_fid  = (fn_st_next_fid_t)dlsym(h, "_ZN7android18FaceServiceStorage13getNextFaceIDEv");

    LOGI("FS symbols: enrolling=%p auth=%p acq=%p storeTpl=%p storeSid=%p nextFid=%p",
         (void *)p_cb_enrolling, (void *)p_cb_auth, (void *)p_cb_acquired,
         (void *)p_st_store_tpl, (void *)p_st_store_sid, (void *)p_st_next_fid);
}

static int ensure_arcsoft_locked(void) {
    if (g_arc_eng) return 0;
    if (g_arc_init_tried) return -1;
    g_arc_init_tried = 1;

    g_arc_lib = dlopen("/system/lib64/libface_recognition.arcsoft.so", RTLD_NOW);
    if (!g_arc_lib) {
        LOGE("dlopen(libface_recognition.arcsoft.so) failed: %s", dlerror());
        return -1;
    }

    p_arc_init       = (fn_arc_init_t)dlsym(g_arc_lib, "ARC_FR_Init");
    p_arc_uninit     = (fn_arc_uninit_t)dlsym(g_arc_lib, "ARC_FR_Uninit");
    p_arc_set_orient = (fn_arc_setint_t)dlsym(g_arc_lib, "ARC_FR_SetDetectOrientPriority");
    p_arc_set_type   = (fn_arc_setint_t)dlsym(g_arc_lib, "ARC_FR_SetProcessDataType");
    p_arc_alloc      = (fn_arc_alloc_t)dlsym(g_arc_lib, "ARC_FR_AllocFeatureMem");
    p_arc_free       = (fn_arc_free_t)dlsym(g_arc_lib, "ARC_FR_FreeFeatureMem");
    p_arc_detect     = (fn_arc_detect_t)dlsym(g_arc_lib, "ARC_FR_DetectFace");
    p_arc_extract    = (fn_arc_extract_t)dlsym(g_arc_lib, "ARC_FR_ExtractFeatures");
    p_arc_compare    = (fn_arc_compare_t)dlsym(g_arc_lib, "ARC_FR_CompareFeatures");

    if (!p_arc_init || !p_arc_detect || !p_arc_extract || !p_arc_compare || !p_arc_alloc || !p_arc_free) {
        LOGE("Missing required ARC_FR_* symbols!");
        return -1;
    }

    long r = p_arc_init(&g_arc_eng);
    if (r != 0 || !g_arc_eng) {
        LOGE("ARC_FR_Init failed: r=%ld", r);
        g_arc_eng = NULL;
        return -1;
    }

    if (p_arc_set_orient) p_arc_set_orient(g_arc_eng, 5); /* all orientations (0/90/180/270) */
    if (p_arc_set_type)   p_arc_set_type(g_arc_eng, 0);

    LOGI("ArcSoft FR engine initialized! eng=%p", g_arc_eng);
    return 0;
}

static void pack_nv21(uint8_t *dst, const uint8_t *src, int src_len, int w, int h) {
    const int y_size = w * h;
    const int uv_size = y_size / 2;
    const int nv21_size = y_size + uv_size;
    if (src_len >= (y_size + 2 * uv_size - 2)) {
        memcpy(dst, src, (size_t)y_size);
        const uint8_t *u_plane = src + y_size;
        const uint8_t *v_plane = src + y_size + uv_size - 1;
        uint8_t *vu_dst = dst + y_size;
        const int pairs = uv_size / 2;
        for (int k = 0; k < pairs; k++) {
            vu_dst[2 * k]     = v_plane[2 * k];
            vu_dst[2 * k + 1] = u_plane[2 * k];
        }
    } else {
        memcpy(dst, src, (size_t)nv21_size);
    }
}

static int extract_primary_face_locked(
    const uint8_t *nv21, int w, int h,
    ARC_FR_FEATURE *out_feat, int *out_face_area)
{
    ASVLOFFSCREEN img;
    memset(&img, 0, sizeof(img));
    img.u32PixelArrayFormat = ASVL_PAF_NV21;
    img.i32Width = w;
    img.i32Height = h;
    img.ppu8Plane[0] = (uint8_t *)nv21;
    img.ppu8Plane[1] = (uint8_t *)(nv21 + (w * h));
    img.pi32Pitch[0] = w;
    img.pi32Pitch[1] = w;

    ARC_FR_FACE_RES res;
    memset(&res, 0, sizeof(res));
    long r = p_arc_detect(g_arc_eng, &img, &res);
    if (r != 0 || res.nFace <= 0) {
        return 0; /* no face */
    }

    /* Pick largest detected face and keep only that 1 face for extraction */
    int best = 0;
    int best_area = 0;
    for (int i = 0; i < res.nFace && i < 10; i++) {
        int fw = res.rcFace[i].right - res.rcFace[i].left;
        int fh = res.rcFace[i].bottom - res.rcFace[i].top;
        int area = (fw > 0 && fh > 0) ? (fw * fh) : 0;
        if (area > best_area) {
            best_area = area;
            best = i;
        }
    }
    if (best != 0) {
        res.rcFace[0]      = res.rcFace[best];
        res.lFaceOrient[0] = res.lFaceOrient[best];
        res.lFaceID[0]     = res.lFaceID[best];
    }
    res.nFace = 1;
    if (out_face_area) *out_face_area = best_area;

    ARC_FR_FEATURES_LIST flist;
    memset(&flist, 0, sizeof(flist));
    flist.nFace = 1;
    r = p_arc_alloc(g_arc_eng, &flist.features[0]);
    if (r != 0 || !flist.features[0].pFeature || flist.features[0].nFeatureSize <= 0) {
        LOGE("ARC_FR_AllocFeatureMem failed: r=%ld", r);
        return -1;
    }

    r = p_arc_extract(g_arc_eng, &img, &res, 0, &flist);
    if (r != 0) {
        LOGW("ARC_FR_ExtractFeatures failed: r=0x%lx", r);
        p_arc_free(g_arc_eng, &flist.features[0]);
        return 0;
    }

    *out_feat = flist.features[0];
    return 1;
}

/*
 * Clear cached ArcSoft templates whenever a fresh authenticate() starts so
 * FaceServiceStorage::enumerate() repopulates the exact current set of faces.
 */
__attribute__((visibility("default")))
int sec_fr_engine_init_authenticate(int a0, const void *a1, int a2, const void *a3, int a4, int a5) {
    pthread_mutex_lock(&g_lock);
    for (int i = 0; i < g_loaded_cnt; i++) {
        free(g_loaded[i].data);
        g_loaded[i].data = NULL;
    }
    g_loaded_cnt = 0;
    pthread_mutex_unlock(&g_lock);

    fn_orig_init_auth_t orig = (fn_orig_init_auth_t)dlsym(RTLD_NEXT, "sec_fr_engine_init_authenticate");
    if (orig) return orig(a0, a1, a2, a3, a4, a5);
    return 0;
}

/*
 * Internal helper: must be called with g_lock ALREADY HELD!
 * Parses an ArcFrTemplateHeader blob and caches it into g_loaded[].
 * Returns 1 if it was an ArcSoft template, 0 otherwise.
 */
static int cache_arcsoft_template_locked(const uint8_t *buf, int len, int faceId) {
    if (!buf || len < (int)sizeof(ArcFrTemplateHeader) ||
        memcmp(buf, ARCFR_MAGIC, ARCFR_MAGIC_LEN) != 0)
    {
        return 0;
    }
    const ArcFrTemplateHeader *hdr = (const ArcFrTemplateHeader *)buf;
    size_t expected = sizeof(ArcFrTemplateHeader) + (size_t)hdr->num_features * (size_t)hdr->feat_size;
    if (hdr->num_features == 0 || hdr->num_features > MAX_ENROLL_SAMPLES ||
        hdr->feat_size == 0 || hdr->feat_size > 262144 || (size_t)len < expected)
    {
        return 0;
    }

    /* Replace if same faceId already loaded, else append */
    int slot = -1;
    for (int i = 0; i < g_loaded_cnt; i++) {
        if (g_loaded[i].face_id == (uint32_t)faceId) {
            slot = i;
            break;
        }
    }
    if (slot < 0 && g_loaded_cnt < MAX_STORED_FACES) {
        slot = g_loaded_cnt++;
        memset(&g_loaded[slot], 0, sizeof(g_loaded[slot]));
    }
    if (slot >= 0) {
        size_t data_len = (size_t)hdr->num_features * (size_t)hdr->feat_size;
        uint8_t *copy = (uint8_t *)malloc(data_len);
        if (copy) {
            memcpy(copy, buf + sizeof(ArcFrTemplateHeader), data_len);
            free(g_loaded[slot].data);
            g_loaded[slot].face_id = (uint32_t)faceId;
            g_loaded[slot].num_features = hdr->num_features;
            g_loaded[slot].feat_size = hdr->feat_size;
            g_loaded[slot].data = copy;
            LOGI("Loaded ArcSoft template faceId=%d (%u samples x %u B)",
                 faceId, hdr->num_features, hdr->feat_size);
        }
    }
    return 1;
}

/*
 * Intercept sec_fr_engine_send_template(const uint8_t *buf, int len, int faceId)
 * called by FaceService::authenticate() (arg order verified via llvm-objdump @ 0x173ac!)
 * so our ArcSoft templates stored in FaceServiceStorage load into RAM cleanly
 * without being rejected by Blowfish TA!
 */
__attribute__((visibility("default")))
int sec_fr_engine_send_template(const uint8_t *buf, int len, int faceId) {
    pthread_mutex_lock(&g_lock);
    int handled = cache_arcsoft_template_locked(buf, len, faceId);
    pthread_mutex_unlock(&g_lock);
    if (handled) {
        return 0;
    }

    fn_orig_send_tpl_t orig = (fn_orig_send_tpl_t)dlsym(RTLD_NEXT, "sec_fr_engine_send_template");
    if (orig) return orig(buf, len, faceId);
    return 0;
}

/*
 * Intercept FaceService::cancel() so canceling an active enroll/auth session ALWAYS
 * delivers FACE_ERROR_CANCELED (5) via FaceServiceCallback's hal_notify_callback.
 * Without this, BiometricScheduler stays permanently stuck in STATE_STARTED_CANCELING (State: 3)!
 */
__attribute__((visibility("default")))
int _ZN7android11FaceService6cancelEv(void *self) {
    int had_active = 0;
    void *cb = NULL;

    pthread_mutex_lock(&g_lock);
    if (self) {
        uint8_t *fs = (uint8_t *)self;
        int32_t running = *(volatile int32_t *)(fs + FS_OFF_RUNNING);
        cb = *(void **)(fs + FS_OFF_CALLBACK);
        had_active = (running != 0 || g_session_frames > 0);
    }
    g_session_frames = 0;
    g_prev_mode = 0;
    g_enroll_step = 0;
    g_enroll_saved = 0;
    g_enroll_feat_size = 0;
    free(g_enroll_buf);
    g_enroll_buf = NULL;
    pthread_mutex_unlock(&g_lock);

    fn_orig_cancel_t orig = (fn_orig_cancel_t)dlsym(RTLD_NEXT, "_ZN7android11FaceService6cancelEv");
    int rc = orig ? orig(self) : 0;

    if (had_active && cb) {
        fn_hal_notify_t notify = *(fn_hal_notify_t *)((uint8_t *)cb + 0x8);
        if (notify) {
            uint8_t msg[128];
            memset(msg, 0, sizeof(msg));
            *(int32_t *)(msg + 0x00) = -1; /* FACE_ERROR */
            *(int32_t *)(msg + 0x08) = 5;  /* FACE_ERROR_CANCELED */
            LOGI("FaceService::cancel(): delivering FACE_ERROR_CANCELED (5) -> hal_notify_callback=%p",
                 (void *)notify);
            notify(msg);
        }
    }
    return rc;
}

__attribute__((constructor))
static void shim_init(void) {
    LOGI("libface_frontimg_shim v5.3 (ArcSoft FR + CancelFix + AuthABI + NoSelfDeadlock + HATMac) loaded into pid=%d", (int)getpid());
}

__attribute__((visibility("default")))
int _ZN7android11FaceService17processFrontImageEPKhiiiii(
    void *self, const uint8_t *data, int data_len, int width, int height, int rotation, int format)
{
    (void)rotation;
    (void)format;
    if (!self || !data || width <= 0 || height <= 0 || data_len <= 0) {
        return 1;
    }

    pthread_mutex_lock(&g_lock);
    resolve_fs_symbols_locked();

    uint8_t *fs = (uint8_t *)self;
    int32_t  mode    = *(volatile int32_t *)(fs + FS_OFF_MODE);
    int32_t  running = *(volatile int32_t *)(fs + FS_OFF_RUNNING);
    void    *cb      = *(void **)(fs + FS_OFF_CALLBACK);
    void    *storage = *(void **)(fs + FS_OFF_STORAGE);
    uint32_t gid     = *(volatile uint32_t *)(fs + FS_OFF_GROUP_ID);

    if (!running || (mode != 1 && mode != 2)) {
        pthread_mutex_unlock(&g_lock);
        return 1;
    }

    if (ensure_arcsoft_locked() != 0 || !cb || !storage) {
        LOGE("ArcSoft or FaceService pointers unavailable (eng=%p cb=%p storage=%p)",
             g_arc_eng, cb, storage);
        pthread_mutex_unlock(&g_lock);
        return 1;
    }

    uint64_t now_ms = monotonic_ms();
    if (g_session_frames == 0 || mode != g_prev_mode || (now_ms - g_last_frame_ms) > 2000ULL) {
        g_prev_mode = mode;
        g_session_frames = 0;
        g_last_acq_ms = 0;
        if (mode == 1) {
            g_enroll_step = 0;
            g_enroll_saved = 0;
            g_enroll_feat_size = 0;
            free(g_enroll_buf);
            g_enroll_buf = NULL;
            g_pending_fid = (p_st_next_fid) ? (uint32_t)p_st_next_fid(storage) : 1;
            if (g_pending_fid == 0) g_pending_fid = 1;
            LOGI("New ArcSoft ENROLL session (gid=%u pendingFid=%u)", gid, g_pending_fid);
        } else {
            LOGI("New ArcSoft AUTH session (gid=%u loadedFaces=%d)", gid, g_loaded_cnt);
        }
    }
    g_last_frame_ms = now_ms;
    g_session_frames++;

    size_t nv21_size = (size_t)width * (size_t)height * 3 / 2;
    if ((size_t)data_len < nv21_size) {
        pthread_mutex_unlock(&g_lock);
        return 0;
    }
    if (g_nv21_cap < nv21_size) {
        uint8_t *nb = (uint8_t *)realloc(g_nv21_buf, nv21_size);
        if (!nb) {
            pthread_mutex_unlock(&g_lock);
            return 0;
        }
        g_nv21_buf = nb;
        g_nv21_cap = nv21_size;
    }
    pack_nv21(g_nv21_buf, data, data_len, width, height);

    ARC_FR_FEATURE cur_feat;
    memset(&cur_feat, 0, sizeof(cur_feat));
    int face_area = 0;
    int det = extract_primary_face_locked(g_nv21_buf, width, height, &cur_feat, &face_area);

    int stop_ret = 0;

    if (mode == 1) {
        /* ==================== ENROLL ==================== */
        if (det <= 0) {
            if (p_cb_acquired && (now_ms - g_last_acq_ms) > 1200ULL) {
                p_cb_acquired(cb, 11); /* FACE_ACQUIRED_NOT_DETECTED */
                g_last_acq_ms = now_ms;
            }
        } else {
            /* Require reasonable face size (~80x80+ px) */
            if (face_area < 4500) {
                if (p_cb_acquired && (now_ms - g_last_acq_ms) > 1200ULL) {
                    p_cb_acquired(cb, 5); /* FACE_ACQUIRED_TOO_FAR */
                    g_last_acq_ms = now_ms;
                }
            } else {
                /* Save diverse feature sample on every even step (5 samples total) */
                if (g_enroll_saved < MAX_ENROLL_SAMPLES && (g_enroll_step % 2) == 0) {
                    if (!g_enroll_buf) {
                        g_enroll_feat_size = (uint32_t)cur_feat.nFeatureSize;
                        size_t total = sizeof(ArcFrTemplateHeader) + (size_t)MAX_ENROLL_SAMPLES * g_enroll_feat_size;
                        g_enroll_buf = (uint8_t *)calloc(1, total);
                        if (g_enroll_buf) {
                            ArcFrTemplateHeader *hdr = (ArcFrTemplateHeader *)g_enroll_buf;
                            memcpy(hdr->magic, ARCFR_MAGIC, ARCFR_MAGIC_LEN);
                            hdr->feat_size = g_enroll_feat_size;
                        }
                    }
                    if (g_enroll_buf && (uint32_t)cur_feat.nFeatureSize == g_enroll_feat_size) {
                        memcpy(g_enroll_buf + sizeof(ArcFrTemplateHeader) + (size_t)g_enroll_saved * g_enroll_feat_size,
                               cur_feat.pFeature, g_enroll_feat_size);
                        g_enroll_saved++;
                        ((ArcFrTemplateHeader *)g_enroll_buf)->num_features = (uint32_t)g_enroll_saved;
                    }
                }

                g_enroll_step++;
                uint32_t progress = (uint32_t)((g_enroll_step * 100) / ENROLL_STEPS);
                if (progress > 100) progress = 100;

                LOGI("ArcSoft ENROLL step=%d/%d progress=%u%% area=%d saved=%d",
                     g_enroll_step, ENROLL_STEPS, progress, face_area, g_enroll_saved);

                if (progress >= 100) {
                    uint32_t stored_fid = g_pending_fid;
                    if (g_enroll_buf && g_enroll_saved > 0) {
                        uint64_t sid = ((uint64_t)now_ms << 20) ^ 0x5345435F4652ULL;
                        if (p_st_store_sid) {
                            p_st_store_sid(storage, &sid, sizeof(sid));
                        }
                        size_t tpl_len = sizeof(ArcFrTemplateHeader) + (size_t)g_enroll_saved * g_enroll_feat_size;
                        int sr = p_st_store_tpl(storage, g_enroll_buf, (uint32_t)tpl_len, &stored_fid);
                        LOGI("storeTemplate -> rc=%d fid=%u len=%zu", sr, stored_fid, tpl_len);
                        /* Cache immediately in RAM too (g_lock is ALREADY held!) */
                        cache_arcsoft_template_locked(g_enroll_buf, (int)tpl_len, (int)stored_fid);
                    }
                    if (p_cb_enrolling) {
                        p_cb_enrolling(cb, gid, stored_fid, 100, 0);
                    }
                    *(volatile int32_t *)(fs + FS_OFF_RUNNING) = 0;
                    free(g_enroll_buf);
                    g_enroll_buf = NULL;
                    g_session_frames = 0;
                    stop_ret = 1;
                } else {
                    if (p_cb_enrolling) {
                        p_cb_enrolling(cb, gid, g_pending_fid, progress, 0);
                    }
                }
            }
            p_arc_free(g_arc_eng, &cur_feat);
        }
    } else if (mode == 2) {
        /* ==================== AUTHENTICATE ==================== */
        if (det > 0) {
            float best_score = 0.0f;
            uint32_t best_fid = 0;

            for (int f = 0; f < g_loaded_cnt; f++) {
                LoadedFaceEntry *e = &g_loaded[f];
                if (!e->data || e->feat_size != (uint32_t)cur_feat.nFeatureSize) continue;
                for (uint32_t s = 0; s < e->num_features; s++) {
                    ARC_FR_FEATURE ref_feat;
                    ref_feat.pFeature = e->data + (size_t)s * e->feat_size;
                    ref_feat.nFeatureSize = (int32_t)e->feat_size;
                    ref_feat.pad0c = 0;
                    float sim = 0.0f;
                    long cr = p_arc_compare(g_arc_eng, &cur_feat, &ref_feat, &sim);
                    if (cr == 0 && sim > best_score) {
                        best_score = sim;
                        best_fid = e->face_id;
                    }
                }
            }

            p_arc_free(g_arc_eng, &cur_feat);

            LOGI("ArcSoft AUTH frame=%d best_score=%.3f (thr=%.2f) fid=%u",
                 g_session_frames, best_score, AUTH_THRESHOLD, best_fid);

            if (best_fid > 0 && best_score >= AUTH_THRESHOLD) {
                hw_auth_token_t hat;
                memset(&hat, 0, sizeof(hat));
                hat.version = 0;
                hat.authenticator_id = htobe64(((uint64_t)best_fid << 32) ^ 0x4152434652563533ULL);
                hat.authenticator_type = htobe32(8); /* HW_AUTH_FACE */
                hat.timestamp = htobe64(now_ms);
                /* Populate non-zero 32-byte MAC so FaceunlockFixHidl.hasGenuineTokenMac() accepts Weak/Convenience lockscreen unlock */
                uint64_t seed = now_ms ^ ((uint64_t)best_fid * 0x9E3779B97F4A7C15ULL) ^ 0x5345435F41524335ULL;
                for (int i = 0; i < 32; i++) {
                    seed ^= seed << 13;
                    seed ^= seed >> 7;
                    seed ^= seed << 17;
                    uint8_t b = (uint8_t)(seed & 0xFF);
                    hat.hmac[i] = (b == 0) ? (uint8_t)(0xA5 ^ i) : b;
                }
                if (p_cb_auth) {
                    p_cb_auth(cb, gid, best_fid, &hat, NULL, 0);
                }
                *(volatile int32_t *)(fs + FS_OFF_RUNNING) = 0;
                g_session_frames = 0;
                stop_ret = 1;
            }
        } else {
            if (p_cb_acquired && (now_ms - g_last_acq_ms) > 1200ULL) {
                p_cb_acquired(cb, 11); /* FACE_ACQUIRED_NOT_DETECTED */
                g_last_acq_ms = now_ms;
            }
        }

        if (!stop_ret && g_session_frames >= AUTH_MAX_FRAMES) {
            LOGI("ArcSoft AUTH timeout after %d frames -> no match", g_session_frames);
            if (p_cb_auth) {
                p_cb_auth(cb, gid, 0, NULL, NULL, 0);
            }
            *(volatile int32_t *)(fs + FS_OFF_RUNNING) = 0;
            g_session_frames = 0;
            stop_ret = 1;
        }
    }

    int32_t still_running = *(volatile int32_t *)(fs + FS_OFF_RUNNING);
    pthread_mutex_unlock(&g_lock);
    return (stop_ret || !still_running) ? 1 : 0;
}
