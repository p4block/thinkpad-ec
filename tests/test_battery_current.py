# SPDX-License-Identifier: WTFPL
"""Run the actual current transaction/cache with faults and two battery slots."""
from pathlib import Path
import subprocess
import tempfile
import unittest

class BatteryCurrent(unittest.TestCase):
    def test_transactions_and_cache(self):
        source = (Path(__file__).resolve().parents[1] / 'thinkpad_ec_hwmon.c').read_text()
        state = source[source.index('static struct {'):source.index('static const char * const raw_labels')]
        functions = source[source.index('static int battery_snapshot('):source.index('static int read_temp(')]
        code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <errno.h>
#include <string.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef int16_t s16;
#define EC_LOCK "test"
#define ACPI_FAILURE(x) (x)
#define pr_err_ratelimited(...) ((void)0)
#define msecs_to_jiffies(x) (x)
#define time_after_eq(a,b) ((long)((a)-(b)) >= 0)
static unsigned long jiffies;
static int cache_lock, locks, operation, fail_at, expected_slot, low_addr;
static u8 page;
static bool absent, lock_failure, bad_verify;
static void mutex_lock(int *p) { assert(!*p); *p=1; }
static void mutex_unlock(int *p) { assert(*p); *p=0; }
static int acpi_acquire_mutex(void *p, const char *s, int t) {
 if(lock_failure) return 1; locks++; return 0;
}
static void acpi_release_mutex(void *p, const char *s) { assert(locks==1); locks--; }
static int ec_write(int addr, u8 val) {
 assert(addr==0x81);
 if(++operation==fail_at) return -EIO;
 page=val; return 0;
}
static int ec_read(int addr, u8 *v) {
 if(++operation==fail_at) return -EIO;
 if(addr==0x81) { *v=page ^ (bad_verify && operation==3); return 0; }
 assert(page>>4==expected_slot);
 int word;
 if((addr&~1)==0xaa) { assert(!(page&1)); word=absent?0:12000; }
 else if((addr&~1)==0xa8) { assert(!(page&1)); word=expected_slot?123:-456; }
 else { assert((addr&~1)==0xa6 && (page&1)); word=expected_slot?789:-987; }
 if(!(addr&1)) { low_addr=addr; *v=word; }
 else { assert(low_addr==addr-1); low_addr=-1; *v=(u16)word>>8; }
 return 0;
}
''' + state + functions + r'''
static void reset(int fail) {
 page=0x60; operation=locks=cache_lock=0; fail_at=fail;
 low_addr=-1; absent=lock_failure=bad_verify=false;
 memset(batteries,0,sizeof(batteries));
 batteries[expected_slot].ma[0]=42;
}
int main(void) {
 for(expected_slot=0;expected_slot<2;expected_slot++) {
  reset(0); assert(!battery_snapshot(expected_slot));
  assert(page==0x60 && !locks);
  assert(batteries[expected_slot].ma[0]==(expected_slot?789:-987));
  assert(batteries[expected_slot].ma[1]==(expected_slot?123:-456));
  int total=operation;
  for(int fail=1;fail<=total;fail++) {
   reset(fail); assert(battery_snapshot(expected_slot)==-EIO);
   assert(!locks && batteries[expected_slot].ma[0]==42);
   if(fail!=total-1) assert(page==0x60);
  }
  reset(0); absent=true;
  assert(battery_snapshot(expected_slot)==-ENODATA && page==0x60 && !locks);
  reset(0); lock_failure=true;
  assert(battery_snapshot(expected_slot)==-EBUSY && !operation && !locks);
  reset(0); bad_verify=true;
  assert(battery_snapshot(expected_slot)==-EIO && page==0x60 && !locks);
 }
 expected_slot=0; reset(0); long value;
 assert(!read_battery(0,&value) && value==-987); int ops=operation;
 jiffies=99; assert(!read_battery(1,&value) && value==-456 && operation==ops);
 expected_slot=1; assert(!read_battery(2,&value) && value==789 && operation>ops);
 expected_slot=0; jiffies=100; absent=true;
 assert(read_battery(0,&value)==-ENODATA); ops=operation;
 absent=false; jiffies=199;
 assert(read_battery(1,&value)==-ENODATA && operation==ops);
 jiffies=200; assert(!read_battery(0,&value) && value==-987);
 assert(!locks && !cache_lock && page==0x60);
 return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            src, exe = Path(tmp)/'test.c', Path(tmp)/'test'
            src.write_text(code)
            subprocess.run(['cc', '-std=c11', str(src), '-o', str(exe)], check=True)
            subprocess.run([str(exe)], check=True)
