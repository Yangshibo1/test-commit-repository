"""Record local UI provenance without altering the source Run or archived artifacts."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'result/chain-explorer-ui'
BASE = ROOT / 'result/posting-department-layers-v5'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    for name in ('data.json', 'organization.json'):
        assert digest(OUT / name) == digest(BASE / name), name
    checks = json.loads((OUT / 'browser-checks.json').read_text())
    assert checks['passed'] and not checks['javascript_errors'] and not checks['external_requests']
    files = [
        'scripts/build_chain_explorer.mjs',
        'scripts/chain_explorer.browser.mjs',
        'scripts/chain_explorer.css',
        'scripts/posting_department_layers.browser.mjs',
        'frontend/package.json',
        'scratch/check_chain_explorer.py',
    ]
    record = {
        'kind': 'local-ui-candidate',
        'date': '2026-12-04',
        'base_run': 'vis_bcb9a592c7db',
        'base_revision': 3,
        'formal_revision_created': False,
        'revision_budget_modified': False,
        'base_artifact': 'result/posting-department-layers-v5',
        'request': '迭代展示 MC2 传递链的单图前端，不改调查首页和上级工程。',
        'changes': [
            '紧凑标题和侧栏筛选；移动端默认折叠筛选',
            '图例与说明移出 SVG；扩大绘图相对面积并增大人员标签',
            '按需证据浮层、关闭及 Escape、筛选后选中记录状态提示',
            '专注图表与可读空状态；恢复时间后清除过期验证提示',
            '独立声明并解析 D3 / esbuild 依赖，不读取上级 node_modules',
        ],
        'preserved': [
            '252 条冻结记录、__row_id、原始 JSON 和来源索引',
            '19 人 / 6 部门、精确组织归属、同部门连续排序',
            '真实时间、UTC−07:00、分层偏移与平面核对',
            '249 条端点匹配衔接、147 跨部门与 102 同部门',
            '一个行为一个点；无虚构接收点',
            '三文件主题配色与线型；部门配色',
            '发布前后 5 秒、缩放、自定义窗口、部门聚焦、跨部门线筛选、表格及键盘选择',
            '原 v4/v5 产物未覆盖，原 Run 预算未改',
        ],
        'checks': checks,
        'palette': {
            'validation_executed': True,
            'department_pair_scope': 'all',
            'department_contrast_warnings': True,
            'light_chain_contrast_warnings': True,
            'relief': '人员/部门标签、线型、可查询原始记录和行为表；不宣称全面色觉无障碍。',
        },
        'limitations': [
            '多日总览仍会重叠秒级行为，需用时间窗口或表格逐条核验。',
            '手机使用图表内部横向滚动，不保证全图在单屏可读。',
            '证据浮层会覆盖部分画布；可关闭后继续比较。',
            '线是有端点证据的相邻行为衔接，不是完整因果链或测得的传输时长。',
            '本地 UI 候选，不是原 Run 的正式第 4 个 revision。',
        ],
        'snapshot_sha256': {name: digest(OUT / name) for name in ('data.json', 'organization.json')},
        'source_sha256': {name: digest(ROOT / name) for name in files},
        'html_sha256': digest(OUT / 'index.html'),
        'reproduce': ['node scripts/build_chain_explorer.mjs', 'python3 -I scratch/check_chain_explorer.py', 'python3 -I scripts/record_chain_ui_verification.py'],
        'external_publication': False,
    }
    (OUT / 'ui-verification.json').write_text(json.dumps(record, ensure_ascii=False, indent=2))
    print(json.dumps({'verified_snapshot': True, 'formal_revision_created': False, 'record': 'result/chain-explorer-ui/ui-verification.json'}))

if __name__ == '__main__':
    main()
