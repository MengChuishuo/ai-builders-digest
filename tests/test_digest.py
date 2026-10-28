import unittest
from digest import prepare, validate_report, deliver_pending

class DigestTests(unittest.TestCase):
    def test_filter_seen_and_require_episode_link(self):
        feeds={'x':{'generatedAt':'2026-10-28T00:00:00Z','x':[{'name':'A','bio':'Builder','tweets':[{'url':'https://x.com/a/status/1','text':'old'},{'url':'https://x.com/a/status/2','text':'new'}]}]},'podcasts':{'podcasts':[{'url':'https://youtube.com/@pod','title':'Missing link','transcript':'text'}]},'blogs':{'blogs':[]}}
        items,notes=prepare(feeds, {'https://x.com/a/status/1'})
        self.assertEqual([i['url'] for i in items], ['https://x.com/a/status/2'])
        self.assertTrue(any('episode' in n for n in notes))

    def test_reject_missing_or_invented_decisions(self):
        items=[{'id':'s1','url':'https://x.com/a/status/1'}]
        with self.assertRaises(ValueError): validate_report({'decisions':[]},items)
        with self.assertRaises(ValueError): validate_report({'decisions':[{'id':'s2','include':True,'summary':'x','reason':''}]},items)

    def test_reject_urls_in_model_prose(self):
        with self.assertRaises(ValueError):
            validate_report({'decisions':[{'id':'s1','include':True,'summary':'Visit https://evil.com','reason':''}]},[{'id':'s1'}])

    def test_send_success_updates_state_only_after_acceptance(self):
        state={'seen':[], 'pending':{'date':'2026-10-28','created':100,'ids':['u'],'body':'report','key':'key','to':'a@b.com','from':'c@d.com'}}
        writes=[]
        deliver_pending(state,lambda p:{'id':'mail123'},lambda s:writes.append(s.copy()),now=101)
        self.assertIsNone(state['pending'])
        self.assertEqual(state['seen'],['u'])
        self.assertEqual(state['last_date'],'2026-10-28')
        self.assertEqual(len(writes),1)

    def test_send_failure_preserves_pending(self):
        state={'pending':{'created':100}}
        def fail(p): raise RuntimeError('send failed')
        with self.assertRaises(RuntimeError): deliver_pending(state,fail,lambda s:self.fail('persisted'),now=101)
        self.assertIsNotNone(state['pending'])

    def test_old_pending_is_not_sent_after_idempotency_expiry(self):
        with self.assertRaises(RuntimeError):
            deliver_pending({'pending':{'created':0}},lambda p:self.fail('sent'),lambda s:None,now=24*3600)
