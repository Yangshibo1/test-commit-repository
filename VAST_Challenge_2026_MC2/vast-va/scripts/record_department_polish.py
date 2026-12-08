"""Record a local candidate; do not mutate formal workflow or archived output."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'result/posting-department-layers-polished'
BASE = ROOT / 'result/posting-department-layers-v5'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    for name in ('data.json', 'organization.json'):
        assert (OUT / name).read_bytes() == (BASE / name).read_bytes(), name
    checks = json.loads((OUT / 'browser-checks.json').read_text())
    assert checks['passed'] and not checks['javascript_errors'] and not checks['external_requests']
    sources = [
        'scripts/build_department_polish.mjs', 'scripts/department_polish.browser.mjs',
        'scripts/department_polish.css', 'scripts/posting_department_layers.browser.mjs',
        'frontend/package.json', 'scratch/check_department_polish.py',
        'scratch/check_department_layers.py', 'scripts/record_department_polish.py',
    ]
    record = {
        'kind': 'local-ui-candidate', 'date': '2026-12-04',
        'base_run': 'vis_bcb9a592c7db', 'base_revision': 3,
        'formal_revision_created': False, 'revision_budget_modified': False,
        'base_artifact': 'result/posting-department-layers-v5',
        'request': '优化用户从周三会话历史确认的原版部门分层图，不改为侧栏工作台。',
        'task': '沿真实时间追踪三文件主题的行为，核对跨部门端点匹配衔接及发布附近证据。',
        'design_comparison': [
            {'candidate': '独立侧栏与证据浮层', 'selected': False,
             'reason': '不是用户确认的原页面结构；此前替代样机保留但不继续作为目标。'},
            {'candidate': '横向控件 / 中央主图 / 下方证据', 'selected': True,
             'reason': '沿用原图阅读路径，把空间优先给真实时间与人员行为。'},
        ],
        'changes': [
            '图例和标题移出 SVG，扩大主图相对面积，人员标签增大，辅助网格减弱。',
            '链路强调仅降低其他主题透明度，与部门聚焦组合；不筛除证据。',
            '12 屏幕像素内候选逐条选择，不抖动时间坐标、不合并事件。',
            '筛选后旧证据明确标记范围外；无可见行为时提示恢复方法。',
            '常用时间工具在上方，自定义时间和部门设置按需展开。',
            '手机标题与外观控件分行，图表内部横滚并有提示；下方证据单列。',
        ],
        'preserved': [
            '252 冻结行为及 __row_id、event_id、when、raw_json、source_index、inclusion_basis。',
            '19 人 / 6 部门，按组织快照精确归属、同部门连续排列。',
            '249 端点匹配衔接，147 跨部门 / 102 同部门；无虚构接收点。',
            '一行为一点，UTC−07:00 真实时间，原斜投影及平面展开规则。',
            '固定部门配色、三主题颜色与线型、行为形状、证据表和来源。',
            '原版 v4/v5 未覆盖；不修改上级 AgentVAST 工程。',
        ],
        'checks': checks,
        'review': {
            'actual_screenshots_inspected': ['page-preview.png', 'page-dark.png', 'page-mobile.png',
                                             'emphasis-hiddenorca.png', 'overlap-candidates.png'],
            'observations': [
                '桌面主图可同时辨认 19 人及连续部门分组，辅助框弱于行为线。',
                '强调 HiddenOrca 后橙色虚线可沿时间追踪，背景记录仍保留。',
                'SwiftWren 发布附近总览点击显示 4 个候选，各候选已实际点击核对事件 ID。',
                '手机外观文字不再竖排，但全图仍需内部横滚，不声称单屏全图可读。',
            ],
        },
        'palette': {
            'changed': False,
            'validation': '沿用此前已执行的原版配色检查；本轮不改变数据颜色。',
            'warnings': '部分部门色及浅色橙/绿对背景对比不足；保留标签、形状、线型与表格，不宣称全面色觉无障碍。',
        },
        'limitations': [
            '多日总览仍有秒级重叠；候选选择、发布 ±5 秒、表格用于逐条核验。',
            '层间深度是部门布局，不是大小、层级或功能阶段；屏幕横坐标包含深度偏移。',
            '相邻端点匹配不是完整因果链，时间差不是测得的传输耗时。',
            '12 屏幕像素候选表示当前显示比例下的接近，不表示语义关联。',
            '组织归属为快照；引用文件名不证明文件内容、生命周期或读取成功。',
            '原 Run 正式预算仍为 3/3，本版仅为透明标记的本地候选。',
        ],
        'snapshot_sha256': {name: digest(OUT / name) for name in ('data.json', 'organization.json')},
        'source_sha256': {name: digest(ROOT / name) for name in sources},
        'html_sha256': digest(OUT / 'index.html'),
        'archived_html_sha256': digest(BASE / 'index.html'),
        'reproduce': ['node scripts/build_department_polish.mjs',
                      '.venv/bin/python -I scratch/check_department_polish.py',
                      '.venv/bin/python -I scripts/record_department_polish.py'],
        'external_publication': False,
    }
    (OUT / 'ui-verification.json').write_text(json.dumps(record, ensure_ascii=False, indent=2))
    print(json.dumps({'verified_snapshot': True, 'formal_revision_created': False,
                      'record': 'result/posting-department-layers-polished/ui-verification.json'}))


if __name__ == '__main__':
    main()
