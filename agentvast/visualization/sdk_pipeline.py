"""One SDK actor per visual task. Humans wait in application state, not model loops."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
import uuid

from .workflow import read, write, require, text, Workflow, validate_review
from . import checkpoints as cp, review_panel as review, studio
from .pipeline_state import PipelineState

SYSTEM = '''你是专用可视化设计 Agent，与用户持续协作完成同一张图表。使用中文。
遵循：有证据的问题与结论→任务/数据抽象→比较候选设计→数据到视觉编码→D3/SVG实现→实际评估和修订。
位置、分组、形状和交互服务于分析任务；不要用大量文字代替视觉解释。保留数据来源、单位、限制和已确认要求。不得编造发现、案例依据、评估或用户同意。
用户的解释问题不等于接受设计。后端决定当前可发布的阶段和确认范围。只用 publish_result 发布当前阶段结果；工具会校验并保存版本及处理说明，不需要另跑CLI或创建消息文件。发布成功后简短说明结果并结束本轮，等待应用送来的下一条真实反馈。不要轮询、review.wait、建立分支或新建任务。
编码前对照已有案例；检索无匹配时如实解释。设计至少比较两个候选，明确映射、尺度、聚合、布局、交互和保护的选择。保持未受本次意见影响的既有决定。需要退回上游时明确说明，不能偷偷重写已确认内容。
原始数据与已发布版本只读，临时代码放在指定任务的 working-sdk/ 中。只处理当前可视化任务，不操作其他任务、git、认证或全局配置。不输出或保存内部思维链。'''

DESIGN_CONTRACT = '''编码 content 是完整设计JSON，包含：
task_abstraction、data_abstraction、visual_goal、layout、expected_focal_point 五个字段分别必须为非空字符串（不是对象或数组）；
candidates(至少2个{id,chart_family,rationale,risk})；selected_candidate；
encodings({通道:{field或constant,meaning,可选domain}}，field必须来自真实数据)；
transformations,annotations,interactions,preserve(数组)；style(非空对象)；
case_grounding(数组，仅引用search_cases返回的view_id/evidence_indices与adaptation)；无案例时填写no_case_reason。
仅发布设计，不在尚未确认编码时绘图。'''


class SdkPipeline:
    mode = 'sdk'

    def __init__(self, store, client_factory=None, timeout=900):
        self.store = store
        self.db = PipelineState(store.root)
        self.client_factory = client_factory
        self.timeout = timeout
        self.actors = {}
        self.queues = {}
        self.active = {}
        self.closing = False

    def recover(self):
        self.db.recover()

    def events(self, run, after=0):
        return self.db.events(run, after)

    def augment(self, run, value):
        jobs = self.db.jobs(run)
        by_feedback = {j['feedback_id']:j for j in jobs if j['feedback_id']}
        for item in value['feedback']:
            job = by_feedback.get(item['id'])
            if job: item['execution'] = self.execution(job)
        value['pipeline'] = dict(session=self.db.session(run), jobs=[self.execution(j) for j in jobs],controls={'stop':True})
        value['manifest']['external_model_calls'] = any(j['session_id'] for j in jobs)
        return value

    @staticmethod
    def execution(job):
        return dict(id=job['id'],engine='sdk',status=job['status'],activity=job['activity'],reason=job['reason'],
                    session_id=job['session_id'],attempt=job['attempt'],kind=job['kind'],
                    created_at=job['created_at'],updated_at=job['updated_at'])

    async def start(self, run, retry=False):
        self.store.state(run)
        require(not any(e['status']=='accepted' for e in cp.status(self.store,run)['checkpoints'].values()), '已有确认设计，请针对具体节点提交修改')
        job, fresh = self.db.enqueue(run, 'initial', retry=retry)
        if fresh: self._queue(job)
        return self.execution(job)

    async def submit(self, run, feedback_id, retry=False):
        record = read(review.locate(self.store.folder(run), feedback_id))
        existing=next((j for j in self.db.jobs(run) if j['feedback_id']==feedback_id),None)
        if existing and not retry:return dict(record,execution=self.execution(existing))
        require(record['status'] in {'pending','received'} or record['request']['kind']=='accept', '意见已处理或过期')
        job, fresh = self.db.enqueue(run, 'feedback', feedback_id, retry)
        if fresh: self._queue(job)
        return dict(record, execution=self.execution(job))

    async def create(self, payload):
        identifier=payload['request_id']
        require(str(uuid.UUID(identifier))==identifier,'需要有效的创建请求编号')
        signature=hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        existing=self.db.launch(identifier,signature=signature)
        if existing:return existing
        value=studio.create(self.store,payload['filename'],payload['content'],payload['question'],payload.get('finding'))
        self.db.launch(identifier,value['run_id'],signature)
        await self.start(value['run_id'])
        return value['run_id']

    async def example(self, identifier):
        require(str(uuid.UUID(identifier))==identifier,'需要有效的创建请求编号')
        existing=self.db.launch(identifier,signature='example/1')
        if existing:return existing
        source=studio.REPO/'result/run_interactive_demo_20261124'
        require((source/'view.json').is_file(),'示例数据暂不可用，请上传自己的 CSV/JSON')
        value=self.store.init(source/'view.json',read(source/'brief.json'),interactive=True)
        self.db.launch(identifier,value['run_id'],'example/1')
        await self.start(value['run_id'])
        return value['run_id']

    def _queue(self, job):
        require(not self.closing, '服务正在退出')
        run = job['run']
        self.queues.setdefault(run, asyncio.Queue()).put_nowait(job['id'])
        if run not in self.actors or self.actors[run].done():
            task = asyncio.create_task(self._actor(run))
            self.actors[run] = task
            task.add_done_callback(lambda t: self.actors.pop(run,None) if self.actors.get(run) is t else None)

    def snapshot(self, run):
        value = studio.detail(self.store,run)
        folder = self.store.folder(run)
        value['context'] = dict(data_path=str(folder/'data.json'), task_folder=str(folder),
                                brief=value['brief'],profile=value['profile'],sample=value['sample'],
                                documents=value['presentations'],state=value['state'])
        value['context']['implementation'] = dict(
            python=str(Path(sys.executable).absolute()),
            node=str(Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node'),
            modules=str(studio.REPO/'frontend/node_modules'),
            contract=str(studio.REPO/'claude-observer-plugin/skills/visualize/references/contracts.md'),
            starter=str(studio.REPO/'agentvast/visualization/assets/render-starter.mjs'))
        return value

    def _prepare(self, run, job):
        record = None
        if job['feedback_id']:
            record = read(review.locate(self.store.folder(run),job['feedback_id']))
            if record['status']!='processed':
                record = review.receive(self.store,run,job['feedback_id'])
                require(record['status']=='received', record.get('reason','所选设计已变化'))
            request = record['request']
            if request['kind']=='accept':
                if record['status']!='processed':
                    review.resolve(self.store,run,record['id'],{'summary':'已记录你对当前设计版本的确认，继续准备下一节点。'})
                index = cp.ORDER.index(request['checkpoint'])+1
                expected = cp.ORDER[index] if index<len(cp.ORDER) else 'finish'
            else: expected = 'answer' if request['kind']=='comment' else request['checkpoint']
        else: expected = 'abstraction'
        snap = self.snapshot(run)
        self.active[run] = dict(job=job,record=record,expected=expected,state_version=snap['state']['state_version'],head=snap['manifest']['head'])
        request = record['request'] if record else {'content':'根据问题、数据画像、样例及证据，生成问题说明和任务/数据抽象。不要接受自己的设计。'}
        notes = [dict(request=r['request'],status=r['status'],result=r.get('result')) for r in review.records(self.store.folder(run))][-8:]
        return ('继续同一个可视化设计任务。当前唯一可发布阶段：'+expected+'。\n'
                '当前任务事实与展示：'+json.dumps(snap['context'],ensure_ascii=False)+'\n'
                '本轮真实用户动作：'+json.dumps(request,ensure_ascii=False)+'\n'
                '最近审阅历史：'+json.dumps(notes,ensure_ascii=False)+'\n'
                '抽象content包含tasks[{operation,target,reason}], data_objects[], fields[{name,type,role}], transformations[], limitations[]；字段名必须真实。'
                '首次抽象同时附上problem{question,scope,finding,limitations[]}。讨论阶段answer用空content和summary回答。\n'
                + DESIGN_CONTRACT + '\n图表阶段prototype先读取implementation.contract，在working-sdk中用D3/SVG实际渲染。'
                'bundle需要render.mjs、index.html、chart.svg、preview.png；SVG有稳定id与真实data-row-id，HTML自包含、不依赖外网。'
                '使用implementation中的绝对Python/Node路径。content包含bundle_path,summary,evaluation,changes；发布工具会校验产物。'
                '实际核查数据、查看PNG并测试交互后，可附content.review（按contract的Review结构，不填artifact_digest，由后端绑定实际提交）。'
                '未完成的检查必须false，不得编造图像观察或分数；没有真实评估时省略review，在evaluation明确待评估，不能宣称最终完成。')

    def _options(self, run):
        from claude_agent_sdk import ClaudeAgentOptions, create_sdk_mcp_server, tool
        async def publish(args):
            try:
                value = self.publish(run,args)
                return {'content':[{'type':'text','text':json.dumps(value,ensure_ascii=False)}]}
            except (ValueError,OSError,KeyError,TypeError) as error:
                return {'content':[{'type':'text','text':str(error)}],'isError':True}
        async def cases(args):
            try:
                active = self.active[run]
                require(active['expected']=='encoding','案例检索用于编码设计阶段')
                result = self.store.retrieve(run,args)
                return {'content':[{'type':'text','text':json.dumps(result,ensure_ascii=False)}]}
            except (ValueError,OSError,KeyError,TypeError) as error:
                return {'content':[{'type':'text','text':'检索未完成：'+str(error)}],'isError':True}
        schema = dict(type='object',properties=dict(stage=dict(type='string',enum=[*cp.ORDER,'answer','finish']),
                      content=dict(type='object'),problem=dict(type='object'),summary=dict(type='string')),required=['stage','content','summary'])
        tools = [tool('publish_result','发布当前阶段成果与处理说明；后端校验版本和阶段并保存。成功后结束本轮。',schema)(publish),
                 tool('search_cases','离线检索可迁移的可视化设计案例，返回证据；失败时如实说明。',
                      dict(type='object',properties=dict(queries=dict(type='array',items=dict(type='string')),exclude_challenge_groups=dict(type='array',items=dict(type='string'))),required=['queries','exclude_challenge_groups']))(cases)]
        session = self.db.session(run)
        node = Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node'
        python = str(Path(sys.executable).absolute())
        return ClaudeAgentOptions(
            cli_path=str(studio.REPO/'claude_ccs.sh'),cwd=str(self.store.project),system_prompt=SYSTEM,
            resume=session.get('session_id'),tools=['Read','Glob','Grep','Write','Edit','Bash'],
            allowed_tools=['Read','Glob','Grep','Write','Edit',f'Bash({python} *)',f'Bash({node} *)',
                           'mcp__visual_design__publish_result','mcp__visual_design__search_cases'],
            mcp_servers={'visual_design':create_sdk_mcp_server('visual_design',tools=tools)},strict_mcp_config=True,
            setting_sources=['user','project','local'],skills=[],permission_mode='acceptEdits',
            extra_args={'permission-prompts':'none'},effort='medium',
            env={'PATH':str(Path(sys.executable).absolute().parent)+os.pathsep+os.environ.get('PATH','')},
            max_buffer_size=4*1024*1024,stderr=lambda line:None)

    async def _actor(self, run):
        queue = self.queues[run]
        try:
            from claude_agent_sdk import ClaudeSDKClient, SystemMessage, ResultMessage, AssistantMessage, ToolUseBlock
            import anyio
        except ImportError:
            reason='可视化 Agent 依赖未安装，请在项目环境安装 visual-agent 可选依赖后重试'
            while not queue.empty():
                identifier=queue.get_nowait();self.db.update(identifier,status='failed',reason=reason);queue.task_done()
            self.db.session(run,phase='disconnected',error=reason)
            return
        while not self.closing:
            opened=False
            try:
                self.db.session(run,phase='connecting',error='')
                options = self._options(run)
                factory = self.client_factory or ClaudeSDKClient
                async with factory(options) as client:
                    opened=True
                    self.db.session(run,phase='waiting_for_feedback',error='')
                    while not self.closing:
                        identifier = await queue.get()
                        job = self.db.job(identifier)
                        try:
                            prompt = self._prepare(run,job)
                            self.db.update(identifier,status='running',activity='专用会话正在处理当前步骤',reason='',session_id=self.db.session(run).get('session_id'))
                            self.db.session(run,phase='running',error='')
                            with anyio.fail_after(self.timeout):
                                await client.query(prompt)
                                result = None
                                async for message in client.receive_response():
                                    if isinstance(message,SystemMessage):
                                        sid = message.data.get('session_id')
                                        if sid:
                                            old = self.db.session(run).get('session_id')
                                            require(not old or old==sid,'专用会话标识发生非预期变化')
                                            self.db.session(run,session_id=sid)
                                            self.db.update(identifier,session_id=sid)
                                        if message.subtype=='api_retry':
                                            self.db.update(identifier,activity=f"模型连接正在重试（第 {message.data.get('attempt',1)} 次）")
                                    elif isinstance(message,AssistantMessage):
                                        names = [b.name for b in message.content if isinstance(b,ToolUseBlock)]
                                        if names:self.db.update(identifier,activity='正在执行 '+', '.join(names))
                                    elif isinstance(message,ResultMessage):
                                        result = message
                                        sid = message.session_id
                                        old = self.db.session(run).get('session_id')
                                        require(not old or old==sid,'本轮没有继续同一专用会话')
                                        self.db.session(run,session_id=sid)
                                        self.db.update(identifier,session_id=sid)
                            completed = self.db.job(identifier)['receipt']
                            require(completed, (result.result if result else None) or 'Agent 未发布当前阶段成果，请查看后重试')
                            self.db.update(identifier,status='succeeded',activity='成果与处理说明已同步')
                            self.db.session(run,phase='waiting_for_feedback',error='')
                        except asyncio.CancelledError:
                            if not self.db.job(identifier)['receipt']:self.db.update(identifier,status='interrupted',reason='执行已停止，可恢复同一会话后重试')
                            raise
                        except Exception as error:
                            reason=self.error_reason(error)
                            if self.db.job(identifier)['receipt']:
                                self.db.update(identifier,status='succeeded',activity='成果已发布；会话将在下次交互恢复')
                            else:self.db.update(identifier,status='failed',reason=reason)
                            self.db.session(run,phase='disconnected',error=reason)
                            raise
                        finally:
                            self.active.pop(run,None)
                            queue.task_done()
            except asyncio.CancelledError:
                break
            except Exception as error:
                reason=self.error_reason(error)
                self.db.session(run,phase='disconnected',error=reason)
                if not opened:
                    while not queue.empty():
                        identifier=queue.get_nowait()
                        self.db.update(identifier,status='failed',reason=reason)
                        queue.task_done()
                    break
                # Reconnect only for a real queued user action, never retry a model turn automatically.
                if queue.empty():break
        self.db.session(run,phase='disconnected')

    @staticmethod
    def error_reason(error):
        if isinstance(error,TimeoutError):return '等待模型成果超时；意见和已发布版本保留，可在原设计会话中重试'
        return str(error)[-1500:] or type(error).__name__

    @staticmethod
    def validate_abstraction(content, profile):
        for key in cp.FIELDS['abstraction']:require(key in content,'抽象缺少 '+key)
        require(isinstance(content['tasks'],list) and content['tasks'],'需要明确分析任务')
        require(all(isinstance(t,dict) and text(t.get('operation')) and text(t.get('target')) for t in content['tasks']),'任务需包含 operation 和 target')
        fields={f['name'] for f in profile['fields']}
        require(isinstance(content['fields'],list) and content['fields'],'需要展示字段')
        require(all(isinstance(f,dict) and f.get('name') in fields and text(f.get('type')) and text(f.get('role')) for f in content['fields']),'字段需真实且包含类型、用途')
        for key in ('data_objects','transformations','limitations'):
            require(isinstance(content[key],list) and all(isinstance(v,str) or isinstance(v,dict) and bool(v) for v in content[key]),key+' 应为文字或结构化说明列表')

    def publish(self, run, args):
        active = self.active[run]
        job = self.db.job(active['job']['id'])
        fingerprint = hashlib.sha256(json.dumps(args,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        if job['receipt']:
            require(job['receipt']['operation']==fingerprint,'本轮已发布，请等待新的用户意见')
            return job['receipt']
        require(args.get('stage')==active['expected'],'不能跳过用户审阅或发布其他阶段')
        require(text(args.get('summary')) and len(args['summary'])<=6000,'需要简短的处理说明')
        state = cp.status(self.store,run)
        require(state['state_version']==active['state_version'],'设计已被其他操作更新，请重新审阅后提交')
        folder, manifest = self.store.state(run)
        require(manifest['head']==active['head'],'图表版本已变化，不能覆盖')
        content = args.get('content');require(isinstance(content,dict),'content 应为对象')
        stage = args['stage']
        if stage=='abstraction':
            self.validate_abstraction(content,read(folder/'profile.json'))
            if job['kind']=='initial':
                problem=args.get('problem');require(isinstance(problem,dict),'首次生成需同时说明问题与分析范围')
                for k in cp.FIELDS['problem']:require(k in problem,'问题说明缺少 '+k)
                require(not any(e['status']=='accepted' for e in state['checkpoints'].values()),'不能覆盖已确认设计')
                state=cp.present(self.store,run,'problem',problem,state['state_version'])
            cp.present(self.store,run,'abstraction',content,state['state_version'])
        elif stage=='problem':cp.present(self.store,run,stage,content,state['state_version'])
        elif stage=='encoding':
            self.store.design(run,content,manifest['head'])
            presentation=dict(candidates=content['candidates'],encodings=content['encodings'],rationale=content['visual_goal'],
                              interactions=content['interactions'],scope=content['transformations'],selected_candidate=content['selected_candidate'],
                              layout=content['layout'],case_grounding=content['case_grounding'],no_case_reason=content.get('no_case_reason'))
            cp.present(self.store,run,stage,presentation,state['state_version'])
        elif stage=='prototype':
            for key in cp.FIELDS['prototype']:require(key in content and content[key] is not None,'图表展示缺少 '+key)
            report=content.get('review')
            if report is not None:validate_review(report)
            bundle=Path(content['bundle_path']).resolve()
            require(bundle.is_relative_to(folder/'working-sdk'),'渲染目录应位于本任务 working-sdk 中')
            self.store.design(run,read(folder/'design.json')['spec'],manifest['head'])
            request = active['record']
            feedback = {
                'request': request['request']['content'],
                'feedback_id': request['id'],
                'summary': args['summary'],
                'changes': content['changes'],
                'evaluation': content['evaluation'],
            }
            record=self.store.commit(run,bundle,manifest['head'],feedback)
            if report is not None:
                self.store.evaluate(run,dict(report,artifact_digest=record['artifact_digest']),record['revision'])
            cp.present(self.store,run,stage,dict(summary=content['summary'],evaluation=content['evaluation'],changes=content['changes']),state['state_version'])
        elif stage=='finish':self.store.finish(run,manifest['head'])
        if active['record'] and active['record']['request']['kind']!='accept':
            review.resolve(self.store,run,active['record']['id'],{'summary':args['summary']})
        receipt=dict(operation=fingerprint,stage=stage,summary=args['summary'],state_version=cp.status(self.store,run)['state_version'])
        self.db.update(job['id'],receipt=receipt,status='succeeded',activity='成果已发布，等待下一条真实反馈')
        self.db.emit(run,'artifact',receipt)
        return receipt

    async def close(self):
        self.closing=True
        tasks=list(self.actors.values())
        for task in tasks:task.cancel()
        await asyncio.gather(*tasks,return_exceptions=True)
        self.db.recover()

    async def stop(self, run):
        self.store.folder(run)
        task=self.actors.get(run)
        if task:
            task.cancel()
            await asyncio.gather(task,return_exceptions=True)
        queue=self.queues.get(run)
        if queue:
            while not queue.empty():queue.get_nowait();queue.task_done()
        self.db.interrupt(run)
