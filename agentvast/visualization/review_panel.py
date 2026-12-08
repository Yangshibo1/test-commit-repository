"""A version-bound review inbox. The agent pulls; the web never types into a PTY."""
import time
import uuid
from datetime import datetime, timedelta, timezone
from .workflow import read, write, require, text, sha
from .conversation import now, checked_target, pack
from . import checkpoints as cp


def records(folder):
    return sorted([read(p) for p in (folder/'review-panel/feedback').glob('*.json')], key=lambda v:(v['created_at'],v['id']))


def locate(folder, feedback_id):
    try:
        require(str(uuid.UUID(feedback_id))==feedback_id, 'Invalid feedback ID')
    except (ValueError,TypeError,AttributeError):
        raise ValueError('Invalid feedback ID')
    path=folder/'review-panel/feedback'/f'{feedback_id}.json'
    require(path.is_file(),'Unknown feedback')
    return path


def current(store, run, value):
    _,_,state,_=checked_target(store,run,value['checkpoint'],value['presentation_digest'])
    for key,digest in value.get('confirmations',{}).items():
        require(state['checkpoints'].get(key,{}).get('digest')==digest and state['checkpoints'][key]['status']!='stale','确认范围已经更新，请查看新版后重新确认。')
    return state


def submit(store, run, value):
    require(value.get('kind') in {'revise','comment','accept'}, '请选择修改、讨论或确认')
    require(text(value.get('content')) and len(value['content'])<=6000,'请填写1至6000字的意见')
    require(not any(ord(c)<32 and c not in '\n\t' for c in value['content']), '意见包含不支持的控制字符')
    try:
        require(str(uuid.UUID(value.get('id')))==value['id'],'Invalid feedback ID')
    except (ValueError,TypeError,AttributeError):
        raise ValueError('Provide a UUID feedback ID')
    with store.locked(run) as folder:
        path=folder/'review-panel/feedback'/f"{value['id']}.json"
        if path.exists():
            saved=read(path)
            require(saved['request']==value,'该编号已用于其他意见')
            return saved
        state=current(store,run,value)
        entry=state['checkpoints'][value['checkpoint']]
        require(entry['status'] in {'presented','accepted','changes_requested'},'该设计暂时不可审阅')
        if value['kind']=='accept':
            scope=value.get('confirmations') or {value['checkpoint']:value['presentation_digest']}
            start=cp.ORDER.index(state['next_checkpoint']) if state['next_checkpoint'] else len(cp.ORDER)
            end=cp.ORDER.index(value['checkpoint'])+1
            require(start<end and set(scope)==set(cp.ORDER[start:end]),'请按顺序确认当前及前面的待审阅设计')
            require(all(state['checkpoints'].get(k,{}).get('status')=='presented' for k in scope),'请先查看重新发布的设计')
            require(not any(r['status'] in {'pending','received'} and r['request']['kind']=='revise' and r['request']['checkpoint'] in scope for r in records(folder)),'还有未处理的修改意见，请先等待修改结果')
        context=pack(store,run,value['checkpoint'],value['presentation_digest'],value['content'])
        record=dict(id=value['id'],request=value,status='pending',created_at=now(),target=context['discussion'],context=context)
        write(path,record)
        return record


def heartbeat(folder, phase):
    write(folder/'review-panel/agent.json',dict(at=now(),phase=phase))


def inbox(store, run, timeout=0):
    require(0<=timeout<=45,'timeout must be between 0 and 45 seconds')
    deadline=time.monotonic()+timeout
    folder=store.folder(run)
    wait_id=str(uuid.uuid4())
    path=folder/'review-panel/agent.json'
    with store.locked(run):
        write(path,dict(at=now(),phase='waiting',wait_id=wait_id,
                        waiting_until=(datetime.now(timezone.utc)+timedelta(seconds=timeout)).isoformat()))
    try:
        while True:
            pending=[r for r in records(folder) if r['status'] in {'pending','received'}]
            if pending or time.monotonic()>=deadline:
                return dict(run_id=run,feedback=pending,idle=not pending,next_action='receive_feedback' if pending else 'wait_again_or_stop',state=cp.status(store,run))
            time.sleep(min(1,max(0,deadline-time.monotonic())))
    finally:
        # A completed read must not keep advertising an active listener. A newer
        # receive/wait owns its own status; never overwrite it on the way out.
        with store.locked(run):
            state=read(path)
            if state.get('wait_id')==wait_id:
                write(path,dict(at=now(),phase='idle'))


def receive(store, run, feedback_id):
    with store.locked(run) as folder:
        path=locate(folder,feedback_id);record=read(path)
        require(record['status'] in {'pending','received','needs_rebase'},'该意见已处理')
        if record['status']=='received':
            return record
        try:
            current(store,run,record['request'])
        except ValueError:
            record.update(status='needs_rebase',reason='意见所针对的设计已更新；原意见保留，请在新版上重新提交。')
        else:
            record.update(status='received',received_at=now())
        heartbeat(folder,'working')
        write(path,record)
        return record


def resolve(store, run, feedback_id, result):
    require(isinstance(result,dict) and text(result.get('summary')) and len(result['summary'])<=6000,'请提供简短的处理说明')
    with store.locked(run) as folder:
        path=locate(folder,feedback_id);record=read(path)
        if record['status']=='processed':
            require(record['result']==result,'已处理的意见不能覆写')
            return record
        require(record['status']=='received','先使用 review.receive 读取这条意见')
        request=record['request'];state=cp.status(store,run)
        if request['kind']=='accept':
            try:
                current(store,run,request)
            except ValueError:
                record.update(status='needs_rebase',reason='确认后设计版本发生变化；该确认未应用到新版，请重新审阅。')
                write(path,record)
                return record
            for key,digest in (request.get('confirmations') or {request['checkpoint']:request['presentation_digest']}).items():
                require(not any(r['status'] in {'pending','received'} and r['request']['kind']=='revise' and r['request']['checkpoint']==key for r in records(folder)),'尚有修改意见，不能确认继续')
            for key in cp.ORDER:
                scope=request.get('confirmations') or {request['checkpoint']:request['presentation_digest']}
                if key not in scope: continue
                state=cp.status(store,run)
                if state['checkpoints'][key]['status']=='accepted': continue
                cp.respond_unlocked(store,run,key,dict(decision='accept',user_message=request['content'],source='review_panel',feedback_id=feedback_id),state['state_version'],scope[key])
        elif request['kind']=='revise':
            entry=state['checkpoints'].get(request['checkpoint'],{})
            require(entry.get('digest')!=request['presentation_digest'] and entry.get('status') in {'presented','accepted'},'请先修改并发布该节点的新版本，再标为已处理')
        record.update(status='processed',processed_at=now(),result=result)
        record['result_presentations']={k:dict(digest=e['digest'],document=e['document']) for k,e in cp.status(store,run)['checkpoints'].items()}
        write(path,record);heartbeat(folder,'published')
        return record


def snapshot(store,run):
    from .studio import detail
    folder=store.folder(run)
    value=detail(store,run)
    value['presentation_history']=sorted([dict(read(p),digest=sha(p)) for p in (folder/'presentations').glob('*.json')],key=lambda p:p['presentation_version'])
    value['feedback']=records(folder)
    path=folder/'review-panel/agent.json'
    value['review_agent']=read(path) if path.exists() else None
    return value
