# -*- coding: utf-8 -*-
from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, Session
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from datetime import datetime, date
import random, string, httpx, asyncio
from models import Base, Family, Player, Task, DayHistory

DATABASE_URL = "sqlite:///./game.db"
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Kids Growth Game API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

def get_db():
    db = SessionLocal()
    try: yield db
    finally: db.close()

def gen_code(n=6):
    return "".join(random.choices(string.ascii_uppercase+string.digits, k=n))

# ---- Schemas ----
class FamilyCreate(BaseModel):
    parent_name: str
    parent_phone: str
    serverchan_key: Optional[str] = None

class PlayerData(BaseModel):
    name: str
    avatar: Optional[str] = None
    pet_theme: str = "cat"
    pet_stage: int = 0
    coins: int = 0
    level: int = 1
    exp: int = 0
    streak: int = 0
    last_date: Optional[str] = None
    tasks: List[Dict] = []
    history: Dict[str, Any] = {}

class SyncData(BaseModel):
    family_code: str
    players: List[PlayerData]

class NotifyReq(BaseModel):
    family_code: str
    message: str

# ---- Routes ----
@app.post("/family/create")
def create_family(data: FamilyCreate, db: Session = Depends(get_db)):
    code = gen_code()
    while db.query(Family).filter_by(family_code=code).first():
        code = gen_code()
    fam = Family(family_code=code, parent_name=data.parent_name,
                 parent_phone=data.parent_phone, serverchan_key=data.serverchan_key)
    db.add(fam); db.commit(); db.refresh(fam)
    return {"family_code": code, "id": fam.id}

@app.get("/family/{code}")
def get_family(code: str, db: Session = Depends(get_db)):
    fam = db.query(Family).filter_by(family_code=code.upper()).first()
    if not fam: raise HTTPException(404, "Family not found")
    return {"id": fam.id, "parent_name": fam.parent_name, "family_code": fam.family_code}

@app.post("/game/sync")
def sync_game(data: SyncData, db: Session = Depends(get_db)):
    fam = db.query(Family).filter_by(family_code=data.family_code.upper()).first()
    if not fam: raise HTTPException(404, "Family not found")
    today = date.today().isoformat()
    players_out = []
    for idx, pd in enumerate(data.players):
        pl = db.query(Player).filter_by(family_id=fam.id, name=pd.name).first()
        if not pl:
            pl = Player(family_id=fam.id, name=pd.name)
            db.add(pl)
        pl.avatar=pd.avatar; pl.pet_theme=pd.pet_theme; pl.pet_stage=pd.pet_stage
        pl.coins=pd.coins; pl.level=pd.level; pl.exp=pd.exp
        pl.streak=pd.streak; pl.last_date=pd.last_date
        db.flush()
        # sync tasks for today
        db.query(Task).filter_by(player_id=pl.id, task_date=today).delete()
        for t in pd.tasks:
            db.add(Task(player_id=pl.id, name=t.get("name",""),
                        reward=t.get("reward",10), done=t.get("done",False), task_date=today))
        # sync history
        for dkey, hval in pd.history.items():
            if not db.query(DayHistory).filter_by(player_id=pl.id, date=dkey).first():
                if isinstance(hval, list):
                    db.add(DayHistory(player_id=pl.id, date=dkey,
                                      tasks_done=sum(1 for x in hval if x), tasks_total=len(hval)))
        players_out.append({"name": pl.name, "level": pl.level, "exp": pl.exp, "coins": pl.coins})
    db.commit()
    return {"ok": True, "players": players_out}

@app.get("/game/load/{code}")
def load_game(code: str, db: Session = Depends(get_db)):
    fam = db.query(Family).filter_by(family_code=code.upper()).first()
    if not fam: raise HTTPException(404, "Family not found")
    today = date.today().isoformat()
    result = []
    for pl in fam.players:
        tasks = db.query(Task).filter_by(player_id=pl.id, task_date=today).all()
        hist = {h.date: [True]*h.tasks_done+[False]*(h.tasks_total-h.tasks_done)
                for h in db.query(DayHistory).filter_by(player_id=pl.id).all()}
        result.append({"name":pl.name,"avatar":pl.avatar,"pet_theme":pl.pet_theme,
            "pet_stage":pl.pet_stage,"coins":pl.coins,"level":pl.level,"exp":pl.exp,
            "streak":pl.streak,"last_date":pl.last_date,
            "tasks":[{"id":t.id,"name":t.name,"reward":t.reward,"done":t.done} for t in tasks],
            "history":hist})
    return {"players": result}

@app.get("/parent/dashboard/{code}")
def parent_dashboard(code: str, db: Session = Depends(get_db)):
    fam = db.query(Family).filter_by(family_code=code.upper()).first()
    if not fam: raise HTTPException(404, "Family not found")
    today = date.today().isoformat()
    out = []
    for pl in fam.players:
        tasks_today = db.query(Task).filter_by(player_id=pl.id, task_date=today).all()
        done = sum(1 for t in tasks_today if t.done)
        total = len(tasks_today)
        streak = pl.streak
        out.append({"name":pl.name,"level":pl.level,"exp":pl.exp,"coins":pl.coins,
                    "streak":streak,"tasks_done":done,"tasks_total":total,
                    "pet_theme":pl.pet_theme,"pet_stage":pl.pet_stage})
    return {"family_code":code,"parent_name":fam.parent_name,"players":out,"date":today}

@app.post("/notify/send")
async def send_notify(req: NotifyReq, db: Session = Depends(get_db)):
    fam = db.query(Family).filter_by(family_code=req.family_code.upper()).first()
    if not fam: raise HTTPException(404, "Family not found")
    if not fam.serverchan_key: return {"ok": False, "msg": "no push key configured"}
    url = f"https://sctapi.ftqq.com/{fam.serverchan_key}.send"
    async with httpx.AsyncClient() as client:
        r = await client.post(url, data={"title":"\u5bb6\u5ead\u6210\u957f\u63d0\u9192","desp":req.message})
    return {"ok": r.status_code==200}

@app.get("/")
def root(): return {"status": "Kids Growth Game API running"}
