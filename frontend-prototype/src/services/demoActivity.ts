export type DemoActivity = { id: string; time: string; operator: string; role: string; action: string; target: string }
const key = 'kh-demo-activity-v1'
export function readDemoActivity(): DemoActivity[] {
  try { const value: unknown = JSON.parse(sessionStorage.getItem(key) || '[]'); return Array.isArray(value) ? value : [] } catch { return [] }
}
export function recordDemoActivity(operator: string, role: string, action: string, target: string) {
  try { const items = readDemoActivity(); items.unshift({ id: crypto.randomUUID(), time: new Date().toISOString(), operator, role, action, target }); sessionStorage.setItem(key, JSON.stringify(items.slice(0, 200))) } catch { /* 演示记录不可用时不影响主流程 */ }
}
