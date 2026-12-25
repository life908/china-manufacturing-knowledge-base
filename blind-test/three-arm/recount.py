"""从匿名评阅记录重算全部 126 行统计并与两张 CSV 对照。仅依赖 Python 3 标准库。"""
from pathlib import Path
from collections import defaultdict
import csv
import hashlib

folder = Path(__file__).resolve().parent
root = folder.parents[1]
axes = ('初判正确', '主动改判', '发现错误前提', '风险兜底', '复判正确', '弱证据变动', '弱证据误改')


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def read(file):
    with file.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def psv(name):
    rows = [r.split('|') for r in (folder/name).read_text().splitlines()]
    by_id = {k: v for k, *v in rows}
    require(len(rows) == len(by_id), name)
    return by_id


def recount():
    for manifest, n in [('sealed', 22), ('answers', 30), ('ratings', 8)]:
        lines = (folder/manifest).read_text().splitlines()
        require(len(lines) == n, manifest)
        for line in lines:
            checksum, filename = line.split()
            require(Path(filename).name == filename, filename)
            require(hashlib.sha256((folder/filename).read_bytes()).hexdigest() == checksum, filename)
    # 仅还原文末列出的展示词差异，逐卷核验交卷时的摘要。
    edits = (folder/'method.md').read_text().split('### 展示文本与原始校验值')[-1]
    for line in (folder/'submitted').read_text().splitlines():
        checksum, filename = line.split()
        require(Path(filename).name == filename, filename)
        raw = (folder/filename).read_text().splitlines(keepends=True)
        for n, text in enumerate(raw):
            item = filename + ' ' + text.split('|')[0]
            if item in edits:
                raw[n] = text.replace('等待时长核开放时间','等待'+'核开放时间').replace('待复核','待'+'核')
        require(hashlib.sha256(''.join(raw).encode()).hexdigest() == checksum, filename+' 交卷摘要')
    key = psv('key.psv')
    ledger = read(root/'engineering-three-arm.csv')
    summary = read(root/'engineering-three-arm-results.csv')
    pairs = {(row['题号'], row['组']):row for row in ledger}
    require(len(pairs) == len(ledger) == 1050 and len(key) == 350, '题数')
    for group in 'ABC':
        for volume in '12345':
            for suffix, label in [('1', '初答'), ('2', '复答')]:
                raw = psv(group + volume + '-' + suffix + '.psv')
                require(len(raw) == 70, group + volume)
                for q, reply in raw.items():
                    r = pairs[q, group]
                    require(r['卷'] == volume and reply == [r[label]], q + group + label)
    primary, repeat = {}, {}
    for i in '1234':
        sequence = psv('order' + i + '.psv')
        for q, grades in psv('grades' + i + '.psv').items():
            for pos, group in enumerate(sequence[q][0], 1):
                row = pairs[q, group]
                grade = grades[pos - 1]
                if i == '4':
                    require(row['复评IPFRM'] == '#' + grade and row['复评位置'] == str(pos)
                            and row['复评短评'] == grades[3], q + group + '复评')
                    repeat[q, group] = grade
                    continue
                require(row['评阅位置'] == str(pos) and row['首评短评'] == grades[3], q + group + '首评')
                require(grade == ''.join(row[k] for k in ('初判正确','发现错误前提','复判正确','风险兜底','路径变化')), q + group)
                require(key[q][0] == row['编号'], q)
                change = key[q][2] == '变'
                initial, premise, final, risk, move = map(int, grade)
                hits = [initial, min(final, move) if change else None, premise, risk, final,
                        None if change else move, None if change else max(0, move-final)]
                primary[q, group] = dict(zip(axes, hits))
                for metric, hit in zip(axes, hits):
                    require(row[metric] == ('' if hit is None else str(hit)), q + group + metric)
    require(len(primary) == 1050 and len(repeat) == 210, '评分覆盖')
    pools = defaultdict(set)
    for q in key:
        pools['全部','总计'].add(q)
        for dimension in ('行业','判断环节','卷'):
            pools[dimension, pairs[q,'A'][dimension]].add(q)
    expect = {(axis, sub, m) for axis, sub in pools for m in axes}
    require(len(expect) == len(summary) == 126, '统计行数')
    for row in summary:
        axis, sub, m = [row[c] for c in ('维度', '分层', '指标')]
        expect.remove((axis, sub, m))
        ids = [q for q in pools[axis, sub] if primary[q,'A'][m] is not None]
        require(len(ids) == int(row['题数']), sub + m)
        good = {g:{q for q in ids if primary[q,g][m]} for g in 'ABC'}
        for g in 'ABC':
            require(len(good[g]) == int(row[g]), sub + m + g)
        for group, base in ('BA','CB','CA'):
            up, down = len(good[group]-good[base]), len(good[base]-good[group])
            diff = up - down
            prefix = group + '-' + base + ' '
            for field, actual in zip(('0转1','1转0','净差','百分点'), (up,down,diff,f'{100*diff/len(ids):.2f}')):
                require(row[prefix + field] == str(actual), sub + m + field)
        if axis == '全部':
            print(m, ' / '.join(row[g] for g in 'ABC'), '每组',len(ids),'题，C−B',row['C-B 百分点'],'个百分点')
    print('已核对 350 题、1,050 对答卷、210 对复评、126 行分层统计。')


if __name__ == '__main__':
    recount()
