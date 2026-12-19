#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>

#include "launcher_b64.h"

static int b64_dec(const char *src, unsigned char *dst, int cap)
{
    static const char tbl[] =
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    int bits = 0;
    unsigned acc = 0;
    int n = 0;
    const char *p;
    for (p = src; *p; p++) {
        const char *q;
        if (*p == '=' || *p == '\r' || *p == '\n' || *p == ' ')
            continue;
        q = strchr(tbl, *p);
        if (!q || (q - tbl) >= 64)
            return -1;
        acc = (acc << 6) | (unsigned)(q - tbl);
        bits += 6;
        if (bits >= 8) {
            bits -= 8;
            if (n >= cap)
                return -1;
            dst[n++] = (unsigned char)((acc >> bits) & 0xFF);
        }
    }
    return n;
}

int main(int argc, char **argv)
{
    char dir[MAX_PATH + 4];
    DWORD n = GetModuleFileNameA(NULL, dir, MAX_PATH);
    (void)argc; (void)argv;
    if (n > 0 && n < MAX_PATH) {
        char *slash = strrchr(dir, '\\');
        if (slash)
            *slash = '\0';
        SetEnvironmentVariableA("MANGA_EXE_DIR", dir);
    }

    {
        int cap = (int)strlen(PS_B64) * 3 / 4 + 8;
        unsigned char *buf;
        char tmp[MAX_PATH + 96];
        char tmpdir[MAX_PATH + 4];
        char *cmd;
        DWORD td, wr = 0;
        HANDLE h;
        int len, rc;

        buf = (unsigned char *)malloc((size_t)cap + 2);
        if (!buf) {
            fprintf(stderr, "[!] out of memory\n");
            return 1;
        }
        len = b64_dec(PS_B64, buf + 2, cap);
        if (len <= 0) {
            fprintf(stderr, "[!] bad embedded payload\n");
            free(buf);
            return 1;
        }
        buf[0] = 0xFF;
        buf[1] = 0xFE;

        td = GetTempPathA(MAX_PATH, tmpdir);
        if (td == 0 || td >= MAX_PATH)
            lstrcpynA(tmpdir, ".", (int)sizeof(tmpdir));
        snprintf(tmp, sizeof(tmp), "%sMangaTranslator-launcher.ps1", tmpdir);

        h = CreateFileA(tmp, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS,
                        FILE_ATTRIBUTE_NORMAL, NULL);
        if (h == INVALID_HANDLE_VALUE ||
            !WriteFile(h, buf, (DWORD)(len + 2), &wr, NULL) ||
            wr != (DWORD)(len + 2)) {
            fprintf(stderr, "[!] cannot write %s\n", tmp);
            if (h != INVALID_HANDLE_VALUE)
                CloseHandle(h);
            free(buf);
            return 1;
        }
        CloseHandle(h);
        free(buf);

        cmd = (char *)malloc(strlen(tmp) + 96);
        if (!cmd)
            return 1;
        snprintf(cmd, strlen(tmp) + 96,
                 "powershell.exe -NoProfile -ExecutionPolicy Bypass "
                 "-File \"%s\"",
                 tmp);
        rc = (int)system(cmd);
        free(cmd);
        if (rc != 0) {
            printf("[i] Press Enter to close...");
            fflush(stdout);
            getchar();
        }
        return rc == 0 ? 0 : 1;
    }
}
