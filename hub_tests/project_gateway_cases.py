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


class ProjectEgressTests(unittest.TestCase):
    """Hub 1.110.0: the gateway's allow-list proxy for a project's Docker workers."""
    def test_allow_list_names_hosts_only(self):
        self.assertEqual(gateway.egress_hosts(' PyPI.org, files.pythonhosted.org ,'),{'pypi.org','files.pythonhosted.org'})
        self.assertEqual(gateway.egress_hosts(''),frozenset())
        for bad in ('pypi.org:443','10.0.0.1','*.example.com','https://pypi.org','a b.com'):
            with self.assertRaises(ValueError):
                gateway.egress_hosts(bad)
        self.assertIsNone(gateway.start_egress(''))

    def test_targets_and_addresses(self):
        allowed=frozenset({'pypi.org'})
        self.assertEqual(gateway.egress_target('pypi.org:443',allowed),'pypi.org')
        self.assertEqual(gateway.egress_target('PyPI.org.:443',allowed),'pypi.org')
        for target in ('pypi.org:80','pypi.org','evil.example:443','pypi.org.evil.example:443',''):
            self.assertIsNone(gateway.egress_target(target,allowed))
        resolver=lambda *ips:(lambda host,port,type=None:[(0,0,0,'',(ip,port)) for ip in ips])
        self.assertEqual(gateway.public_address('pypi.org',resolver('151.101.0.223')),'151.101.0.223')
        for ips in (('127.0.0.1',),('10.1.2.3',),('169.254.169.254',),('151.101.0.223','192.168.1.5'),('::1',),('fd00::1',)):
            self.assertIsNone(gateway.public_address('pypi.org',resolver(*ips)),ips)
        def broken(*args,**kwargs): raise OSError('no name')
        self.assertIsNone(gateway.public_address('pypi.org',broken))

    def test_proxy_refuses_what_is_not_listed(self):
        with gateway.ThreadingHTTPServer(('127.0.0.1',0),gateway.Egress) as srv:
            srv.allowed=frozenset({'pypi.org'})
            threading.Thread(target=srv.serve_forever,daemon=True).start()
            try:
                def ask(method,target):
                    client=http.client.HTTPConnection(*srv.server_address,timeout=5)
                    client.request(method,target)
                    status=client.getresponse().status
                    client.close()
                    return status
                with patch('builtins.print'):
                    self.assertEqual(ask('CONNECT','evil.example:443'),403)
                    self.assertEqual(ask('CONNECT','pypi.org:22'),403)
                    self.assertEqual(ask('GET','http://pypi.org/simple/'),403)
                    with patch.object(gateway,'public_address',return_value=None):
                        self.assertEqual(ask('CONNECT','pypi.org:443'),403)
            finally:
                srv.shutdown()

    def test_pipe_copies_both_ways(self):
        import socket
        a1,b1=socket.socketpair(); a2,b2=socket.socketpair()
        worker=threading.Thread(target=gateway.pipe,args=(b1,a2,5),daemon=True); worker.start()
        a1.sendall(b'hello'); self.assertEqual(b2.recv(16),b'hello')
        b2.sendall(b'back'); self.assertEqual(a1.recv(16),b'back')
        a1.close(); worker.join(5); self.assertFalse(worker.is_alive())
        for s in (b1,a2,b2): s.close()
