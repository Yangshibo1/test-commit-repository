"""Resolve Agent departments from explicit contains/led_by ancestry; raw source read-only."""
import sys,json,hashlib
from pathlib import Path
config,events_file,out=map(Path,sys.argv[1:])
source=Path(json.loads(config.read_text())['path']).parent/'org_chart.json'
blob=source.read_bytes();graph=json.loads(blob)
nodes={n['id']:(i,n) for i,n in enumerate(graph['nodes'])}
parents={}
for i,e in enumerate(graph['edges']):
 if e['relation'] in ('contains','led_by'):parents.setdefault(e['target'],[]).append((e['source'],i,e['relation']))
def ancestry(node,seen=()):
 if node in seen:raise ValueError('Organization cycle')
 links=parents.get(node,[])
 if not links:return [(node,[],[])]
 result=[]
 for parent,i,rel in links:
  for root,chain,edges in ancestry(parent,(*seen,node)):result.append((root,[parent,*chain],[i,*edges]))
 return result
rows=json.loads(events_file.read_text());agents=sorted({a for r in rows for a in (r['actor'],r['target_agent']) if a})
people={}
for agent in agents:
 person=agent.removeprefix('Agent/')
 assert person in nodes and nodes[person][1]['type']=='person',agent
 paths=ancestry(person);assert len(paths)==1,(agent,paths)
 root,anc,edges=paths[0]
 dep=[n for n in anc if nodes[n][1]['type']=='department'];company=[n for n in anc if nodes[n][1]['type']=='company']
 assert len(dep)==len(company)==1,(agent,paths)
 ni,n=nodes[person];di=dep[0];ci=company[0]
 people[agent]={'person_id':person,'name':n['label'],'company_id':ci,'company':nodes[ci][1]['label'],'department_key':di,'department':nodes[di][1]['label'],'title':n.get('title'),'source_node_index':ni,'source_edges':edges,'source_ref':'org_chart.json nodes['+str(ni)+']; edges['+'], edges['.join(map(str,edges))+']'}
colors=['#01ace7','#6518ee','#8a5a09','#a41d69','#afa01a','#046797']
departments=[{'key':n['id'],'label':n['label'],'light':colors[i],'dark':colors[i]} for i,n in enumerate(n for n in graph['nodes'] if n['type']=='department')]
result={'schema':'mc2-agent-departments/1','source':{'path':str(source),'sha256':hashlib.sha256(blob).hexdigest()},'join':'strip only leading Agent/, exact person ID, explicit contains and led_by ancestors','time_semantics':'Organization snapshot; historical membership not verified','people':people,'departments':departments,'missing':[]}
out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,ensure_ascii=False,indent=2))
print(json.dumps({'people':len(people),'departments':len(departments),'company':sorted({p['company'] for p in people.values()}),'out':str(out)}))
