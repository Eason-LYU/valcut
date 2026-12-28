"""Local conversational edits. No generated paths, raw timestamps or new evidence."""
from copy import deepcopy
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from localize import tr
from media import load,checkpoint
from montage import build,compose,load_traces,produce
from reference import split_elements,EFFECTS,MIXES

# The model can paraphrase a single request into the same language understood
# by the offline parser. Ordinals are resolved against the selected version.
REWRITE="""Return JSON with just the key command, a short Chinese editing instruction.
Use only: 第2段第1杀慢放, 第2段恢复原速, 第2段移到开头, 第2段放最后,
第2段和第3段互换, 第2段换成候选4, 第2段结尾多留0.5秒, 前段快一点,
后段慢一点, 中段用B, 转场改成硬切, 音乐小一点, 配乐避让, 关闭卡点.
Use the actual positive ordinal numbers or 当前段, 上一段, 最后一段, 它.
Never invent an edit or a number. For new highlight searches or unsupported requests return an empty command."""


def preview(work,cfg):
    opts=load(work/'director.request.json')['options']
    plan=build(work,cfg,opts)
    with TemporaryDirectory(dir=work,prefix='compare-') as td:
        path=Path(td)/'candidate.mp4'
        produce(plan,path,cfg,True,work/'preview-cache')
        checkpoint()
        path.replace(work/'director.preview.mp4')


def normalize(text):
    table=str.maketrans('一二两三四五六七八九零','12234567890')
    t=text.lower().translate(table)
    t=re.sub('收官那组|收官那段|最后1组|压轴那段|最后那段','最后1段',t)
    t=re.sub('放到最前面|放到最前|提到最前面|移到最前','移到开头',t)
    t=t.replace('快进','快1点').replace('半秒','0.5秒')
    t=re.sub(r'(\d?)十(\d?)',lambda m:str(10*int(m[1] or 1)+int(m[2] or 0)),t)
    for i,n in enumerate(('first','second','third','fourth','fifth'),1):
        t=re.sub(r'\b'+n+r'\s+(clip|kill|round|shot)\b',r'\1 '+str(i),t)
    return t.strip().strip('。.!！')


def resolve(t,opts,rows,context):
    ids=opts['ids']
    focus=context.get('focus')
    if focus not in ids:focus=ids[0]
    n=re.search(r'第?\s*(\d+)\s*(?:段|组)|(?:clip|group)\s*#?\s*(\d+)',t)
    round_no=re.search(r'第\s*(\d+)\s*回合|round\s*#?\s*(\d+)',t)
    if round_no:
        number=int(round_no[1] or round_no[2])
        matches=[key for key in ids if re.fullmatch(r'\d+-\d+',rows[key].get('score') or '') and
                 sum(map(int,rows[key]['score'].split('-')))+1==number]
        if len(matches)!=1:raise ValueError(tr('回合缺失或重名，请用左侧片段序号'))
        return matches[0]
    if n:
        idx=int(n[1] or n[2])-1
    else:return focus
    if not 0<=idx<len(ids):raise ValueError(tr('片段序号超出当前方案'))
    return ids[idx]


def directives(t):
    return bool(re.search(r'第\d+段|第\d+组|第\d+回合|第\d+杀|当前段|最后1?段|[上下]1段|交换|删除|去掉|替换|last clip|next clip|previous clip|慢放|慢动作|原速|转场|硬切|淡黑|模糊|音乐|配乐|音量|卡点|前段|中段|中间|后段|开头|结尾|多留|少留|提前|延长|移除|互换|换成|放最后|放到最后|它|末杀|这段|这次|再快|再慢|再短|再长|clip\s*\d|round\s*\d|kill\s*\d|slow|normal speed|transition|music|volume|beat sync|opening|middle|ending|swap|replace|remove|move|longer|shorter|speed up|slow down',t))


