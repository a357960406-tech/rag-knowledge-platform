from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.dependencies import AdminRole, DBSession
from app.models import ConversationAgent, RequestLog

router = APIRouter(prefix='/insights', tags=['insights'])


@router.get('')
def insights(db: DBSession, _: AdminRole, days: Annotated[int, Query(ge=1, le=30)] = 7):
    now = datetime.now(timezone.utc)
    start_date = now.date() - timedelta(days=days - 1)
    start = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
    logs = db.scalars(select(RequestLog).where(RequestLog.created_at >= start, RequestLog.created_at <= now)).all()
    logs = [log for log in logs if (log.details or {}).get('execution_source') not in ('evaluation', 'workflow_debug')]
    agents = {agent.id: agent.name for agent in db.scalars(select(ConversationAgent)).all()}
    daily = {str(start_date + timedelta(days=i)): 0 for i in range(days)}
    ranking: dict[str, dict] = {}
    gaps: dict[str, dict] = {}
    sessions: set[str] = set()
    for log in logs:
        created = log.created_at.replace(tzinfo=timezone.utc) if log.created_at.tzinfo is None else log.created_at.astimezone(timezone.utc)
        day = str(created.date())
        if day in daily:
            daily[day] += 1
        if log.anonymous_session_id:
            sessions.add(log.anonymous_session_id)
        agent_id = (log.details or {}).get('agent_id')
        name = agents.get(agent_id, '已删除应用' if agent_id else '未关联应用')
        key = str(agent_id or '')
        entry = ranking.setdefault(key, {'id': key, 'name': name, 'count': 0})
        entry['count'] += 1
        if (log.details or {}).get('retrieved_count') == 0:
            gap = gaps.setdefault(log.query, {'query': log.query, 'count': 0})
            gap['count'] += 1
    return {
        'days': days, 'timezone': 'UTC', 'calls': len(logs), 'anonymous_sessions': len(sessions),
        'tokens': sum(log.total_tokens for log in logs),
        'successes': sum(log.status.value == 'success' for log in logs),
        'daily': [{'date': day, 'count': count} for day, count in daily.items()],
        'ranking': sorted(ranking.values(), key=lambda item: item['count'], reverse=True),
        'gaps': sorted(gaps.values(), key=lambda item: item['count'], reverse=True)[:50],
    }
