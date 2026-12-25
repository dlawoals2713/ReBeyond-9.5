/*
 * Clean Qualcomm FastRPC fallback stub (libcdsprpc.so) for Exynos 9820 (beyondx).
 * Allows Samsung Language Core (com.samsung.android.offline.languagemodel) and
 * other S26U-targeted APKs declaring <uses-native-library android:name="libcdsprpc.so"/>
 * to install cleanly via PackageManager and fall back to CPU/OpenCL at runtime.
 */
#include <errno.h>
#include <stddef.h>
#include <stdint.h>

#define VIS __attribute__((visibility("default")))

VIS int remote_handle_open(const char *name, uint32_t *ph) {
    (void)name; if (ph) *ph = 0; return -ENOSYS;
}
VIS int remote_handle64_open(const char *name, uint64_t *ph) {
    (void)name; if (ph) *ph = 0; return -ENOSYS;
}
VIS int remote_handle_invoke(uint32_t h, uint32_t sc, void *pra) {
    (void)h; (void)sc; (void)pra; return -ENOSYS;
}
VIS int remote_handle64_invoke(uint64_t h, uint32_t sc, void *pra) {
    (void)h; (void)sc; (void)pra; return -ENOSYS;
}
VIS int remote_handle_invoke_async(uint32_t h, uint32_t desc, uint32_t sc, void *pra) {
    (void)h; (void)desc; (void)sc; (void)pra; return -ENOSYS;
}
VIS int remote_handle64_invoke_async(uint64_t h, uint32_t desc, uint32_t sc, void *pra) {
    (void)h; (void)desc; (void)sc; (void)pra; return -ENOSYS;
}
VIS int remote_handle_close(uint32_t h) { (void)h; return 0; }
VIS int remote_handle64_close(uint64_t h) { (void)h; return 0; }
VIS int remote_handle_control(uint32_t req, void *data, uint32_t datalen) {
    (void)req; (void)data; (void)datalen; return -ENOSYS;
}
VIS int remote_handle64_control(uint64_t h, uint32_t req, void *data, uint32_t datalen) {
    (void)h; (void)req; (void)data; (void)datalen; return -ENOSYS;
}
VIS int remote_session_control(uint32_t req, void *data, uint32_t datalen) {
    (void)req; (void)data; (void)datalen; return -ENOSYS;
}
VIS int remote_mmap(int fd, uint32_t flags, uint32_t vaddrin, int size, uint32_t *vaddrout) {
    (void)fd; (void)flags; (void)vaddrin; (void)size; if (vaddrout) *vaddrout = 0; return -ENOSYS;
}
VIS int remote_munmap(uint32_t vaddrout, int size) { (void)vaddrout; (void)size; return 0; }
VIS int remote_mmap64(int fd, uint32_t flags, uint64_t vaddrin, int64_t size, uint64_t *vaddrout) {
    (void)fd; (void)flags; (void)vaddrin; (void)size; if (vaddrout) *vaddrout = 0; return -ENOSYS;
}
VIS int remote_munmap64(uint64_t vaddrout, int64_t size) { (void)vaddrout; (void)size; return 0; }
VIS void remote_register_buf(void *buf, int size, int fd) { (void)buf; (void)size; (void)fd; }
VIS void remote_register_buf_attr(void *buf, int size, int fd, int attr) {
    (void)buf; (void)size; (void)fd; (void)attr;
}
VIS int remote_register_dma_handle(int fd, uint32_t len) { (void)fd; (void)len; return -ENOSYS; }
VIS int remote_register_dma_handle_attr(int fd, uint32_t len, uint32_t attr) {
    (void)fd; (void)len; (void)attr; return -ENOSYS;
}
VIS int fastrpc_mmap(int domain, int fd, void *addr, int offset, size_t length, int req) {
    (void)domain; (void)fd; (void)addr; (void)offset; (void)length; (void)req; return -ENOSYS;
}
VIS int fastrpc_munmap(int domain, int fd, void *addr, size_t length) {
    (void)domain; (void)fd; (void)addr; (void)length; return 0;
}
VIS void rpcmem_init(void) {}
VIS void rpcmem_deinit(void) {}
VIS void *rpcmem_alloc(int heapid, uint32_t flags, int size) {
    (void)heapid; (void)flags; (void)size; return NULL;
}
VIS void rpcmem_free(void *po) { (void)po; }
VIS int rpcmem_to_fd(void *po) { (void)po; return -1; }
VIS int fastrpc_async_get_status(uint64_t jobid, int timeout_us, int *result) {
    (void)jobid; (void)timeout_us; if (result) *result = -ENOSYS; return -ENOSYS;
}
VIS int fastrpc_release_async_job(uint64_t jobid) { (void)jobid; return 0; }
