import { useState } from 'react'
import { Alert, Tag } from 'antd'

type Span = { id: string; parent?: string; type: string; name: string; status: string; duration: string; tokens: string; input: string; output: string; context: string; issue?: string }
type Run = { query: string; response: string; context: string; state: string; spans: Span[] }
const demoCode: Record<string, { code:string; explanation:string }> = {
 s2: {code:'results = retriever.search(query="E07 故障处理", top_k=6)\ncontext = rerank(results)[:2]',explanation:'示例先按问题检索候选片段，再对结果重排并选择两条作为上下文。'},
 s3: {code:'result = fault_diagnosis.run(code="E07")\nreturn result.steps',explanation:'示例调用故障排查 Skill，输入故障代码并返回处理步骤。'},
 s5: {code:'response = model.invoke(messages, context=documents)',explanation:'示例将消息和检索片段交给模型生成回答。'},
 e3: {code:'result = await retry(order_lookup, attempts=3, timeout=1.5)',explanation:'示例调用订单查询并设置超时与重试；超时后返回异常。'},
 e4: {code:'except ToolTimeout as error:\n    trace.record(error)\n    stop_execution()',explanation:'示例捕获超时、记录错误并终止当前执行。'},
}
export function ExecutionTimeline({ run }: { run: Run }) {
 const [opened,setOpened]=useState<string[]>([run.spans[0].id])
 const toggle=(id:string)=>setOpened((current)=>current.includes(id)?current.filter((item)=>item!==id):[...current,id])
 return <div className="exec-view"><div className="exec-banner"><strong>执行过程 · 示例</strong><span>按时间顺序查看公开记录的计划、动作、观察与结果。未采集内容显示为不可用。</span></div><div className="exec-io"><div><span>单次输入</span><p>{run.query}</p></div><div><span>单次输出</span><p>{run.response}</p></div></div><div className="exec-context"><strong>执行上下文</strong><pre>{run.context}</pre></div><div className="exec-plan"><span>PLAN</span><div><strong>示例计划（运行事件）</strong><p>{run.state === '成功' ? '检索相关知识 → 调用故障排查 Skill → 生成引用回答' : '识别查询意图 → 调用订单查询 → 处理超时异常'}</p><small>仅展示运行时明确输出或记录的计划；没有记录时应显示不可用。</small></div></div><div className="exec-timeline">{run.spans.map((span,index)=>{const code=demoCode[span.id]; const visible=opened.includes(span.id);return <article key={span.id} className={`exec-event ${span.parent?'child':''}`}><span className="exec-rail"><b>{index+1}</b></span><div className="exec-event-card"><button className="exec-event-header" aria-expanded={visible} onClick={()=>toggle(span.id)}><span><strong>{span.name}</strong><small>{span.type} · {span.duration} · {span.tokens === '—' ? 'Token 未记录' : `${span.tokens} Token`}</small></span><Tag color={span.status === '成功'?'green':span.status === '失败'||span.status === '超时'?'red':'default'}>{span.status}</Tag><span>{visible?'收起':'展开'}</span></button>{visible && <div className="exec-event-body">{span.issue && <Alert type="error" showIcon message={span.issue} />}<div className="exec-pair"><section><h4>动作 / 输入</h4><pre>{span.input}</pre></section><section><h4>观察 / 输出</h4><pre>{span.output}</pre></section></div><section><h4>节点上下文</h4><pre>{span.context}</pre></section><section><h4>内部运行代码</h4>{code ? <><pre className="exec-code">{code.code}</pre><p className="exec-explanation"><strong>代码说明：</strong>{code.explanation}</p><small>示例代码，用于说明展示方式，并非实际执行代码。</small></> : <p className="exec-unavailable">该节点没有采集到可展示的代码。</p>}</section></div>}</div></article>})}</div><div className="exec-disclaimer">该页面为前端原型。未来只展示运行时实际记录、允许查看且已脱敏的代码与事件；未记录内容不能补造。</div></div>
}
