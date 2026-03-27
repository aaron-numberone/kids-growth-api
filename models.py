from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime

Base = declarative_base()

class Family(Base):
    __tablename__ = "families"
    id = Column(Integer, primary_key=True)
    family_code = Column(String(8), unique=True, index=True)  # 6-8 char join code
    parent_name = Column(String(50))
    parent_phone = Column(String(20))
    serverchan_key = Column(String(100), nullable=True)  # Server chan push key
    created_at = Column(DateTime, default=datetime.utcnow)
    players = relationship("Player", back_populates="family")

class Player(Base):
    __tablename__ = "players"
    id = Column(Integer, primary_key=True)
    family_id = Column(Integer, ForeignKey("families.id"))
    name = Column(String(20))
    avatar = Column(Text, nullable=True)
    pet_theme = Column(String(30), default="cat")
    pet_stage = Column(Integer, default=0)
    coins = Column(Integer, default=0)
    level = Column(Integer, default=1)
    exp = Column(Integer, default=0)
    streak = Column(Integer, default=0)
    last_date = Column(String(10), nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    family = relationship("Family", back_populates="players")
    tasks = relationship("Task", back_populates="player")
    history = relationship("DayHistory", back_populates="player")

class Task(Base):
    __tablename__ = "tasks"
    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, ForeignKey("players.id"))
    name = Column(String(100))
    reward = Column(Integer, default=10)
    done = Column(Boolean, default=False)
    task_date = Column(String(10))  # YYYY-MM-DD
    player = relationship("Player", back_populates="tasks")

class DayHistory(Base):
    __tablename__ = "day_history"
    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, ForeignKey("players.id"))
    date = Column(String(10))  # YYYY-MM-DD
    tasks_done = Column(Integer, default=0)
    tasks_total = Column(Integer, default=0)
    coins_earned = Column(Integer, default=0)
    exp_earned = Column(Integer, default=0)
    player = relationship("Player", back_populates="history")
