/* Load on a Unix socket: CONNS connections, each sends the next message when it has the answers to the one before.
 * load SOCKET http PATH BODY CONNS SECONDS      JSON through hero_router; an answer without "result" is wrong
 * Each run of @ becomes random digits. Prints one line of JSON.
 * cc -O2 -pthread load.c -o load */
#define _GNU_SOURCE
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

static const char *sock; static char *tmpl; static size_t tmpl_len; static uint64_t from, until;
#define SLOTS 100000 /* of 1 us; the last one is all above */
typedef struct { uint64_t good, wrong, broken; uint32_t *us; unsigned seed; char sample[200]; char *buf; size_t cap; } Out;

static uint64_t now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000000ull + t.tv_nsec; }
static int dial(void) {
  struct sockaddr_un a = {.sun_family = AF_UNIX}; strncpy(a.sun_path, sock, sizeof a.sun_path - 1);
  struct timeval tv = {20, 0};
  int fd = socket(AF_UNIX, SOCK_STREAM, 0);
  setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
  if (connect(fd, (struct sockaddr *)&a, sizeof a)) { close(fd); return -1; }
  return fd;
}
/* Reads the answer: is it good, or -1 when there is none. */
static int answer(Out *o, int fd) {
  size_t have = 0;
  for (;;) {
    if (have + 1 >= o->cap) o->buf = realloc(o->buf, o->cap *= 2);
    ssize_t n = recv(fd, o->buf + have, o->cap - have - 1, 0);
    if (n <= 0) return -1;
    have += n; o->buf[have] = 0;
    char *end = strstr(o->buf, "\r\n\r\n"), *cl = end ? strcasestr(o->buf, "content-length:") : 0;
    if (!cl) continue;
    size_t body = end + 4 - o->buf, need = body + strtoul(cl + 15, 0, 10);
    if (have < need) continue;
    int good = memmem(o->buf + body, need - body, "\"result\":", 9) != 0;
    if (!good && !*o->sample) snprintf(o->sample, sizeof o->sample, "%s", o->buf + body);
    return good;
  }
}
static int ask(int fd, const char *m, size_t len) {
  for (size_t sent = 0; sent < len;) { ssize_t n = send(fd, m + sent, len - sent, MSG_NOSIGNAL); if (n <= 0) return 0; sent += n; }
  return 1;
}
static void *run(void *p) {
  Out *o = p; o->buf = malloc(o->cap = 65536); int fd = -1; size_t len = tmpl_len; char *m = malloc(len);
  while (now() < until) {
    if (fd < 0 && (fd = dial()) < 0) { o->broken++; usleep(1000); continue; }
    memcpy(m, tmpl, tmpl_len);
    for (size_t i = 0; i < len; i++) if (m[i] == '@') m[i] = '0' + rand_r(&o->seed) % 10;
    uint64_t t = now();
    int good = ask(fd, m, len) ? answer(o, fd) : -1;
    uint64_t d = now() - t;
    if (good < 0) { o->broken++; close(fd); fd = -1; continue; }
    if (t < from) continue; /* warming up */
    o->good += good; o->wrong += 1 - good;
    uint64_t us = d / 1000; o->us[us < SLOTS ? us : SLOTS - 1]++;
  }
  return 0;
}
int main(int c, char **v) {
  if (c < 7) return fprintf(stderr, "load SOCKET http PATH BODY CONNS SECONDS\n"), 2;
  sock = v[1]; int conns = atoi(v[5]); double secs = atof(v[6]);
  tmpl_len = asprintf(&tmpl, "POST %s HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: %zu\r\n\r\n%s", v[3], strlen(v[4]), v[4]);
  from = now() + 200000000ull; until = from + (uint64_t)(secs * 1e9);
  pthread_t *t = calloc(conns, sizeof *t); Out *o = calloc(conns, sizeof *o), all = {0}; all.us = calloc(SLOTS, 4);
  for (int i = 0; i < conns; i++) { o[i].us = calloc(SLOTS, 4); o[i].seed = 7919 * (i + 1); pthread_create(&t[i], 0, run, &o[i]); }
  const char *sample = "";
  for (int i = 0; i < conns; i++) {
    pthread_join(t[i], 0); all.good += o[i].good; all.wrong += o[i].wrong; all.broken += o[i].broken;
    if (*o[i].sample) sample = o[i].sample;
    for (int k = 0; k < SLOTS; k++) all.us[k] += o[i].us[k];
  }
  uint64_t n = 0, seen = 0; for (int k = 0; k < SLOTS; k++) n += all.us[k];
  double q[2] = {.5, .99}; int at_us[2] = {0};
  for (int j = 0, k = 0; j < 2; j++) { while (k < SLOTS - 1 && seen + all.us[k] < q[j] * n) seen += all.us[k++]; at_us[j] = k; }
  printf("{\"per_second\":%.0f,\"p50_us\":%d,\"p99_us\":%d,\"good\":%lu,\"wrong\":%lu,\"broken\":%lu}\n", all.good / secs, at_us[0], at_us[1], all.good, all.wrong, all.broken);
  if (*sample) fprintf(stderr, "wrong answer: %s\n", sample);
  return 0;
}
