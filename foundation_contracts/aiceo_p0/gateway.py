"""Four gateway category contract tests via OpenAI-compatible HTTP JSON.
The test server is a simulated provider, not a real model or LiteLLM integration.
"""
from __future__ import annotations
from dataclasses import dataclass
import ipaddress
import json
from urllib.parse import urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from .budget import BudgetLedger, Price

class GatewayDenied(RuntimeError): pass
class ProviderUncertain(RuntimeError): pass

@dataclass(frozen=True)
class Route:
    category: str
    endpoint: str
    model: str
    price: Price
    api_key: str | None = None
    test_only: bool = False

    def validate(self):
        if self.category not in ('managed_api','hosted_open','local','dedicated_gpu'):
            raise GatewayDenied('Invalid route category')
        u=urlparse(self.endpoint)
        if u.username or u.password or u.query or u.fragment or not u.hostname or not self.model:
            raise GatewayDenied('Invalid endpoint')
        if self.test_only:
            if u.scheme!='http' or u.hostname not in ('127.0.0.1','localhost','::1'):
                raise GatewayDenied('Test endpoint must be loopback-only')
        elif self.category=='local':
            if u.scheme!='http' or u.hostname not in ('127.0.0.1','localhost','::1'):
                raise GatewayDenied('Local endpoints are loopback-only in this POC')
        elif u.scheme!='https':
            raise GatewayDenied('Remote model gateway must use HTTPS')
        if not self.test_only and self.category!='local':
            try:
                ip=ipaddress.ip_address(u.hostname)
            except ValueError:
                pass  # DNS rebind and egress filtering still require host network policy.
            else:
                if not ip.is_global: raise GatewayDenied('No private address for remote inference')
        if self.endpoint.rstrip('/').endswith('/chat/completions'):
            raise GatewayDenied('Supply API base /v1, not /chat/completions')

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class ModelGateway:
    def __init__(self, ledger:BudgetLedger):
        self.ledger=ledger
        self.opener=build_opener(NoRedirect())

    def complete(self, project: str, route:Route, messages:list[dict], input_estimate:int, max_output:int, timeout:float=3.0):
        route.validate()
        if not isinstance(messages,list) or not messages or input_estimate<0 or max_output<=0 or timeout<=0:
            raise GatewayDenied('Invalid request')
        held=route.price.worst_case(input_estimate,max_output)
        rid=self.ledger.reserve(project,held)
        body=json.dumps({'model':route.model,'messages':messages,'max_tokens':max_output, 'stream':False}).encode()
        headers={'Content-Type':'application/json','X-AI-CEO-Test-Route':route.category}
        if route.api_key: headers['Authorization']='Bearer '+route.api_key
        endpoint=route.endpoint.rstrip('/')+'/chat/completions'
        req=Request(endpoint,body,headers,method='POST')
        # Any uncertain dispatch retains its full reservation for manual accounting.
        try:
            with self.opener.open(req,timeout=timeout) as resp:
                if resp.status != 200: raise ProviderUncertain('Provider did not return OK')
                payload=json.loads(resp.read(2_000_000).decode())
            usage=payload['usage']; answer=payload['choices'][0]['message']['content']
            tin=int(usage['prompt_tokens']); tout=int(usage['completion_tokens'])
            if any((not isinstance(x,int) or x<0) for x in (tin,tout)) or tout>max_output or not isinstance(answer,str):
                raise ProviderUncertain('Malformed response or output over ceiling')
            actual=route.price.worst_case(tin,tout)
            if actual>held:
                raise ProviderUncertain('More usage than reservation - pricing incident')
            self.ledger.settle(rid,actual)
            return {'category':route.category,'model':route.model,'content':answer,'usage':{'input_tokens':tin,'output_tokens':tout},'cost_micro_usd':actual,'reservation_id':rid,'synthetic':route.test_only}
        except (HTTPError,URLError,TimeoutError,ValueError,KeyError,IndexError,TypeError,ProviderUncertain) as ex:
            self.ledger.uncertain(rid)
            raise ProviderUncertain(f'Provider outcome uncertain; reservation remains held ({type(ex).__name__})') from ex
