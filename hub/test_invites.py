from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from hub.test_setup_flow import SetupHttpBase, ls, BirthClient


class InviteTests(SetupHttpBase):
    admin = {"Authorization": "Bearer admin-test"}

    def manage(self, action, **fields):
        return self.req("POST", "/api/admin/invites", dict(action=action, **fields), self.admin)

    def redeem(self, item, **kwargs):
        body = dict(token=item["token"], name="Çınar", pin="0123")
        body.update(kwargs)
        return self.req("POST", "/api/invite", body)

    def test_invitation_lifecycle(self):
        self.assertEqual(self.req("POST", "/api/admin/invites", {"action":"create"})[0], 401)
        old = self.sched.cast[0]["claim_token"]
        self.assertEqual(self.manage("reserve_claim", id=old)[0], 200)
        self.sched.bind_device("", "esp-one")
        self.sched.cast[2]["pending_device_id"] = "esp-two"
        _, item = self.manage("create", label="Deneme")
        self.assertEqual(self.redeem(item, check=True), (200, {"status":"ready"}))
        self.assertEqual(self.redeem(item, pin="2")[0], 400)
        self.assertEqual(self.redeem(item, name="")[0], 400)
        self.assertEqual(len(self.sched.cast), 7)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(self.redeem, [item, item]))
        self.assertEqual(sorted(x[0] for x in results), [200,410])
        self.assertEqual(self.sched.invites[0]["agent_id"], "desp-cast-04")
        self.assertIsNone(self.sched.portal_login("Çınar", "0123")[0])
        self.assertIsNone(self.sched.claim(old, "İpek")[0])
        self.assertEqual(self.manage("cancel", id=item["id"])[0], 410)
        _, other = self.manage("create")
        self.assertEqual(self.manage("cancel", id=other["id"])[0], 200)
        self.assertEqual(self.redeem(other)[0], 410)
        _, fresh = self.manage("create")
        reboot = ls.LiveScheduler(data_root=self.root, offline=True, budget_limit=400, client=BirthClient())
        self.assertEqual([i["status"] for i in reboot.invites], ["used","cancelled","pending"])
        self.assertFalse(any("token" in i for i in reboot.invites[:2]))
        self.assertEqual(reboot.redeem_invite(fresh["token"], "Çınar", "2345")[0], "name_taken")
        self.assertIsNone(reboot.redeem_invite(fresh["token"], "Derya", "2345")[0])

    def test_growth_only_on_success(self):
        for c in self.sched.cast:
            c["reserved"] = True
        _, item = self.manage("create")
        with patch.object(ls.ws, "born_character", return_value={"birth_status":"pending"}):
            self.assertEqual(self.redeem(item)[0], 503)
        self.assertEqual(len(self.sched.cast), 7)
        self.assertEqual(self.redeem(item)[1]["agent_id"], "desp-cast-08")
        self.assertEqual(len(self.sched.cast), 8)
