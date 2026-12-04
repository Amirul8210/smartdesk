from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import ai
from app.config import SLA_HOURS
from app.database import get_db
from app.deps import current_user, staff_user
from app.models import Comment, Ticket, User, now
from app.notifications import send_email
from app.schemas import CommentCreate, CommentOut, Priority, Status, TicketCreate, TicketOut, TicketUpdate
from app.workflow import can_move

router = APIRouter(tags=["tickets"])


def get_ticket(ticket_id: int, user: User, db: Session) -> Ticket:
    ticket = db.get(Ticket, ticket_id)
    # 404 (not 403) so customers cannot discover other people's ticket numbers.
    if not ticket or (user.role == "customer" and ticket.customer_id != user.id):
        raise HTTPException(404, "Ticket not found")
    return ticket


@router.post("/tickets", response_model=TicketOut, status_code=201)
def create_ticket(data: TicketCreate, background_tasks: BackgroundTasks,
                  user: User = Depends(current_user), db: Session = Depends(get_db)):
    category, priority = ai.classify(f"{data.title}. {data.description}")
    ticket = Ticket(**data.model_dump(), category=category, priority=priority,
                    customer_id=user.id, due_at=now() + timedelta(hours=SLA_HOURS[priority]))
    db.add(ticket)
    db.commit()
    background_tasks.add_task(
        send_email,
        user.email,
        f"Ticket #{ticket.id} created: {ticket.title}",
        f"Category: {ticket.category}, Priority: {ticket.priority}, Status: {ticket.status}",
    )
    return ticket


@router.get("/tickets", response_model=list[TicketOut])
def list_tickets(status: Status | None = None, priority: Priority | None = None,
                 search: str | None = None, offset: int = Query(0, ge=0),
                 limit: int = Query(20, ge=1, le=100),
                 user: User = Depends(current_user), db: Session = Depends(get_db)):
    query = select(Ticket).order_by(Ticket.id.desc())
    if user.role == "customer":
        query = query.where(Ticket.customer_id == user.id)
    if status:
        query = query.where(Ticket.status == status)
    if priority:
        query = query.where(Ticket.priority == priority)
    if search:
        query = query.where(or_(Ticket.title.icontains(search, autoescape=True),
                                Ticket.description.icontains(search, autoescape=True)))
    return db.scalars(query.offset(offset).limit(limit)).all()


@router.get("/tickets/{ticket_id}", response_model=TicketOut)
def read_ticket(ticket_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return get_ticket(ticket_id, user, db)


@router.patch("/tickets/{ticket_id}", response_model=TicketOut)
def update_ticket(ticket_id: int, data: TicketUpdate, background_tasks: BackgroundTasks,
                  user: User = Depends(staff_user), db: Session = Depends(get_db)):
    ticket = get_ticket(ticket_id, user, db)
    status_changed = False
    if data.status and data.status != ticket.status:
        if not can_move(ticket.status, data.status):
            raise HTTPException(400, f"Cannot move from {ticket.status} to {data.status}")
        ticket.status = data.status
        status_changed = True
    if data.priority:
        ticket.priority = data.priority
        ticket.due_at = ticket.created_at + timedelta(hours=SLA_HOURS[data.priority])
    assigned_agent = None
    if data.agent_id is not None:
        agent = db.get(User, data.agent_id)
        if not agent or agent.role == "customer":
            raise HTTPException(400, "Assignee must be an agent or admin")
        ticket.agent_id = agent.id
        assigned_agent = agent
    db.commit()
    if status_changed:
        customer = db.get(User, ticket.customer_id)
        if customer:
            background_tasks.add_task(
                send_email,
                customer.email,
                f"Ticket #{ticket.id} status updated to {ticket.status}",
                f"Your ticket '{ticket.title}' is now {ticket.status}.",
            )
    if assigned_agent:
        background_tasks.add_task(
            send_email,
            assigned_agent.email,
            f"Ticket #{ticket.id} assigned to you",
            f"Ticket '{ticket.title}' ({ticket.priority} priority) was assigned to you.",
        )
    return ticket


@router.post("/tickets/{ticket_id}/comments", response_model=CommentOut, status_code=201)
def add_comment(ticket_id: int, data: CommentCreate, background_tasks: BackgroundTasks,
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    ticket = get_ticket(ticket_id, user, db)
    comment = Comment(ticket_id=ticket_id, author_id=user.id, body=data.body)
    db.add(comment)
    db.commit()
    if user.id != ticket.customer_id:
        customer = db.get(User, ticket.customer_id)
        if customer:
            background_tasks.add_task(
                send_email,
                customer.email,
                f"New reply on ticket #{ticket.id}",
                f"New comment on '{ticket.title}': {data.body[:120]}",
            )
    elif ticket.agent_id:
        agent = db.get(User, ticket.agent_id)
        if agent:
            background_tasks.add_task(
                send_email,
                agent.email,
                f"Customer replied on ticket #{ticket.id}",
                f"Customer comment on '{ticket.title}': {data.body[:120]}",
            )
    return comment


def solved_matches(ticket: Ticket, db: Session):
    solved = db.scalars(select(Ticket).where(
        Ticket.status.in_(["resolved", "closed"]), Ticket.id != ticket.id
    ).order_by(Ticket.id.desc()).limit(500)).all()
    found = ai.most_similar(f"{ticket.title} {ticket.description}",
                            [f"{t.title} {t.description}" for t in solved])
    return [(solved[i], score) for i, score in found]


@router.get("/tickets/{ticket_id}/similar")
def similar(ticket_id: int, user: User = Depends(staff_user), db: Session = Depends(get_db)):
    matches = solved_matches(get_ticket(ticket_id, user, db), db)
    return [{"id": t.id, "title": t.title, "score": s} for t, s in matches]


@router.post("/tickets/{ticket_id}/draft-reply")
def draft(ticket_id: int, user: User = Depends(staff_user), db: Session = Depends(get_db)):
    """The agent reviews and edits this, then posts it through the comments endpoint."""
    ticket = get_ticket(ticket_id, user, db)
    notes = [t.comments[-1].body for t, _ in solved_matches(ticket, db) if t.comments]
    return ai.draft_reply(ticket.title, ticket.description, notes)


@router.get("/dashboard")
def dashboard(user: User = Depends(staff_user), db: Session = Depends(get_db)):
    def counts(column):
        return dict(db.execute(select(column, func.count()).group_by(column)).all())

    overdue = db.scalar(select(func.count()).select_from(Ticket).where(
        Ticket.due_at < now(), Ticket.status.in_(["open", "in_progress"])))
    return {"by_status": counts(Ticket.status), "by_category": counts(Ticket.category),
            "by_priority": counts(Ticket.priority), "overdue": overdue}
