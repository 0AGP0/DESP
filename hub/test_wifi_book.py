#!/usr/bin/env python3
"""wifi_book.h host derlemesi: kayıt, sıra, dolaşma, kesinti kararı, sunucu yanıtı."""
from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEADER = ROOT / "include" / "wifi_book.h"

HARNESS = r"""
#include "wifi_book.h"
#include <stdio.h>
#include <stdlib.h>

static int fails = 0;
#define CHECK(cond) do { if (!(cond)) { fprintf(stderr, "FAIL %s:%d %s\n", __FILE__, __LINE__, #cond); fails++; } } while (0)

int main() {
  using namespace wifibook;

  Book b;
  b.clear();
  CHECK(b.sane());
  CHECK(b.promote("ev", "12345678"));
  CHECK(b.count == 1);
  CHECK(!b.promote("ev", "12345678"));
  CHECK(b.promote("ofis", "abcdefgh"));
  CHECK(b.count == 2);
  CHECK(!strcmp(b.nets[0].ssid, "ofis"));
  CHECK(b.find("ev") == 1);
  CHECK(b.promote("ev", "12345678"));
  CHECK(!strcmp(b.nets[0].ssid, "ev"));
  CHECK(b.promote("kafe", "x"));
  CHECK(b.promote("otel", "y"));
  CHECK(b.count == 4);
  CHECK(b.promote("yeni", "z"));
  CHECK(b.count == 4);
  CHECK(b.find("ofis") < 0);
  CHECK(!strcmp(b.nets[0].ssid, "yeni"));
  CHECK(b.promote("ev", "yenisifre"));
  CHECK(!strcmp(b.nets[0].pass, "yenisifre"));
  CHECK(b.find("ev") == 0);

  Book bad;
  bad.clear();
  bad.count = 9;
  CHECK(!bad.sane());

  int rssi[4] = {kUnseen, -70, -40, -80};
  int out[4];
  CHECK(order(rssi, 4, 0, out) == 3);
  CHECK(out[0] == 2 && out[1] == 1 && out[2] == 3);
  CHECK(order(rssi, 4, 1 << 2, out) == 2);
  CHECK(out[0] == 1);

  Roam r;
  r.reset();
  CHECK(!r.pending());
  r.plan(rssi, 4, 2);
  CHECK(r.pending());
  CHECK(r.next() == 1);
  CHECK(r.next() == 3);
  CHECK(r.next() == 2);
  CHECK(r.next() == -1);

  int none[2] = {kUnseen, kUnseen};
  r.reset();
  r.plan(none, 2, -1);
  int first = r.next();
  CHECK(first == 0 || first == 1);
  CHECK(!r.pending());
  r.plan(none, 2, first);
  CHECK(r.next() == (first + 1) % 2);

  Outage o;
  o.clear();
  CHECK(o.decide(1000, false, false) == Verdict::Wait);
  o.start(1000);
  CHECK(o.decide(1000 + kNewNoNetMs - 1, false, false) == Verdict::Wait);
  CHECK(o.decide(1000 + kNewNoNetMs, false, false) == Verdict::Check);
  o.onCheck(1000 + kNewNoNetMs, false);
  CHECK(o.decide(1000 + kNewNoNetMs, false, false) == Verdict::PortalNoNet);

  o.clear();
  o.start(0);
  o.onCheck(kNewNoNetMs, true);
  CHECK(o.decide(kNewNoNetMs, false, false) == Verdict::Wait);
  CHECK(o.decide(kNewNoHubMs, false, false) == Verdict::PortalNoHub);

  o.clear();
  o.start(0);
  CHECK(o.decide(kFailoverMs - 1, true, true) == Verdict::Wait);
  CHECK(o.decide(kFailoverMs, true, true) == Verdict::Failover);
  CHECK(o.decide(kFailoverMs, true, false) == Verdict::Wait);
  o.failedOver = true;
  CHECK(o.decide(kFailoverMs, true, true) == Verdict::Wait);
  CHECK(o.decide(kKnownNoNetMs, true, true) == Verdict::Check);
  o.onCheck(kKnownNoNetMs, true);
  CHECK(o.decide(kKnownNoNetMs, true, true) == Verdict::Wait);
  CHECK(o.decide(kKnownNoNetMs + kRecheckMs, true, true) == Verdict::Check);
  o.onCheck(kKnownNoNetMs + kRecheckMs, false);
  CHECK(o.decide(kKnownNoNetMs + kRecheckMs, true, true) == Verdict::PortalNoNet);

  CHECK(fromHub(200, true, false));
  CHECK(!fromHub(200, false, false));
  CHECK(fromHub(401, true, true));
  CHECK(fromHub(403, true, true));
  CHECK(!fromHub(403, true, false));
  CHECK(!fromHub(403, false, true));
  CHECK(!fromHub(302, true, true));
  CHECK(!fromHub(-1, false, false));

  if (fails) {
    fprintf(stderr, "%d checks failed\n", fails);
    return 1;
  }
  puts("ok");
  return 0;
}
"""


class WifiBookHostTests(unittest.TestCase):
    def test_header_logic(self) -> None:
        self.assertTrue(HEADER.is_file())
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "wifi_book_test.cpp"
            exe = Path(tmp) / "wifi_book_test"
            src.write_text(HARNESS, encoding="utf-8")
            build = subprocess.run(
                ["g++", "-std=c++17", "-O0", "-Wall", "-Wextra", "-I", str(ROOT / "include"),
                 str(src), "-o", str(exe)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(build.returncode, 0, build.stderr)
            run = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr + run.stdout)
            self.assertIn("ok", run.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
