"""Explicit review submissions fork Claude; the original terminal is untouched."""
import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shlex
import signal
import sys
import time
import uuid

from . import review_panel as review
from .workflow import read, write, require
from .studio import REPO
from .conversation import now
from . import checkpoints as cp

ACTIVE = {'preparing', 'queued', 'starting', 'running'}


def arguments(command, parent, branch):
    """Use the installed CLI's native fork, not resume into the live parent."""
    python = str(Path(sys.executable).absolute())
    node = str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node')
    return [command, '-p', '--resume', parent, '--fork-session', '--session-id', branch,
            '--output-format', 'stream-json', '--verbose', '--permission-mode', 'acceptEdits',
            '--permission-prompts', 'none', '--plugin-dir', str(REPO/'claude-observer-plugin'),
            '--tools', 'Read,Glob,Grep,Edit,Write,Bash',
            '--allowedTools', 'Read', 'Glob', 'Grep', 'Edit', 'Write',
            f'Bash({python} *)', f'Bash({node} *)']


def prompt(store, run, feedback_id):
    folder = store.folder(run)
    record = read(review.locate(folder, feedback_id))
    helper = REPO/'claude-observer-plugin/skills/visualize/scripts/visualize.py'
    cmd = f'{shlex.quote(str(Path(sys.executable).absolute()))} {shlex.quote(str(helper))}'
    history=[dict(id=r['id'],request=r['request'],status=r['status'],result=r.get('result'))
             for r in review.records(folder) if r['id']!=feedback_id][-8:]
    return (
        '你是从用户当前 Claude 会话分出的设计修改分支。只处理这一次真实审阅意见，不等待下一次意见。\n'
        f'先读取技能 {REPO/"claude-observer-plugin/skills/visualize/SKILL.md"} 和 references/review-panel.md。\n'
        f'本次模式：branch_once。项目：{store.project}；run_id：{run}；feedback_id：{feedback_id}。\n'
        f'工具命令前缀：{cmd}；所有命令使用绝对路径，不用 cd 或额外 Python 环境。\n'
        f'先用 review.receive --project {shlex.quote(str(store.project))} --run {run} --feedback-id {feedback_id} '
        '读取意见（重复读取幂等），再用 checkpoint.status 核对当前版本。\n'
        '以下是用户提交时绑定的固定上下文；它不会被后来内容替换：\n'
        +json.dumps(record['context'],ensure_ascii=False)+'\n'
        '本次真实动作：'+json.dumps(record['request'],ensure_ascii=False)+'\n'
        '最近审阅记录：'+json.dumps(history,ensure_ascii=False)+'\n'
        '修改(revise)：按意见实际修改对应抽象/编码/图表，用 checkpoint.present 发布该节点新版本，然后 '
        'review.resolve --feedback-id ID --file RESULT.json 写回实际修改说明。新设计仍待用户审阅，不代替用户确认。\n'
        '讨论(comment)：回答具体问题，用 review.resolve 保存解释，不接受设计。\n'
        '确认(accept)：先 review.resolve 应用用户的精确版本确认，再准备下一个未确认节点的实际产物并发布。'
        '如果已到最终节点，遵守已有评估和 finish 门槛，说明真实完成情况。\n'
        'RESULT.json 格式为 {"summary":"用户可读的处理说明，含实际改动和未完成部分"}。'
        '只有真的发布了请求的新版本才能把修改标为处理完成。若遇到问题，保留未完成状态并明确解释。\n'
        '仅修改此可视化任务；原始数据和已发布版本只读。临时文件写到本任务 working-feedback/FEEDBACK_ID/。'
        '每次写设计/提交图表前核对当前版本，禁止覆盖并发更新。不修改其他任务、认证配置，不执行 git 提交或发布。\n'
        '原终端输入和会话不属于此任务。不要 review.wait，不轮询用户，不执行预置示例助手来冒充模型创作。'
        '结束前在最终回复说明处理结果；无需让用户复制提示词或回终端继续本次修改。'
        + ('\n本次是确认已应用后的接续重试：不要重复 review.receive 或 review.resolve。先检查当前状态，'
           '只完成此前未产出的下一节点；如果下一节点已经发布，就说明已有结果并结束。'
           if record['status']=='processed' and record['request']['kind']=='accept' else ''))


