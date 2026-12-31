// Route c: what pib would have to carry to call a WebAssembly plugin, with wasm3.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "wasm3.h"
static const char *REQ = "{\"v\":1,\"event\":\"tool_call\",\"tool\":\"bash\",\"id\":\"call_01\",\"cwd\":\"/Users/someone/work/project\",\"session\":\"01a2b3c4\",\"args\":{\"command\":\"cd src && grep -rn 'fn main' . | head -20 && echo done\"}}";
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e6 + t.tv_nsec / 1e3; }
static int cmp(const void *a, const void *b) { double x = *(double *)a, y = *(double *)b; return x < y ? -1 : x > y; }
#define OK(r) do { M3Result e = (r); if (e) { M3ErrorInfo i; m3_GetErrorInfo(rt, &i); fprintf(stderr, "line %d: %s %s\n", __LINE__, e, i.message ? i.message : ""); return 1; } } while (0)
m3ApiRawFunction(nothing) { m3ApiReturnType(uint32_t) m3ApiReturn(0); }
int main(int argc, char **argv) {
  FILE *f = fopen(argv[1], "rb"); fseek(f, 0, SEEK_END); long n = ftell(f); rewind(f);
  unsigned char *b = malloc(n); fread(b, 1, n, f); fclose(f);
  double t0 = now();
  IM3Environment env = m3_NewEnvironment(); IM3Runtime rt = m3_NewRuntime(env, 256 * 1024, NULL); IM3Module mod; IM3Function call, alloc, ctors;
  OK(m3_ParseModule(env, &mod, b, n)); OK(m3_LoadModule(rt, mod));
  if (!m3_FindFunction(&ctors, rt, "__wasm_call_ctors")) m3_CallV(ctors);
  OK(m3_FindFunction(&alloc, rt, "blood_alloc")); OK(m3_FindFunction(&call, rt, "pib_plugin_call"));
  uint32_t in = 0, out = 0; OK(m3_CallV(alloc, 65536, 16)); m3_GetResultsV(alloc, &in); OK(m3_CallV(alloc, 65536, 16)); m3_GetResultsV(alloc, &out);
  double load = now() - t0; int rounds = 5000; double *took = malloc(rounds * sizeof(double)); uint64_t len = 0; size_t size;
  for (int i = 0; i < rounds; i++) { double t = now(); memcpy(m3_GetMemory(mod, &size, 0) + in, REQ, strlen(REQ));
    OK(m3_CallV(call, in, (uint32_t)strlen(REQ), out, 65536)); m3_GetResultsV(call, &len); took[i] = now() - t; }
  qsort(took, rounds, sizeof(double), cmp);
  printf("wasm3: load %.0f us, call median %.1f us, p95 %.1f us, answer %.*s, module %ld bytes, memory %zu KB\n", load, took[rounds / 2], took[(int)(rounds * .95)], (int)len, m3_GetMemory(mod, &size, 0) + out, n, size / 1024);
}
