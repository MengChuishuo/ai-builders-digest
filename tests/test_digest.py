import unittest
import json
from unittest.mock import patch
from digest import prepare, validate_report, deliver_pending, summarize

class DigestTests(unittest.TestCase):
    def test_local_model_uses_chat_and_ignores_paid_configuration(self):
        decisions=[{'id':'s1','include':True,'summary':'A launched a product.','reason':''}]
        response={'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'decisions':decisions})}}]}
        with patch.dict('os.environ', {'OPENAI_BASE_URL':'https://rightapi.ai/v1', 'OPENAI_MODEL':'paid-model', 'OPENAI_API_KEY':'paid-key'}, clear=True), patch('digest.request',return_value=response) as call:
            self.assertEqual(summarize([{'id':'s1','content':'A launched a product.'}]), decisions)
            self.assertEqual(call.call_args.args[0], 'http://127.0.0.1:18500/v1/chat/completions')
            self.assertEqual(call.call_args.args[1]['model'], 'qwen4-35b-a3b-compact')
            self.assertEqual(call.call_args.args[2], {})
            self.assertFalse(call.call_args.args[1]['stream'])
            self.assertEqual(call.call_args.args[1]['response_format']['type'], 'json_schema')

    def test_invalid_provider_address_stops_before_sending_credentials(self):
        for address in ('http://provider.example/v1', 'https://api.openai.com/v1',
                        'http://127.0.0.1:18500/v1?key=x', 'http://user:pass@localhost/v1',
                        'http://127.0.0.1:18500/wrong'):
            with self.subTest(address=address), patch.dict('os.environ', {'LOCAL_MODEL_BASE_URL':address, 'LOCAL_MODEL_API_KEY':'test-key'}, clear=True), patch('digest.request') as call:
                with self.assertRaisesRegex(RuntimeError, 'LOCAL_MODEL_BASE_URL'):
                    summarize([{'id':'s1','content':'source'}])
                call.assert_not_called()

    def test_truncated_or_malformed_output_cannot_be_delivered(self):
        for response in ({'choices':[]}, {'choices':[{'finish_reason':'length'}]},
                         {'choices':[{'finish_reason':'stop','message':{'content':'bad json'}}]},
                         {'choices':[{'finish_reason':'stop','message':{'content':'[]'}}]}):
            with self.subTest(response=response), patch.dict('os.environ', {}, clear=True), patch('digest.request',return_value=response):
                with self.assertRaises((ValueError, RuntimeError)):
                    summarize([{'id':'s1','content':'source'}])

    def test_batches_preserve_every_item(self):
        from digest import batches
        items=[{'id':f's{i}','content':'text'*100} for i in range(20)]
        with patch.dict('os.environ', {'LOCAL_MODEL_BATCH_CHARS':'1000'}, clear=True):
            groups=batches(items)
        self.assertGreater(len(groups), 1)
        self.assertEqual([i for group in groups for i in group], items)
        self.assertTrue(all(len(json.dumps(g,ensure_ascii=False)) <= 1000 for g in groups))

    def test_oversized_item_fails_before_any_model_request(self):
        with patch.dict('os.environ', {'LOCAL_MODEL_BATCH_CHARS':'1000'}, clear=True), patch('digest.request') as call:
            with self.assertRaisesRegex(RuntimeError, 'budget'):
                summarize([{'id':'s1','content':'ok'}, {'id':'s2','content':'x'*1001}])
            call.assert_not_called()

    def test_check_model_requires_configured_model(self):
        from digest import check_model
        with patch.dict('os.environ', {}, clear=True), patch('digest.request',return_value={'data':[{'id':'other'}]}):
            with self.assertRaisesRegex(RuntimeError,'not available'): check_model()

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

class WorkflowTests(unittest.TestCase):
    def run_main(self, state):
        from digest import main
        with patch.dict('os.environ',{'RESEND_API_KEY':'test','DIGEST_TO':'test@example.com'},clear=True), patch('sys.argv',['digest.py']), patch('digest.StateStore') as store, patch('digest.check_model') as model, patch('digest.fetch_feeds') as feeds, patch('digest.send') as send:
            store.return_value.load.return_value=state
            main()
            model.assert_not_called()
            feeds.assert_not_called()
            send.assert_not_called()
            store.return_value.save.assert_not_called()

    def test_sent_day_exits_without_model_or_email(self):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        self.run_main({'last_date':datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat()})

    def test_before_eight_waits(self):
        from datetime import datetime
        with patch('digest.datetime') as clock:
            clock.now.return_value=datetime(2026,12,27,7,59)
            self.run_main({'last_date':'2026-12-26'})

    def test_model_offline_does_not_change_checkpoint(self):
        from datetime import datetime
        from digest import main
        with patch.dict('os.environ',{'RESEND_API_KEY':'test','DIGEST_TO':'test@example.com'},clear=True), patch('sys.argv',['digest.py']), patch('digest.datetime') as clock, patch('digest.StateStore') as store, patch('digest.check_model',side_effect=RuntimeError('offline')), patch('digest.fetch_feeds') as feeds, patch('digest.send') as send:
            clock.now.return_value=datetime(2026,12,27,9)
            store.return_value.load.return_value={'last_date':'2026-12-26'}
            with self.assertRaisesRegex(RuntimeError,'offline'): main()
            store.return_value.save.assert_not_called()
            feeds.assert_not_called()
            send.assert_not_called()

class FeedTests(unittest.TestCase):
    def test_raw_failure_uses_same_github_feed(self):
        from digest import fetch_feeds
        from datetime import datetime, timezone
        stamp=datetime.now(timezone.utc).isoformat()
        values=[]
        for key in ('x','podcasts','blogs'):
            values.extend([RuntimeError('HTTP 503'), {'generatedAt':stamp,key:[]}])
        with patch('digest.request',side_effect=values) as call:
            self.assertEqual(set(fetch_feeds()), {'x','podcasts','blogs'})
            self.assertEqual(call.call_args_list[1].args[0], 'https://api.github.com/repos/zarazhangrui/follow-builders/contents/feed-x.json')
            self.assertEqual(call.call_args_list[1].kwargs['headers']['Accept'], 'application/vnd.github.raw+json')

    def test_both_feed_routes_failing_does_not_report_empty_updates(self):
        from digest import fetch_feeds
        with patch('digest.request',side_effect=RuntimeError('offline')):
            with self.assertRaisesRegex(RuntimeError,'offline'): fetch_feeds()


class StrataKeyTests(unittest.TestCase):
    def test_local_key_only_reused_for_its_own_endpoint(self):
        import tempfile
        from pathlib import Path
        from scripts.run_local import load_strata_key
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'.strata/data/native-instances'
            folder.mkdir(parents=True)
            (folder/'model.json').write_text(json.dumps({'model_name':'qwen4-35b-a3b-compact','host':'127.0.0.1','port':18500,'api_key':'local-test-key'}))
            with patch('scripts.run_local.Path.home',return_value=Path(tmp)), patch.dict('os.environ',{},clear=True):
                load_strata_key()
                self.assertEqual(__import__('os').environ['LOCAL_MODEL_API_KEY'],'local-test-key')
            with patch('scripts.run_local.Path.home',return_value=Path(tmp)), patch.dict('os.environ',{'LOCAL_MODEL_BASE_URL':'http://127.0.0.1:9999/v1'},clear=True):
                load_strata_key()
                self.assertNotIn('LOCAL_MODEL_API_KEY',__import__('os').environ)