def action(work,rows,opts,cfg,t,ctx):
    ids=opts['ids']
    # Resolve relative references before parsing numeric ordinals, including
    # both operands of a swap. 一 in 上一段 has already become 1.
    for pattern,index in ((r'最后1?[段组]|last clip',len(ids)),
                          (r'上1段|previous clip',ids.index(ctx['focus'])),
                          (r'下1段|next clip',ids.index(ctx['focus'])+2)):
        t=re.sub(pattern,'第'+str(index)+'段',t)
    if re.search('交换|互换|swap',t):
        t=re.sub(r'它|这段|that clip','第'+str(ids.index(ctx['focus'])+1)+'段',t)
    key=resolve(t,opts,rows,ctx)
    pos=ids.index(key)
    recipe=opts.get('recipe') or {}
    pins=recipe.get('pins',0)
    def require(slot):
        if (pins>>slot)&1:raise ValueError(tr('此元素已锁定，请先在自由组合中解锁'))
    def plan():
        return compose(list(rows.values()),opts,cfg,[],load_traces(work,list(rows.values()),opts))
    def update(slot,name,value):
        require(slot)
        opts[name]=value
        if recipe:
            recipe[name]=(EFFECTS if name=='effect' else MIXES).index(value)
            if recipe.get('origins'):recipe['origins'][slot]=-1
    def timing():
        if opts.get('recipe') is None:
            ref=opts.get('reference')
            opts['recipe']=split_elements(ref) if ref else dict(version=2,heads=[0]*3,tails=[0]*3,
                       effect=-1,speed=-1,mix=-1,beat=-1)
            opts['reference']=None
        return opts['recipe']
    def target_segments():
        return [s for s in plan()['segments'] if s['id']==key]
    def number(m):
        return int(next(x for x in m.groups() if x is not None))
    explicit=re.search(r'第?\d+(?:段|组|回合)|clip\s*\d|round\s*\d|这段|当前|最后1?段|上1段|下1段|它|该段|this clip|that clip',t)
    same=key==ctx.get('focus')
    ctx['focus']=key
    if not same or explicit and not re.search('它|该段|that clip',t):ctx.pop('kill',None)
    if re.search(r'^(?:保持|保留|别动|keep|leave).*(?:不变|现在|原样|开头|unchanged|as is)',t):
        return tr('保留当前设置')
    if re.search(r'不要|不用|别|禁止|不改|don.t|do not|without',t):
        raise ValueError(tr('请用明确的修改指令，未改动方案'))
    if re.search(r'互换|交换|swap',t):
        nums=[int(x or y)-1 for x,y in re.findall(r'(\d+)\s*(?:段|组)|clip\s*(\d+)',t)]
        if len(nums)!=2 or not all(0<=n<len(ids) for n in nums):raise ValueError(tr('请指定两个有效片段序号'))
        a,b=nums
        ids[a],ids[b]=ids[b],ids[a]
        return tr('交换片段 {0} 和 {1}',a+1,b+1)
    m=re.search(r'候选\s*(\d+)|candidate\s*#?(\d+)',t)
    if m and re.search('换成|替换|replace',t):
        pool=opts.get('pool') or ids
        n=number(m)-1
        if not 0<=n<len(pool) or pool[n] in ids:raise ValueError(tr('请选择未使用的已勾选候选，已有片段可用互换'))
        ids[pos]=ctx['focus']=pool[n]
        ctx.pop('kill',None)
        return tr('片段 {0} 换成候选 {1}',pos+1,n+1)
    if re.search('移除|去掉|删除|remove|drop',t):
        if not explicit or re.search('杀|kill',t) or len(ids)<2:raise ValueError(tr('请指定整段，并至少保留一个片段'))
        ids.remove(key)
        ctx['focus']=ids[min(pos,len(ids)-1)]
        ctx.pop('kill',None)
        return tr('移除片段 {0}',pos+1)
    if re.search('放最后|放到最后|放在最后|移到最后|移到开头|放开头|放到开头|放在开头|提前到开头|move.*(?:end|start|first|last)',t):
        ids.remove(key)
        first=bool(re.search('开头|first|start',t))
        ids.insert(0 if first else len(ids),key)
        return tr('片段 {0} 移到 {1}',pos+1,ids.index(key)+1)
    if re.search('音乐|配乐|音量|music|volume|duck',t):
        require(9)
        if not opts.get('music'):raise ValueError(tr('请先在工作台选择自己的配乐'))
        if re.search('避让|duck|高潮|align|固定|fixed',t):
            align=bool(re.search('高潮|align',t))
            duck=bool(re.search('避让|duck',t))
            update(9,'mix',MIXES[int(align)+int(duck)*2])
            return tr('更新配乐混音')
        levels=[12,25,45]
        m=re.search(r'(\d+)\s*%',t)
        if m and int(m[1]) in levels:opts['level']=int(m[1])
        elif not m and re.search('低|轻|小|降|quiet|lower|softer|down',t):opts['level']=levels[max(0,levels.index(opts['level'])-1)]
        elif not m and re.search('高|大|升|响|louder|up|raise',t):opts['level']=levels[min(2,levels.index(opts['level'])+1)]
        else:raise ValueError(tr('配乐音量可选 12%、25% 或 45%'))
        return tr('配乐音量 {0}%',opts['level'])
    if re.search('卡点|beat sync',t):
        require(8)
        r=timing()
        r['beat']=0 if re.search('关|取消|off',t) else 1 if re.search('弱|轻|light',t) else 2 if re.search('中|medium',t) else 3
        if r.get('origins'):r['origins'][8]=-1
        return tr('更新卡点微调')
    if re.search('转场|硬切|淡黑|模糊|transition|hard cut|blur|dip',t):
        require(6)
        effect=next((v for pattern,v in [('硬切|直切|hard cut|关闭','cut'),('淡黑|dip','dip'),
                    ('模糊|blur','blur'),('运动|motion','motion'),('自动|auto','auto')] if re.search(pattern,t)),None)
        if not effect:raise ValueError(tr('请指定转场类型'))
        if explicit:
            if pos==len(ids)-1:raise ValueError(tr('最后一段之后没有转场'))
            joins=opts.get('joins') or {}
            joins[target_segments()[-1]['token']]=effect
            opts['joins']=joins
            return tr('片段 {0} 后的转场已更新',pos+1)
        update(6,'effect',effect)
        opts['joins']={}
        return tr('更新全部转场')
    stage=next((i for i,p in enumerate(('开头|前段|opening','中间|中段|middle','结尾|后段|ending')) if re.search(p,t)),None)
    if re.search(r'慢放|慢动作|原速|slow.mo|normal speed|slow motion|末杀|最后1杀|第\d+杀|kill\s*\d|再慢|再快|slower|倍速|[0-9]×',t) and not re.search('多留|少留|延长|提前',t):
        require(7)
        if stage is not None and not explicit:
            index=(0,len(ids)//2,len(ids)-1)[stage]
            key=ctx['focus']=ids[index]
            pos=index
            ctx.pop('kill',None)
        events=rows[key]['events']
        keep=[j for j in range(len(events)) if j not in (opts.get('omit') or {}).get(key,[])]
        m=re.search(r'第(\d+)杀|kill\s*#?(\d+)',t)
        n=number(m) if m else (ctx.get('kill') or len(keep))
        if re.search('末杀|最后1杀|last kill',t):n=len(keep)
        if not 1<=n<=len(keep):raise ValueError(tr('击杀序号超出当前片段'))
        j=keep[n-1]
        ctx['kill']=n
        rates=opts.get('rates') or {}
        token=key+'-'+str(j)
        steps=[.5,.7,.85,1.]
        current=rates.get(token,.7 if opts.get('speed') in ('finish','adaptive') and n==len(keep) else 1.)
        literal=re.search(r'(\d+(?:\.\d+)?)\s*(?:倍|×|x\b)',t)
        if literal:rate=float(literal[1])
        elif re.search('原速|normal speed',t):rate=1.
        elif re.search('再快|faster',t):rate=steps[min(3,steps.index(current)+1)]
        elif re.search('再慢|slower',t):rate=steps[max(0,steps.index(current)-1)]
        elif re.search('慢放|慢动作|slow.mo|slow motion',t):rate=.7
        else:raise ValueError(tr('请指定慢放或恢复原速'))
        if rate not in steps:raise ValueError(tr('速度可选 0.5、0.7、0.85 或 1 倍'))
        if rate==1 and not m and explicit and not re.search('末杀|最后1杀|last kill',t):
            for i in keep:rates[key+'-'+str(i)]=1.
            opts['rates']=rates
            return tr('片段 {0} 已恢复原速',pos+1)
        # A single visible instant can have two kill-feed entries.
        for i in keep:
            if abs(events[i]['time']-events[j]['time'])<.001:rates[key+'-'+str(i)]=rate
        opts['rates']=rates
        return tr('片段 {0} 第 {1} 杀附近 {2} 倍速',pos+1,n,rate)
    if stage is not None and not explicit:
        r=timing()
        from media import ROOT
        letter=re.search(r'(?:用|套|改成|切换到|use|style)\s*([a-h])\b',t)
        ref=load(ROOT/'palette.json')[letter[1].upper()] if letter else None
        short=bool(re.search(r'快|紧|短|fast|tight|short',t))
        if not (ref or short or re.search('慢|长|留|松|longer|slower|more',t)):
            raise ValueError(tr('请说明要改快、改慢或采用哪组元素'))
        changed=0
        for col,name in enumerate(('heads','tails')):
            slot=stage*2+col
            if (pins>>slot)&1:continue
            if col and re.search(r'击杀前|入点|lead.in',t):continue
            if not col and re.search(r'击杀后|出点|tail',t):continue
            old=r[name][stage]
            cap=(3.,2.5)[col]
            r[name][stage]=ref[name][stage] if ref else round(max(.8,min(cap,(old or cap)+(-.45 if short else .45))),5)
            if r.get('origins'):r['origins'][slot]=ord(letter[1])-96 if ref else 0
            changed+=1
        if not changed:raise ValueError(tr('此元素已锁定，请先在自由组合中解锁'))
        return tr('第 {0} 部分调整 {1} 项留白，保留锁定项',stage+1,changed)
    if re.search('多留|少留|提前|缩短|延长|再短|再长|长1点|短1点|快1点|longer|shorter|extend|trim|earlier',t):
        full=plan()['segments']
        group=[s for s in full if s['id']==key]
        head=bool(re.search('开头|入点|提前|前面|击杀前|lead.in|start|earlier',t))
        s=group[0 if head else -1]
        third=s.get('reference_third',min(2,int(3*(full.index(s)+.5)/len(full))))
        if len(full)==1:third=0 if head else 2
        require(third*2+int(not head))
        m=re.search(r'(\d+(?:\.\d+)?)\s*(?:秒|s\b|sec)',t)
        amount=float(m[1]) if m else .5
        if not 0<amount<=5:raise ValueError(tr('单次留白调整应在 0 到 5 秒之间'))
        if re.search('少留|缩短|短|快|shorter|trim',t):amount=-amount
        left,right=s['start'],s['end']
        if head:left=max(s['left'],min(s['max_start'],left-amount))
        else:right=min(s['right'],max(s['min_end'],right+amount))
        timing=rows[key].get('timing') or []
        for j in s['indices']:
            if j>=len(timing):continue
            burst=timing[j].get('burst')
            if burst:
                left=min(left,max(s['start'],burst[0]-.35))
                right=max(right,min(s['end'],burst[1]+.35))
        if abs(left-s['start'])+abs(right-s['end'])<.01:raise ValueError(tr('切点已到可用边界'))
        opts['bounds']=opts.get('bounds') or {}
        opts['bounds'][s['token']]=[round(left,6),round(right,6)]
        return tr('调整片段 {0} 的留白',pos+1)
    raise ValueError(tr('请用明确的修改指令，未改动方案'))


def turn(work,cfg,backend,req):
    from director import select_brief,ask,engine,local_config,DEFAULT
    prompt=req['prompt'].strip()
    if not 1<=len(prompt)<=600 or backend not in ('rules','qwen','gemma'):
        raise ValueError(tr('请输入 1 到 600 字的剪辑要求'))
    opts=deepcopy(req['options'])
    rows={row['id']:row for row in load(work/'candidates.json')}
    pool=opts.get('pool') or opts['ids']
    if not opts['ids'] or not set(opts['ids'])<=set(pool)<=set(rows):
        raise ValueError(tr('无效参数'))
    ctx=dict(req.get('context') or {})
    if ctx.get('kill') is None:ctx.pop('kill',None)
    if ctx.get('focus') not in opts['ids']:ctx={'focus':opts['ids'][0]}
    text=normalize(prompt)
    fresh=bool(re.search('爆头|三杀|[2-5]杀以上|多杀|(?<![a-z])ace(?![a-z])|狙击|分钟|headshot|sniper|best first|\\d+k\\b|only|只要',text)) and not re.search('第\\d+段|第\\d+杀|clip\\s*\\d',text)
    correction=directives(text) and not fresh
    if not correction and not fresh and backend!='rules' and not re.search('秒|minute|second|完整|全部|all clips|快节奏',text):
        with engine(local_config(cfg['model'],backend),work) as server:
            response=ask(server,REWRITE,prompt,fields={'command':''})
        if type(response.get('command')) is not str or len(response['command'])>120:
            raise ValueError(tr('导演指令格式无效'))
        if response['command']:
            canonical=normalize(response['command'])
            # Never let a text model select a new ordinal, number or implied clip.
            numbers=lambda s:set(re.findall(r'\d+(?:\.\d+)?',s))
            if numbers(canonical)-numbers(text) or re.search(r'候选|移除|删除|换成候选|下1段|上1段',canonical):
                raise ValueError(tr('片段指代不清，请明确指定片段序号'))
            text=canonical
            correction=True
    if not correction:
        result=select_brief(work,cfg,backend,req)
        if (opts.get('recipe') or {}).get('pins',0)&63 and result['options']['cut']!=opts['cut']:
            raise ValueError(tr('此元素已锁定，请先在自由组合中解锁'))
        opts=result['options']
        result['changes']=[tr('按当前范围重新选片')]
    else:
        changes=[]
        for clause in re.split(r'[,，。；;\n]+',text):
            clause=clause.strip()
            if clause:changes.append(action(work,rows,opts,cfg,clause,ctx))
        if not changes:raise ValueError(tr('请用明确的修改指令，未改动方案'))
        result=dict(options=opts,backend=backend,changes=changes,skipped=0,intent=dict(DEFAULT))
    if ctx['focus'] not in opts['ids']:ctx={'focus':opts['ids'][0]}
    final=build(work,cfg,opts)
    counts={s['id']:s['kills'] for s in final['segments']}
    result.update(context=ctx,seconds=round(final['duration'],2),kills=sum(counts.values()),
                  labels=[key+' · '+('ACE' if counts[key]==5 else str(counts[key])+'K') for key in opts['ids']])
    return result