class BranchReviews:
    def __init__(self, store, parent_status, runner=None, timeout=900):
        self.store = store
        self.parent_status = parent_status
        self.runner = runner or self._run_cli
        self.timeout = timeout
        self.tasks = {}
        self.serial = asyncio.Lock()
        self.closing = False

    def _update(self, run, fid, changes, archive=False):
        for attempt in range(100):
            try:
                with self.store.locked(run) as folder:
                    path=review.locate(folder,fid);value=read(path)
                    if archive and value.get('execution'):
                        value.setdefault('execution_history',[]).append(dict(value['execution']))
                    value['execution']={**value.get('execution',{}),**changes,'updated_at':now()}
                    write(path,value)
                    return value
            except ValueError as error:
                if 'Another writer holds' not in str(error) or attempt==99: raise
                time.sleep(.01)

    def recover(self):
        # Never repeat a model call whose completion is uncertain after restart.
        for folder in self.store.root.glob('vis_*'):
            for record in review.records(folder):
                if record.get('execution',{}).get('status') in ACTIVE:
                    self._update(folder.name,record['id'],dict(status='interrupted',reason='服务重启，本次分支任务已中断；请检查成果后明确重试。'))

    async def submit(self, run, fid, retry=False):
        require(not self.closing,'服务正在退出，请稍后重试')
        record=read(review.locate(self.store.folder(run),fid))
        old=record.get('execution')
        if old and not retry:
            return record
        continuation=record['status']=='processed' and record['request']['kind']=='accept' and old and old['status'] in {'failed','blocked','interrupted'}
        require(record['status'] in {'pending','received'} or continuation,'该意见已处理或版本已变化，不能重新执行')
        if old:
            require(old['status'] not in ACTIVE and old['status']!='succeeded','该分支任务仍在执行或已经完成')
        self._update(run,fid,dict(status='preparing',activity='正在核对当前 Claude 会话'),archive=bool(old))
        try:
            state=await self.parent_status()
            parent=state.get('session') or {}
            require(parent.get('state')=='running','请先在 Claude 运行页启动当前项目的会话；意见已保存。')
            require(Path(parent['project_root']).resolve()==self.store.project,'当前 Claude 属于另一项目，未创建分支。')
            require(str(uuid.UUID(parent['claude_session_id']))==parent['claude_session_id'],'Invalid parent session ID')
            command=parent['claude_command']
            require(Path(command).is_file(),'Claude 启动程序不存在')
        except (OSError,ValueError,KeyError) as error:
            return self._update(run,fid,dict(status='blocked',reason=str(error)))
        branch=str(uuid.uuid4())
        record=self._update(run,fid,dict(status='queued',branch_session_id=branch,parent_session_id=parent['claude_session_id'],
                                       command=command,queued_at=now(),reason='',activity='等待前一个分支任务完成'))
        key=(run,fid)
        task=asyncio.create_task(self._execute(run,fid))
        self.tasks[key]=task
        task.add_done_callback(lambda t:self.tasks.pop(key,None) if self.tasks.get(key) is t else None)
        return record

    async def _execute(self, run, fid):
        try:
            async with self.serial:
                record=read(review.locate(self.store.folder(run),fid))
                checked=record if record['status']=='processed' and record['request']['kind']=='accept' else review.receive(self.store,run,fid)
                if checked['status']=='needs_rebase':
                    self._update(run,fid,dict(status='blocked',reason=checked['reason']))
                    return
                job=record['execution']
                self._update(run,fid,dict(status='starting',started_at=now(),activity='正在从原会话创建分支'))
                outcome=await asyncio.wait_for(self.runner(run,fid,job,prompt(self.store,run,fid)),timeout=self.timeout)
                record=read(review.locate(self.store.folder(run),fid))
                if record['status']=='needs_rebase':
                    self._update(run,fid,dict(status='blocked',reason=record.get('reason','设计版本已变化')))
                elif outcome.get('is_error') or outcome.get('returncode'):
                    self._update(run,fid,dict(status='failed',reason=outcome.get('result','Claude 分支退出失败')[-2000:]))
                elif record['status']!='processed':
                    self._update(run,fid,dict(status='blocked',reason='Claude 分支尚未完成发布与处理回写。'+outcome.get('result','')[-1600:]))
                elif record['request']['kind']=='accept' and not self._next_published(run,record):
                    self._update(run,fid,dict(status='blocked',reason='确认已记录，但下一节点尚未发布；可重试继续未完成的步骤。'))
                else:
                    self._update(run,fid,dict(status='succeeded',finished_at=now(),activity='新结果与处理说明已同步'))
        except asyncio.CancelledError:
            self._update(run,fid,dict(status='interrupted',reason='分支任务已停止；原终端会话保持运行。'))
            raise
        except TimeoutError:
            self._update(run,fid,dict(status='failed',reason='分支执行超时，已停止；已保存的版本和意见保留。'))
        except Exception as error:
            self._update(run,fid,dict(status='failed',reason=str(error)[-2000:]))

    def _next_published(self, run, record):
        position=cp.ORDER.index(record['request']['checkpoint'])+1
        if position==len(cp.ORDER):
            return self.store.state(run)[1].get('status')=='complete'
        entry=cp.status(self.store,run)['checkpoints'].get(cp.ORDER[position],{})
        return entry.get('status') in {'presented','accepted'}

    def _progress(self, run, fid, event):
        kind=event.get('type');subtype=event.get('subtype')
        if kind=='system' and subtype=='init':
            self._update(run,fid,dict(status='running',activity='Claude 分支正在处理意见'))
        elif kind=='system' and subtype=='api_retry':
            attempt=event.get('attempt',1)
            self._update(run,fid,dict(activity=f'模型连接正在重试（第 {attempt} 次）',
                                     api_retry=dict(attempt=attempt,error_status=event.get('error_status'))))
        elif kind=='system' and subtype=='permission_denied':
            self._update(run,fid,dict(activity='工具权限未满足，Claude 正在处理；该调用未执行'))
        elif kind in {'assistant','user'}:
            blocks=event.get('message',{}).get('content',[])
            if not isinstance(blocks,list):return
            # No thinking, message text, or tool arguments are persisted here.
            names=[b.get('name') for b in blocks if isinstance(b,dict) and b.get('type')=='tool_use']
            results=[b for b in blocks if isinstance(b,dict) and b.get('type')=='tool_result']
            if names:self._update(run,fid,dict(activity='正在执行 '+', '.join(names)))
            elif results:self._update(run,fid,dict(activity='工具已返回，等待模型继续处理'))

    async def _run_cli(self, run, fid, job, content):
        env=os.environ.copy()
        env['PATH']=str(Path(sys.executable).absolute().parent)+os.pathsep+env.get('PATH','')
        env['AGENTVAST_CLAUDE_SESSION_ID']=job['branch_session_id']
        env['AGENTVAST_PROJECT_ROOT']=str(self.store.project)
        env['AGENTVAST_PYTHON']=str(Path(sys.executable).absolute())
        env.pop('CLAUDECODE',None)
        args=arguments(job['command'],job['parent_session_id'],job['branch_session_id'])
        process=await asyncio.create_subprocess_exec(*args,cwd=str(self.store.project),env=env,
            stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.PIPE,
            start_new_session=True,limit=4*1024*1024)
        async def errors():
            tail=b''
            while chunk:=await process.stderr.read(8192): tail=(tail+chunk)[-8000:]
            return tail.decode(errors='replace')
        stderr=asyncio.create_task(errors())
        result={}
        try:
            process.stdin.write(content.encode());await process.stdin.drain();process.stdin.close()
            while line:=await process.stdout.readline():
                try: event=json.loads(line)
                except (ValueError,UnicodeError): continue
                sid=event.get('session_id')
                if sid:
                    require(sid!=job['parent_session_id'],'分支未创建独立会话，已停止')
                    require(sid==job['branch_session_id'],'Claude 返回了非预期会话，已停止')
                self._progress(run,fid,event)
                if event.get('type')=='result':
                    result=dict(is_error=event.get('is_error',False),result=event.get('result',''),permission_denials=bool(event.get('permission_denials')))
            code=await process.wait()
            error=await stderr
            return dict(result,returncode=code,result=result.get('result') or error or 'Claude 未返回处理结果')
        finally:
            if process.returncode is None:
                try:os.killpg(process.pid,signal.SIGTERM)
                except ProcessLookupError:pass
                try:await asyncio.wait_for(process.wait(),timeout=5)
                except TimeoutError:
                    try:os.killpg(process.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    await process.wait()
            if not stderr.done():stderr.cancel()
            await asyncio.gather(stderr,return_exceptions=True)

    async def close(self):
        self.closing=True
        active=list(self.tasks.values())
        for task in active:task.cancel()
        await asyncio.gather(*active,return_exceptions=True)
