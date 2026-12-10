"""Milestone 63 opt-in local competitive benchmark runner.

Usage:
  python -m aiceo.competitive_benchmark --suite benchmarks/milestone63_example_suite.json \
      --fixture benchmarks/milestone63_synthetic_outputs.json --output /private/report.json
  python -m aiceo.competitive_benchmark --suite /private/suite.json \
      --local-endpoints /private/endpoints.json --output /private/report.json

`--local-endpoints` runs real HTTP chat completions on explicit 127.0.0.1/::1
endpoints ONLY. It does NOT run or install other agent frameworks, auto-publish,
fetch public URLs, or create production agent tasks. Local model responses are
not equivalent to autonomous framework tasks; this limitation is recorded.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import ipaddress
import json
from pathlib import Path
import platform
from time import perf_counter
from urllib.parse import urlsplit
import sys
import os
import httpx
from .competitive_benchmarking import score_text, FAIRNESS_FIELDS
from .workflows import canonical_hash

SCHEMA = 'aiceo.competitive-harness.v1'
MAX_FILE = 200_000


def read_json(path: Path):
    if not path.is_file() or path.stat().st_size > MAX_FILE:
        raise ValueError('Benchmark input must exist and be at most 200 KB')
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict):
        raise ValueError('Benchmark JSON must contain a top-level object')
    return data


def validate_suite(s):
    if not isinstance(s.get('title'), str) or not 8 <= len(s['title']) <= 140:
        raise ValueError('Suite requires a title of 8–140 characters')
    systems = s.get('systems')
    tasks = s.get('tasks')
    if not isinstance(systems,list) or not 2 <= len(systems) <= 5 or not isinstance(tasks,list) or not 2 <= len(tasks) <= 12:
        raise ValueError('Suite must contain 2–5 systems and 2–12 tasks')
    sysids = [x['id'] for x in systems]
    tids = [x['id'] for x in tasks]
    if len(set(sysids)) != len(sysids) or len(set(tids)) != len(tids) or 'ai-ceo' not in sysids:
        raise ValueError('System/task identifiers must be unique, and ai-ceo must be present')
    for sysprof in systems:
        for field in FAIRNESS_FIELDS:
            if field not in sysprof:
                raise ValueError('Missing explicit fairness setting: ' + field)
        if not sysprof.get('software_version') or not sysprof.get('name'):
            raise ValueError('Software version and system name are required')
    for t in tasks:
        if not isinstance(t.get('prompt'),str) or not 10 <= len(t['prompt']) <= 3000:
            raise ValueError('Each task needs a bounded explicit prompt')
        score_text('',t['checks'],False)
    return s


def loopback_endpoint(url):
    """No DNS, redirects, proxy or target URLs under a non-loopback host."""
    if not isinstance(url,str) or len(url)>250:
        raise ValueError('Endpoint URL must be a short string')
    p=urlsplit(url)
    if p.scheme != 'http' or p.username or p.password or p.fragment or p.query:
        raise ValueError('Benchmark endpoints must be plain local HTTP without embedded credentials')
    try:
        host=ipaddress.ip_address(p.hostname)
        if not host.is_loopback or not p.port or not 1<=p.port<=65535:
            raise ValueError()
    except (TypeError, ValueError):
        raise ValueError('Benchmark endpoint must use loopback IP and explicit port') from None
    if p.path != '/v1/chat/completions':
        raise ValueError('Only /v1/chat/completions local endpoints are supported')
    return url


def response_for(endpoint, task, model, client):
    started=perf_counter()
    outcome='error'
    answer=''
    input_tokens=output_tokens=None
    err=''
    try:
        response=client.post(endpoint,json={'model':model,'temperature':0,'max_tokens':256,
             'stream':False,'messages':[{'role':'user','content':task['prompt']}]})
        if response.status_code != 200:
            err='http_'+str(response.status_code)
        elif len(response.content)>24000:
            err='response_too_large'
        else:
            doc=response.json()
            answer=doc['choices'][0]['message']['content']
            if not isinstance(answer,str) or len(answer)>8000:
                err='invalid_response_length'
                answer=''
            else:
                outcome='success'
            usage=doc.get('usage',{})
            if isinstance(usage,dict):
                inp,out=usage.get('prompt_tokens'),usage.get('completion_tokens')
                input_tokens=inp if type(inp) is int and 0<=inp<=1_000_000 else None
                output_tokens=out if type(out) is int and 0<=out<=1_000_000 else None
    except (ValueError,TypeError,KeyError,IndexError,httpx.HTTPError):
        err='invalid_or_unavailable_endpoint'
    return {'status':outcome,'output_text':answer,
            'elapsed_wall_clock_ms':max(0,round((perf_counter()-started)*1000)),
            'reported_input_tokens':input_tokens,'reported_output_tokens':output_tokens,
            'error_class':err or None}


def run_suite(suite, *, endpoints=None, fixture=None):
    validate_suite(suite)
    if (endpoints is None) == (fixture is None):
        raise ValueError('Choose exactly one explicit execution mode')
    systems=suite['systems']; tasks=suite['tasks']
    field_profiles=[{k:s[k] for k in FAIRNESS_FIELDS} for s in systems]
    declared_match=all(x==field_profiles[0] for x in field_profiles[1:])
    records=[]
    if endpoints is not None:
        if not declared_match:
            raise ValueError('Local execution refused: declared model, permissions, environment, tool profile and budget must match')
        if not isinstance(endpoints,dict) or set(endpoints)!=set(s['id'] for s in systems):
            raise ValueError('All and only the declared systems need explicit local endpoints')
        urls={k:loopback_endpoint(v) for k,v in endpoints.items()}
        with httpx.Client(timeout=httpx.Timeout(20.0),trust_env=False,follow_redirects=False) as client:
            for task in tasks:
                for sysprof in systems:
                    response=response_for(urls[sysprof['id']],task,sysprof['model_id'],client)
                    records.append({'task_id':task['id'],'system_id':sysprof['id'],**response,
                                    'observation_origin':'locally_timed_openai_compatible_http',
                                    'cost_micro_usd':None,'setup_seconds':None,
                                    'recovery_test':'not_tested','security_test':'not_tested'})
    else:
        if not isinstance(fixture,dict) or not isinstance(fixture.get('observations'),list):
            raise ValueError('Fixture must contain observations list')
        values={}
        for row in fixture['observations']:
            if not isinstance(row,dict):
                raise ValueError('Invalid fixture observation')
            k=(row.get('task_id'),row.get('system_id'))
            if k in values or k[0] not in [t['id'] for t in tasks] or k[1] not in [s['id'] for s in systems]:
                raise ValueError('Duplicate or foreign fixture observation')
            if row.get('status') not in ('success','error','timeout') or not isinstance(row.get('output_text'),str) or len(row['output_text'])>8000:
                raise ValueError('Invalid fixture outcome')
            values[k]=row
        for task in tasks:
            for sysprof in systems:
                k=(task['id'],sysprof['id'])
                row=values.get(k)
                if row is None:
                    records.append({'task_id':k[0],'system_id':k[1], 'status':'missing',
                        'output_text':'','elapsed_wall_clock_ms':None,'error_class':'not_provided',
                        'cost_micro_usd':None,'setup_seconds':None,
                        'recovery_test':'not_tested','security_test':'not_tested',
                        'observation_origin':'absent_fixture_evidence'})
                else:
                    records.append({'task_id':k[0],'system_id':k[1],'status':row['status'],
                        'output_text':row['output_text'],'elapsed_wall_clock_ms':None,
                        'error_class':row.get('error_class'), 'cost_micro_usd':None,
                        'setup_seconds':None,'recovery_test':'not_tested','security_test':'not_tested',
                        'observation_origin':'supplied_fixture_not_executed'})
    taskmap={t['id']:t for t in tasks}
    for row in records:
        checks=score_text(row['output_text'],taskmap[row['task_id']]['checks'],row['status']=='success')
        row['checks']=checks
        row['rubric_passed']=all(x['passed'] for x in checks) and row['status']=='success'
        row['output_sha256']=canonical_hash(row['output_text'])
    complete=all(x['status']!='missing' for x in records)
    report={'schema':SCHEMA,'generated_at':datetime.now(timezone.utc).isoformat(),
       'suite_title':suite['title'],'suite_digest':canonical_hash(suite),
       'systems':[{'id':x['id'],'name':x['name'],'software_version':x['software_version'],
                   **{k:x[k] for k in FAIRNESS_FIELDS}} for x in systems],
       'environment':{'host_os':platform.system(),'python':platform.python_version(),
                      'execution_mode':'loopback_http_observation' if endpoints is not None else 'fixture_replay_no_execution',
                      'external_public_network_calls':False},
       'declared_configuration_matched':declared_match,
       'all_pairs_present':complete,'records':records,
       'publication_qualified':False,'independent_competitor_outcomes_verified':False,
       'unsupported_superiority_claims_allowed':False,
       'limitations':[
          'Only identical submitted task prompts and deterministic rubrics are enforced; external business truth is not checked.',
          'Local HTTP model endpoint comparison does not represent a full competing agent-framework execution.',
          'Operator-supplied fixtures have no true measured latency, cost, recovery, security, or setup metrics.',
          'Tokens are endpoint-reported; cost is unknown without separate provider invoice evidence.',
          'No public system was contacted, installed or benchmarked without separate operator setup.',
          'Raw output may include sensitive text; protect this report and never publish it automatically.',
          'No winner, population significance or production capacity claim is made.'
       ]}
    report['report_digest']=canonical_hash(report)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description='AI-CEO explicit local/fixture comparative benchmark')
    parser.add_argument('--suite',type=Path,required=True)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--fixture',type=Path)
    mode.add_argument('--local-endpoints',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args(argv)
    if args.output.exists():
        parser.error('Output exists; benchmark reports are never overwritten')
    try:
        suite=read_json(args.suite)
        inputs=read_json(args.fixture or args.local_endpoints)
        result=run_suite(suite,fixture=inputs if args.fixture else None,
                         endpoints=inputs if args.local_endpoints else None)
        args.output.parent.mkdir(parents=True,exist_ok=True)
        # Private by default, exclusive creation; no credentials included.
        with open(args.output, 'x', encoding='utf-8', opener=lambda path,flags:os.open(path,flags,0o600)) as f:
            json.dump(result,f,indent=2,ensure_ascii=False,sort_keys=True,allow_nan=False)
            f.write('\n')
        print(json.dumps({'report':str(args.output),'records':len(result['records']),
            'declared_match':result['declared_configuration_matched'],
            'publication_qualified':False,'digest':result['report_digest']}))
        return 0
    except (ValueError,KeyError,TypeError,OSError,json.JSONDecodeError) as e:
        parser.error('Benchmark input or local endpoint is invalid: '+str(e))

if __name__=='__main__':
    sys.exit(main())
