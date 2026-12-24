"""Bounded graph language. No executable expressions or dynamic imports.
Nested groups and fixed-count loops compile to a deterministic acyclic plan.
"""
import json
import re
from .workflows import canonical_hash

MAX_NODES=48
MAX_DEPTH=3
MAX_REPEAT=5
ID=re.compile(r'^[A-Za-z][A-Za-z0-9_-]{0,31}$')


def require(ok,message):
    if not ok: raise ValueError(message)


def compile_graph(graph, resolver=None):
    try:
        raw=json.dumps(graph,ensure_ascii=False,allow_nan=False).encode('utf-8')
    except (ValueError,TypeError,UnicodeError,RecursionError):raise ValueError('Invalid JSON graph') from None
    require(len(raw)<=48000,'Graph definition exceeds 48 KB')
    plan={}
    def add(id,node):
        require(id not in plan and len(plan)<MAX_NODES,'Expanded graph exceeds 48 nodes or duplicate ID')
        plan[id]=node
    def expand(g,prefix='',entry=None,depth=0,ancestors=()):
        require(depth<=MAX_DEPTH,'Maximum nesting is 3')
        require(isinstance(g,dict) and set(g)=={'nodes'} and isinstance(g['nodes'],list) and 1<=len(g['nodes'])<=MAX_NODES,'Expected nonempty nodes array')
        local={}
        for n in g['nodes']:
            require(isinstance(n,dict) and isinstance(n.get('id'),str) and ID.fullmatch(n['id']),'Invalid node ID')
            require(n['id'] not in local,'Duplicate node ID');local[n['id']]=n
        for k,n in local.items():
            kind=n.get('kind');require(isinstance(kind,str) and kind in ('value','agent','branch','join','subgraph','repeat','approval'),'Unknown node kind')
            deps=n.get('depends_on',[])
            require(isinstance(deps,list) and all(isinstance(d,str) and d in local and d!=k for d in deps) and len(set(deps))==len(deps),'Invalid dependency')
            guard=n.get('when')
            if guard is not None:
                require(isinstance(guard,dict) and set(guard)=={'node','equals'} and isinstance(guard['node'],str) and guard['node'] in deps and local[guard['node']].get('kind')=='branch' and type(guard['equals']) is bool,'Guard must name a direct branch dependency and boolean')
            extra={'value':{'value'},'agent':{'objective'},'branch':{'source','path','equals'},'join':set(),'approval':{'prompt','expires_seconds'},'subgraph':{'graph','definition_id'},'repeat':{'graph','definition_id','count'}}[kind]
            require(set(n)<=({'id','kind','depends_on','when'}|extra),'Unexpected node fields')
            if kind=='value': require('value' in n and len(json.dumps(n['value'],ensure_ascii=True))<=3000,'Value required, max 3000 encoded chars')
            if kind=='agent':require(isinstance(n.get('objective'),str) and 5<=len(n['objective'])<=2400,'Agent objective must have 5–2400 characters')
            if kind=='branch':
                require(isinstance(n.get('source'),str) and n['source'] in deps and 'equals' in n,'Branch source must be a direct dependency; equals required')
                path=n.get('path',[]);require(isinstance(path,list) and len(path)<=5 and all(isinstance(x,str) and 1<=len(x)<=64 for x in path),'Invalid branch path')
            if kind=='approval':
                require(isinstance(n.get('prompt'),str) and 1<=len(n['prompt'])<=500,'Approval prompt required, max 500 characters')
                require(type(n.get('expires_seconds',120)) is int and 5<=n.get('expires_seconds',120)<=1800,'Approval expiry must be 5–1800 seconds')
            if kind=='repeat':require(type(n.get('count')) is int and 1<=n['count']<=MAX_REPEAT,'Repeat count must be 1–5')
            if kind in ('repeat','subgraph'):
                require(('graph' in n)!=('definition_id' in n),'Specify exactly one inline graph or saved definition ID')
                if 'graph' in n:require(isinstance(n['graph'],dict),'Nested graph required')
                else:require(resolver is not None and isinstance(n['definition_id'],str) and len(n['definition_id'])==36,'Invalid or unsupported saved definition reference')
        # deterministic topological order, independent of input array order
        pending=set(local);done=set();order=[]
        while pending:
            ready=sorted(k for k in pending if set(local[k].get('depends_on',[]))<=done)
            require(bool(ready),'Cycle outside a bounded repeat')
            for k in ready:pending.remove(k);done.add(k);order.append(k)
        sinks=sorted(set(local)-{d for n in local.values() for d in n.get('depends_on',[])})
        for k in order:
            n=local[k];kind=n['kind'];id=prefix+k
            deps=[prefix+d for d in sorted(n.get('depends_on',[]))]
            # Nested roots have the group's input available as a dependency.
            if not deps and entry is not None:deps=[entry]
            guard=n.get('when');when={'node':prefix+guard['node'],'equals':guard['equals']} if guard else None
            if kind in ('subgraph','repeat'):
                reference=n.get('definition_id')
                require(reference is None or reference not in ancestors,'Recursive sub-workflow reference')
                inner=n['graph'] if reference is None else resolver(reference)
                next_ancestors=ancestors if reference is None else (*ancestors,reference)
                gate=id+'/$entry';add(gate,{'kind':'gate','deps':deps,'when':when})
                previous=gate
                for i in range(n.get('count',1)):
                    subprefix=id+f'/{i+1}/'
                    children=expand(inner,subprefix,previous,depth+1,next_ancestors)
                    previous=subprefix+'$exit';add(previous,{'kind':'join','deps':children,'when':None})
                add(id,{'kind':'group_output','deps':[previous],'when':None})
            else:
                node={'kind':kind,'deps':deps,'when':when}
                if kind=='value':node['value']=n['value']
                if kind=='agent':node['objective']=n['objective']
                if kind=='approval':node.update(prompt=n['prompt'],expires_seconds=n.get('expires_seconds',120))
                if kind=='branch':node.update(source=prefix+n['source'],path=n.get('path',[]),equals=n['equals'])
                add(id,node)
        return [prefix+k for k in sinks]
    exits=expand(graph)
    return {'nodes':plan,'exits':exits}


def evaluate_branch(node,outputs):
    value=outputs[node['source']]
    for key in node['path']:
        if not isinstance(value,dict) or key not in value:raise ValueError('Branch path missing from output')
        value=value[key]
    return canonical_hash(value)==canonical_hash(node['equals'])
