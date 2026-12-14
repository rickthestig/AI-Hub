"""An isolated fake upstream validates routing without contacting a model."""
import http.client
import json
import threading
import unittest
from unittest.mock import MagicMock,patch
from deploy.opencode import gateway


class ProjectGatewayTests(unittest.TestCase):
    def test_reject_remote_plaintext(self):
        with self.assertRaises(ValueError):
            gateway.endpoint('vibe/glm-5.3','http://example.invalid/v1')

    def test_embedded_only_allows_vibe_loopback(self):
        endpoint=gateway.endpoint('vibe/glm-5.3','embedded')
        self.assertEqual((endpoint.scheme,endpoint.hostname,endpoint.port),('http','127.0.0.1',8765))
        for model,base in [('deeprelay/deepseek-v4.1-flash','embedded'),
                           ('vibe/glm-5.3','http://127.0.0.1:8765/v1')]:
            with self.assertRaises(ValueError):
                gateway.endpoint(model,base)

    def test_gateway(self):
        with gateway.ThreadingHTTPServer(('127.0.0.1',0),gateway.Gateway) as srv:
            token='x'*40
            gateway.configure(srv,'vibe/glm-5.3','https://example.invalid/v1',token,'test-only',limit=1)
            thread=threading.Thread(target=srv.serve_forever,daemon=True)
            thread.start()
            def request(route,model,secret=token):
                client=http.client.HTTPConnection(*srv.server_address,timeout=5)
                client.request('POST',route,json.dumps(dict(model=model)),{'Authorization':'Bearer '+secret})
                r=client.getresponse()
                result=(r.status,r.read())
                client.close()
                return result
            try:
                with patch.object(gateway.http.client,'HTTPSConnection') as conn:
                    self.assertEqual(request(srv.route,srv.model,'invalid')[0],401)
                    self.assertEqual(request('/other',srv.model)[0],404)
                    self.assertEqual(request(srv.route,'other')[0],403)
                    conn.assert_not_called()
                    response=conn.return_value.getresponse.return_value
                    response.status=200
                    response.headers.get_content_type.return_value='text/event-stream'
                    response.read1.side_effect=[b'data: hello\n',b'\n',b'']
                    self.assertEqual(request(srv.route,srv.model),(200,b'data: hello\n\n'))
                    args=conn.return_value.request.call_args.args
                    self.assertEqual(args[3]['Authorization'],'Bearer test-only')
                    self.assertNotIn(token,str(args))
                    self.assertEqual(request(srv.route,srv.model)[0],403)
                    conn.assert_called_once()
                    self.assertEqual(json.loads(args[2])['model'],'zai-glm-5-3')
                    gateway.configure(srv,'deeprelay/deepseek-v4.1-flash','https://example.invalid/v1',token,'test-only')
                    response.read1.side_effect=[b'{}',b'']
                    self.assertEqual(request(srv.route,'deepseek-v4.1-flash')[0],200)
                    body=json.loads(conn.return_value.request.call_args.args[2])
                    self.assertEqual(body['model'],'deepseek-v4.1-flash')
            finally:
                srv.shutdown()
                thread.join()
