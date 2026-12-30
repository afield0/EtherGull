// SPDX-License-Identifier: GPL-2.0-only
// Compare repeated page-cache copies of a mixed payload against a private copy.
#define _POSIX_C_SOURCE 200809L
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define SIZE (7*1024*1024)
static unsigned char original[SIZE], copy[SIZE];

int main(int argc, char **argv)
{
    struct stat st;
    if (argc!=2) return 2;
    int fd=open(argv[1],O_RDONLY);
    if (fd<0 || fstat(fd,&st) || !S_ISREG(st.st_mode) ||
        st.st_size<6000000 || st.st_size>SIZE) return 2;
    size_t n=st.st_size;
    if (read(fd,original,n)!=(ssize_t)n) return 2;
    unsigned long long errors=0;
    for (unsigned pass=0;pass<200;pass++) {
        memset(copy,0xff,SIZE);
        if (pread(fd,copy,n,0)!=(ssize_t)n) return 2;
        if (!memcmp(original,copy,n)) continue;
        // Count the failed comparison even if the reread succeeds.
        ++errors;
        if (errors<=5) {
            size_t i=0;
            while (i<n && original[i]==copy[i]) ++i;
            if (i<n)
                fprintf(stderr,"pass %u offset %zx expected %02x got %02x\n",
                        pass,i,original[i],copy[i]);
            else fprintf(stderr,"pass %u transient mismatch\n",pass);
        }
    }
    close(fd);
    printf("200 copies, %llu mismatches\n",errors);
    return errors!=0;
}
